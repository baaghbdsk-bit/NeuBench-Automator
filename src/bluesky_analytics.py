"""
Free public Bluesky analytics collector using AT Protocol public XRPC.
Updates data/bluesky_outcomes.json with REAL likes, reposts, replies, quotes,
and live follower count. Zero API keys or secrets required.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

import requests

OUTCOMES_FILE = Path("data/bluesky_outcomes.json")
PUBLIC_API = "https://public.api.bsky.app/xrpc"


def _extract_uri(row: Dict[str, Any]) -> str:
    for key in ("uri", "post_uri", "post_ref"):
        val = str(row.get(key) or "")
        m = re.search(r"(at://did:plc:[a-z0-9]+/app\.bsky\.feed\.post/[a-z0-9]+)", val)
        if m:
            return m.group(1)
    return ""


def _find_actor(payload: Dict[str, Any]) -> str:
    for row in reversed(payload.get("posts", [])):
        uri = _extract_uri(row)
        m = re.search(r"at://(did:plc:[a-z0-9]+)", uri)
        if m:
            return m.group(1)
    return ""


def collect_bluesky_metrics(
    actor: str = "",
    path: Path = OUTCOMES_FILE,
    feed_limit: int = 50,
) -> Dict[str, Any]:
    """Fetch live public metrics and populate matching rows in bluesky_outcomes.json."""
    if not path.exists():
        return {"ok": False, "reason": "outcomes file missing"}
    payload = json.loads(path.read_text(encoding="utf-8"))
    target_actor = actor.strip() or _find_actor(payload)
    if not target_actor:
        return {"ok": False, "reason": "no actor/did found"}

    prof_res = requests.get(
        f"{PUBLIC_API}/app.bsky.actor.getProfile",
        params={"actor": target_actor},
        timeout=15,
    )
    if prof_res.status_code != 200:
        return {"ok": False, "reason": f"profile HTTP {prof_res.status_code}"}
    prof = prof_res.json()

    feed_res = requests.get(
        f"{PUBLIC_API}/app.bsky.feed.getAuthorFeed",
        params={"actor": target_actor, "limit": feed_limit},
        timeout=15,
    )
    by_uri: Dict[str, Dict[str, int]] = {}
    if feed_res.status_code == 200:
        for item in feed_res.json().get("feed", []):
            p = item.get("post") or {}
            uri = str(p.get("uri") or "")
            if uri:
                by_uri[uri] = {
                    "likes": int(p.get("likeCount") or 0),
                    "reposts": int(p.get("repostCount") or 0),
                    "replies": int(p.get("replyCount") or 0),
                    "quotes": int(p.get("quoteCount") or 0),
                }

    updated = 0
    now_iso = datetime.now(timezone.utc).isoformat()
    for row in payload.get("posts", []):
        uri = _extract_uri(row)
        if uri in by_uri:
            m = by_uri[uri]
            row["likes"] = m["likes"]
            row["reposts"] = m["reposts"]
            row["replies"] = m["replies"]
            row["quotes"] = m["quotes"]
            row["metrics_updated_at"] = now_iso
            updated += 1

    payload["profile_snapshot"] = {
        "captured_at": now_iso,
        "handle": prof.get("handle"),
        "followers": int(prof.get("followersCount") or 0),
        "following": int(prof.get("followsCount") or 0),
        "posts": int(prof.get("postsCount") or 0),
    }

    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return {
        "ok": True,
        "handle": prof.get("handle"),
        "followers": payload["profile_snapshot"]["followers"],
        "following": payload["profile_snapshot"]["following"],
        "updated_posts": updated,
    }


if __name__ == "__main__":
    print(json.dumps(collect_bluesky_metrics(), indent=2))
