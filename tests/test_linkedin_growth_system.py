"""Mocked end-to-end tests for the upgraded LinkedIn growth system.
Never calls LinkedIn API or Gemini network endpoints.
"""

import json
from pathlib import Path

from src.linkedin_topic_bank import (
    CATEGORY_TARGETS,
    CURATED_LINKEDIN_TOPICS,
    choose_target_category,
    pick_next_curated_topic,
)
from src.growth import evidence_gate, sanitize_publish_text
from src.ai_generator import build_voice_safe_linkedin_post
from src.linkedin_analytics import (
    compute_category_weights,
    record_snapshot,
    summarize_performance,
)
from src.linkedin_pro_visuals import _slides_from_carousel_plan


def test_topic_bank_covers_all_four_categories():
    cats = {t["category"] for t in CURATED_LINKEDIN_TOPICS}
    assert cats == set(CATEGORY_TARGETS.keys())
    assert len(CURATED_LINKEDIN_TOPICS) >= 32
    assert sum(CATEGORY_TARGETS.values()) == 1.0


def test_choose_target_category_balances_30_30_25_15():
    # Heavily skewed toward ai_future -> should pick underrepresented career_salary or tech_simple
    picked = choose_target_category(["ai_future"] * 8 + ["workplace"] * 2)
    assert picked in ("career_salary", "tech_simple")


def test_pick_next_curated_topic_deduplicates():
    first = pick_next_curated_topic([], recent_categories=[])
    assert first is not None
    second = pick_next_curated_topic([first["title"]], recent_categories=[first["category"]])
    assert second is not None
    assert second["title"] != first["title"]


def test_easy_medium_gate_allows_short_question_hook_and_bullets():
    draft = (
        "Where does your Instagram photo actually go?\n\n"
        "Most people think it sits in one folder.\n\n"
        "Here is what actually happens:\n"
        "- Your phone compresses the image first.\n"
        "- Object storage keeps the original copy.\n"
        "- CDNs serve a closer copy to friends.\n\n"
        "Follow for simple daily tech, AI, and career prep.\n\n"
        "Which everyday app should I break down next?"
    )
    ok, cleaned, issues = evidence_gate(
        draft,
        topic_title="You upload a photo to Instagram: where does it actually go?",
        source_context="Photo compression, CDN, object storage.",
        require_question=True,
        easy_medium=True,
    )
    assert ok, f"expected ok, got issues={issues}"
    assert "- Your phone compresses" in cleaned


def test_easy_medium_gate_blocks_most_teams_and_dm_bait_and_fake_numbers():
    bad = (
        "Most teams waste hours on AI tools.\n\n"
        "It saves 73% of engineering time every week.\n\n"
        "Comment GUIDE to get DM with my template.\n\n"
        "Which tool do you use?"
    )
    ok, _, issues = evidence_gate(
        bad,
        topic_title="AI tools",
        source_context="Practical AI workflows.",
        require_question=True,
        easy_medium=True,
    )
    assert not ok
    joined = " ".join(issues).lower()
    assert "repetitive opener" in joined
    assert "dm prompt" in joined or "engagement-bait" in joined


def test_sanitize_default_still_strips_bullets_for_other_platforms():
    out = sanitize_publish_text("- First item\n- Second item")
    assert not out.startswith("- ")


def test_voice_safe_fallback_uses_easy_medium_tone():
    post = build_voice_safe_linkedin_post(
        "Forward Deployed Engineer",
        summary="Embeds with customers to wire AI and APIs into messy real systems.",
    )
    assert "Most teams" not in post
    assert "latency and memory bottlenecks" not in post
    ok, _, issues = evidence_gate(
        post,
        topic_title="Forward Deployed Engineer",
        source_context="Forward Deployed Engineer Embeds with customers to wire AI and APIs into messy real systems.",
        require_question=True,
        easy_medium=True,
    )
    assert ok, f"fallback failed easy_medium gate: {issues}"


def test_slides_from_carousel_plan_reuses_plan_without_second_llm_call():
    plan = {
        "cover": {"kicker": "GUIDE", "headline": "FDE Explained", "subhead": "4 core skills"},
        "slides": [
            {"kicker": "01", "title": "What FDEs Do", "body": "Ship AI with clients", "takeaway": "Real impact"},
            {"kicker": "02", "title": "Skills Needed", "body": "Python, APIs, SQL", "takeaway": "Keep basics strong"},
            {"kicker": "03", "title": "How to Prep", "body": "Build one real app", "takeaway": "Show working code"},
        ],
        "framework": {"kicker": "CHECKLIST", "title": "Start Today", "steps": [{"label": "Step 1", "detail": "APIs"}]},
        "cta": {"kicker": "SAVE & FOLLOW", "headline": "Save this guide", "subtext": "Daily AI & career prep"},
    }
    slides = _slides_from_carousel_plan(plan, "FDE Explained")
    assert len(slides) == 6
    assert slides[0]["layout"] == "cover"
    assert slides[-1]["layout"] == "cta"


def test_analytics_snapshots_and_adaptive_weights(tmp_path: Path):
    db = tmp_path / "outcomes.json"
    rows = [
        {"posted_at": "2026-12-23T12:00:00Z", "title": "A", "post_urn": "urn:li:share:1", "visual_format": "notebook_carousel", "category": "tech_simple", "hook_style": "curiosity_question"},
        {"posted_at": "2026-12-24T12:00:00Z", "title": "B", "post_urn": "urn:li:share:2", "visual_format": "text_only", "category": "career_salary", "hook_style": "useful_list"},
        {"posted_at": "2026-12-25T12:00:00Z", "title": "C", "post_urn": "urn:li:share:3", "visual_format": "notebook_carousel", "category": "ai_future", "hook_style": "comparison"},
        {"posted_at": "2026-12-26T12:00:00Z", "title": "D", "post_urn": "urn:li:share:4", "visual_format": "text_only", "category": "workplace", "hook_style": "relatable_experience"},
    ]
    db.write_text(json.dumps({"version": 1, "posts": rows}), encoding="utf-8")

    # Baseline before any measurements
    assert compute_category_weights(db) == CATEGORY_TARGETS

    assert record_snapshot(post_urn="urn:li:share:1", window="24h", metrics={"impressions": 1200, "saves": 20, "comments": 8, "reactions": 40, "follower_delta": 5}, path=db)
    assert record_snapshot(post_urn="urn:li:share:2", window="24h", metrics={"impressions": 600, "saves": 4, "comments": 2, "reactions": 10, "follower_delta": 0}, path=db)
    assert record_snapshot(post_urn="urn:li:share:3", window="24h", metrics={"impressions": 700, "saves": 5, "comments": 3, "reactions": 15, "follower_delta": 1}, path=db)
    assert record_snapshot(post_urn="urn:li:share:4", window="24h", metrics={"impressions": 400, "saves": 1, "comments": 1, "reactions": 6, "follower_delta": 0}, path=db)

    summary = summarize_performance(db)
    assert summary["measured_posts"] == 4
    assert "tech_simple" in summary["by_category"]
    assert list(summary["by_category"].keys())[0] == "tech_simple"

    weights = compute_category_weights(db, min_measured=4)
    assert abs(sum(weights.values()) - 1.0) < 0.01
    assert weights["tech_simple"] > weights["workplace"]
