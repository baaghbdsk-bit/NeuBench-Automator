"""
LinkedIn performance tracking, snapshot recording, and adaptive topic weights.
Stores and reads REAL metrics only — never fabricates or estimates unavailable data.

Note on LinkedIn API permissions:
  Standard personal OAuth tokens (w_member_social) cannot read impressions,
  saves, profile views, or follower attribution via API. Until approved
  analytics API scopes are available, use record_snapshot() or import_csv()
  to load real numbers from LinkedIn Analytics exports.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.linkedin_topic_bank import CATEGORY_TARGETS

OUTCOMES_FILE = Path("data/linkedin_outcomes.json")
VALID_WINDOWS = ("24h", "72h", "7d", "14d")
METRIC_KEYS = ("impressions", "reactions", "comments", "reposts", "saves", "profile_views", "follower_delta")


def load_outcomes(path: Path = OUTCOMES_FILE) -> Dict[str, Any]:
    if not path.exists():
        return {"version": 1, "posts": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("posts"), list):
            return data
    except Exception:
        pass
    return {"version": 1, "posts": []}


def save_outcomes(payload: Dict[str, Any], path: Path = OUTCOMES_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def load_recent_categories(limit: int = 20, path: Path = OUTCOMES_FILE) -> List[str]:
    posts = load_outcomes(path).get("posts", [])
    cats = [str(p.get("category") or "").strip().lower() for p in posts[-limit:] if p.get("category")]
    return cats


def record_snapshot(
    *,
    post_urn: str,
    window: str,
    metrics: Dict[str, Optional[int]],
    path: Path = OUTCOMES_FILE,
) -> bool:
    """Attach a real analytics snapshot (24h/72h/7d/14d) to an existing outcome row."""
    if window not in VALID_WINDOWS:
        raise ValueError(f"window must be one of {VALID_WINDOWS}, got {window!r}")
    payload = load_outcomes(path)
    target = None
    for row in reversed(payload["posts"]):
        if str(row.get("post_urn") or "").strip() == post_urn.strip():
            target = row
            break
    if target is None:
        return False

    snap = {
        "captured_at": datetime.now(timezone.utc).isoformat(),
    }
    for key in METRIC_KEYS:
        val = metrics.get(key)
        if val is not None:
            snap[key] = int(val)
            target[key] = int(val)
        else:
            snap[key] = None
    target.setdefault("snapshots", {w: None for w in VALID_WINDOWS})
    target["snapshots"][window] = snap
    save_outcomes(payload, path)
    return True


def import_csv(csv_path: Path, window: str = "7d", path: Path = OUTCOMES_FILE) -> int:
    """Import real LinkedIn analytics rows from a CSV with post_urn + metric columns."""
    if window not in VALID_WINDOWS:
        raise ValueError(f"window must be one of {VALID_WINDOWS}")
    updated = 0
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            urn = str(row.get("post_urn") or "").strip()
            if not urn:
                continue
            metrics: Dict[str, Optional[int]] = {}
            for k in METRIC_KEYS:
                raw = str(row.get(k) or "").strip().replace(",", "")
                metrics[k] = int(float(raw)) if raw else None
            if any(v is not None for v in metrics.values()):
                if record_snapshot(post_urn=urn, window=window, metrics=metrics, path=path):
                    updated += 1
    return updated


def _engagement_score(row: Dict[str, Any]) -> Optional[float]:
    """Depth-weighted score from real available metrics (saves & comments weighted highest)."""
    vals = {k: row.get(k) for k in METRIC_KEYS}
    if all(v is None for v in vals.values()):
        return None
    saves = float(vals["saves"] or 0)
    comments = float(vals["comments"] or 0)
    reposts = float(vals["reposts"] or 0)
    reactions = float(vals["reactions"] or 0)
    followers = float(vals["follower_delta"] or 0)
    return round(followers * 10.0 + saves * 5.0 + comments * 3.0 + reposts * 2.5 + reactions * 1.0, 2)


def summarize_performance(path: Path = OUTCOMES_FILE) -> Dict[str, Any]:
    """Summarize real performance by category, visual_format, and hook_style."""
    posts = load_outcomes(path).get("posts", [])
    measured = []
    for p in posts:
        score = _engagement_score(p)
        if score is not None:
            measured.append((p, score))

    def _group(field: str) -> Dict[str, Dict[str, Any]]:
        buckets: Dict[str, List[float]] = defaultdict(list)
        impressions: Dict[str, List[int]] = defaultdict(list)
        for p, score in measured:
            key = str(p.get(field) or "unknown").strip() or "unknown"
            buckets[key].append(score)
            if p.get("impressions") is not None:
                impressions[key].append(int(p["impressions"]))
        out: Dict[str, Dict[str, Any]] = {}
        for k, scores in buckets.items():
            imps = impressions.get(k, [])
            out[k] = {
                "count": len(scores),
                "avg_score": round(sum(scores) / len(scores), 2),
                "avg_impressions": round(sum(imps) / len(imps), 1) if imps else None,
            }
        return dict(sorted(out.items(), key=lambda kv: kv[1]["avg_score"], reverse=True))

    return {
        "total_posts": len(posts),
        "measured_posts": len(measured),
        "by_category": _group("category"),
        "by_format": _group("visual_format"),
        "by_hook_style": _group("hook_style"),
    }


def compute_category_weights(
    path: Path = OUTCOMES_FILE,
    min_measured: int = 4,
) -> Dict[str, float]:
    """Return baseline 30/30/25/15 weights until >= min_measured real posts exist.

    Once enough real metrics are recorded, gently nudges weights toward winning
    categories (bounded to [0.5x, 1.8x] of baseline so exploration never collapses).
    """
    summary = summarize_performance(path)
    if summary["measured_posts"] < min_measured:
        return dict(CATEGORY_TARGETS)

    by_cat = summary["by_category"]
    scored = [v["avg_score"] for k, v in by_cat.items() if k in CATEGORY_TARGETS and v["count"] > 0]
    if not scored:
        return dict(CATEGORY_TARGETS)
    mean_score = (sum(scored) / len(scored)) or 1.0

    adjusted: Dict[str, float] = {}
    for cat, base_w in CATEGORY_TARGETS.items():
        info = by_cat.get(cat)
        if info and info["count"] > 0 and mean_score > 0:
            mult = max(0.5, min(1.8, info["avg_score"] / mean_score))
            adjusted[cat] = base_w * mult
        else:
            adjusted[cat] = base_w
    total = sum(adjusted.values()) or 1.0
    return {k: round(v / total, 4) for k, v in adjusted.items()}


def _main() -> int:
    parser = argparse.ArgumentParser(description="LinkedIn real-metrics analytics & snapshot CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("summary", help="Print real performance summary by category, format, and hook style")

    rec = sub.add_parser("record", help="Record one real metric snapshot for a post URN")
    rec.add_argument("--urn", required=True)
    rec.add_argument("--window", choices=VALID_WINDOWS, required=True)
    for k in METRIC_KEYS:
        rec.add_argument(f"--{k}", type=int, default=None)

    imp = sub.add_parser("import-csv", help="Import real analytics rows from a CSV file")
    imp.add_argument("--file", required=True)
    imp.add_argument("--window", choices=VALID_WINDOWS, default="7d")

    args = parser.parse_args()
    if args.cmd == "summary":
        print(json.dumps(summarize_performance(), indent=2))
        print("\nActive category weights:", json.dumps(compute_category_weights(), indent=2))
        return 0
    if args.cmd == "record":
        ok = record_snapshot(
            post_urn=args.urn,
            window=args.window,
            metrics={k: getattr(args, k) for k in METRIC_KEYS},
        )
        print("updated" if ok else "post_urn not found")
        return 0 if ok else 1
    if args.cmd == "import-csv":
        count = import_csv(Path(args.file), window=args.window)
        print(f"updated {count} post(s)")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(_main())
