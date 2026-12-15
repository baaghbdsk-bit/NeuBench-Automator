"""Tests for the growth publishing helpers."""

import unittest

from src.growth import (
    evidence_gate,
    extract_numeric_claims,
    filter_fresh_topics,
    first_comment_gate,
    is_near_duplicate_topic,
    sanitize_plan,
    sanitize_publish_text,
    topic_similarity,
    validate_no_number_without_source,
    voice_quality_score,
)


class SanitizePublishTextTests(unittest.TestCase):
    def test_removes_brand_name(self):
        self.assertEqual(
            sanitize_publish_text("NeuBench telemetry reveals a 40% gap."),
            "Telemetry reveals a 40% gap.",
        )

    def test_removes_urls(self):
        text = sanitize_publish_text("Full breakdown: https://example.com/post")
        self.assertNotIn("http", text)
        self.assertNotIn("example.com", text)

    def test_removes_brand_domain(self):
        text = sanitize_publish_text("Compare live: https://app.neubench.workers.dev")
        self.assertEqual(text, "")

    def test_keeps_clean_text_untouched(self):
        text = "Most RAG failures are retrieval failures, not generation failures."
        self.assertEqual(sanitize_publish_text(text), text)

    def test_capitalizes_repaired_line(self):
        text = sanitize_publish_text("Benchmarks: https://example.com/bench")
        self.assertEqual(text, "")

    def test_keeps_benchmark_heading(self):
        text = sanitize_publish_text("BENCHMARK: what to measure")
        self.assertEqual(text, "BENCHMARK: what to measure")

    def test_sanitizes_nested_plan(self):
        plan = {
            "cover": {"headline": "NeuBench latency notes"},
            "slides": [{"subhead": "Live on https://app.neubench.workers.dev"}],
        }
        cleaned = sanitize_plan(plan)
        self.assertEqual(cleaned["cover"]["headline"], "Latency notes")
        self.assertNotIn("neubench", str(cleaned).lower())


class TopicSimilarityTests(unittest.TestCase):
    def test_near_duplicate_titles_detected(self):
        self.assertTrue(
            is_near_duplicate_topic(
                "io_uring vs epoll in production",
                ["io_uring vs epoll: what changes in production"],
            )
        )

    def test_different_titles_are_fresh(self):
        self.assertFalse(
            is_near_duplicate_topic(
                "Vector database indexing trade-offs",
                ["Kubernetes autoscaling lessons from an outage"],
            )
        )

    def test_similarity_is_symmetric(self):
        left = "Frontier reasoning drift and cost per token"
        right = "Frontier reasoning cost per token drift"
        self.assertAlmostEqual(topic_similarity(left, right), topic_similarity(right, left))

    def test_filter_fresh_topics_drops_repeats(self):
        topics = [
            {"title": "io_uring vs epoll in production"},
            {"title": "Why context windows are not free"},
            {"title": "io_uring vs epoll: what changes in production"},
        ]
        fresh = filter_fresh_topics(topics, ["io_uring vs epoll in production"], limit=3)
        self.assertEqual([t["title"] for t in fresh], ["Why context windows are not free"])


class EvidenceGateTests(unittest.TestCase):
    def test_sourced_number_passes(self):
        ok, _, issues = evidence_gate(
            "I cut p99 latency on this path. The source says 60 percent was wasted.\n\nWhat do you measure first?",
            source_context="Measured 60 percent waste on this path",
        )
        self.assertTrue(ok, issues)

    def test_unsourced_number_is_rejected(self):
        ok, _, issues = evidence_gate(
            "Your cluster wastes 60 percent of its memory on empty air. Fix it here?",
            source_context="",
        )
        self.assertFalse(ok)
        self.assertTrue(any("unsourced number" in i for i in issues))

    def test_banned_opener_is_rejected(self):
        ok, _, issues = evidence_gate(
            "What is a Bloom Filter? Here is how it works. Why does it matter?",
            source_context="Bloom filters trade accuracy for memory",
        )
        self.assertFalse(ok)
        self.assertTrue(any("banned opener" in i for i in issues))

    def test_broken_template_is_rejected(self):
        ok, _, issues = evidence_gate(
            "Understanding the real-world mechanics of KV cache is one of the most critical fundamentals. Why does it matter?",
            source_context="KV cache stores attention keys",
        )
        self.assertFalse(ok)

    def test_repeated_title_is_rejected(self):
        title = "What is a Bloom Filter?"
        ok, _, issues = evidence_gate(
            f"{title}\n\nI stopped trusting {title} after a false positive. What would you test first?",
            topic_title=title,
            source_context="",
        )
        self.assertFalse(ok)
        self.assertTrue(any("repeated" in i for i in issues))

    def test_absolute_claim_is_rejected(self):
        ok, _, issues = evidence_gate(
            "I switched to this approach. The result is guaranteed zero failures. What do you use?",
            source_context="",
        )
        self.assertFalse(ok)

    def test_first_comment_requires_value_without_question(self):
        ok, _, issues = first_comment_gate(
            "One detail the post skips: the cache grows with sequence length even when traffic is flat."
        )
        self.assertTrue(ok, issues)
        ok, _, issues = first_comment_gate("What would you test first here?")
        self.assertFalse(ok)
        self.assertTrue(any("question" in i for i in issues))

    def test_voice_score_rejects_generic_explainer(self):
        ok, _, issues = evidence_gate(
            "What is a Bloom Filter? It is a data structure used in systems.",
            topic_title="What is a Bloom Filter?",
            source_context="",
            require_voice=True,
        )
        self.assertFalse(ok)
        self.assertTrue(any("weak voice" in i for i in issues))

    def test_voice_score_accepts_first_person_argument(self):
        ok, _, issues = evidence_gate(
            "I stopped trusting bloom filters after a false positive in production. Most teams treat maybe as yes.\n\nWhat do you test first?",
            topic_title="Bloom filters",
            source_context="",
            require_voice=True,
            require_question=False,
        )
        self.assertTrue(ok, issues)

    def test_invented_personal_anecdote_is_rejected(self):
        ok, _, issues = evidence_gate(
            "I spent a week debugging why our vector search latency spiked. Most teams ignore this. Because the cache was cold, it failed. What do you measure?",
            topic_title="Vector search",
            source_context="",
            require_voice=True,
        )
        self.assertFalse(ok)
        self.assertTrue(any("anecdote" in i for i in issues))

    def test_keyword_stuffed_generic_post_cannot_score_full(self):
        score, parts = voice_quality_score(
            "I think cost latency memory p99 KV cache io_uring WAL softmax. Most teams wrong. Stop calling it fine.",
            topic_title="KV cache",
        )
        self.assertLess(score, 10, parts)

    def test_hardened_regex_catches_model_counts_and_multipliers(self):
        claims = extract_numeric_claims("I tested 260+ models and 385x throughput on 25k+ logs.")
        self.assertTrue(any("260" in c for c in claims), claims)
        self.assertTrue(any("385" in c for c in claims), claims)
        self.assertTrue(any("25k" in c.lower() for c in claims), claims)

    def test_extract_numeric_claims_normalises_units(self):
        ok_a, _ = validate_no_number_without_source("It costs 5 microseconds.", "measured 5µs here")
        ok_b, _ = validate_no_number_without_source("It costs 5 microseconds.", "")
        self.assertTrue(ok_a)
        self.assertFalse(ok_b)

    def test_build_voice_safe_linkedin_post_passes_evidence_gate(self):
        from src.ai_generator import build_voice_safe_linkedin_post

        for kwargs in (
            {"topic": "KV Cache Eviction"},
            {"topic": "GPUDirect RDMA vs Host-Memory Proxy", "concept_a": "GPUDirect RDMA", "concept_b": "Host-Memory Proxy"},
        ):
            post = build_voice_safe_linkedin_post(**kwargs)
            ok, _, issues = evidence_gate(
                post,
                topic_title=kwargs["topic"],
                source_context="",
                require_question=True,
                require_voice=True,
            )
            self.assertTrue(ok, issues)

    def test_linkedin_evidence_gate_recovers_from_absolute_claim(self):
        from unittest.mock import MagicMock
        from src.scheduler import AutomaterEngine

        scheduler = AutomaterEngine.__new__(AutomaterEngine)
        scheduler.ai = MagicMock()
        scheduler.ai.rewrite_for_evidence_gate.return_value = ""

        ok, cleaned, issues = scheduler._ensure_linkedin_evidence_gate(
            "GPUDirect RDMA eliminates all latency bottlenecks in distributed training.",
            topic_title="GPUDirect RDMA vs Host-Memory Proxy",
            topic_summary="",
            concept_a="GPUDirect RDMA",
            concept_b="Host-Memory Proxy",
        )
        self.assertTrue(ok, issues)
        self.assertNotIn("eliminates", cleaned.lower())

    def test_spelled_out_anecdote_is_rejected(self):
        ok, _, issues = evidence_gate(
            "I wasted three days debugging latency because the cache was cold. Most teams miss this. Which side are you picking?",
            topic_title="Cache latency",
            source_context="",
            require_voice=True,
        )
        self.assertFalse(ok)
        self.assertTrue(any("anecdote" in i for i in issues), issues)

    def test_contrarian_stance_passes_voice_without_first_person_i(self):
        ok, _, issues = evidence_gate(
            "Most teams treat RAG and long-context models as interchangeable until latency and cost diverge under load.\n\n"
            "Between RAG and 1M-token context, which side are you picking in prod?",
            topic_title="RAG vs Long Context",
            source_context="",
            require_question=True,
            require_voice=True,
        )
        self.assertTrue(ok, issues)

    def test_bluesky_detect_facets_emits_links_and_hashtags(self):
        from src.bluesky_client import detect_facets

        text = "Benchmarks at https://example.com/bench #LLM #SystemDesign"
        facets = detect_facets(text)
        types = [f["features"][0]["$type"] for f in facets]
        self.assertIn("app.bsky.richtext.facet#link", types)
        tags = [f["features"][0]["tag"] for f in facets if f["features"][0]["$type"] == "app.bsky.richtext.facet#tag"]
        self.assertEqual(tags, ["LLM", "SystemDesign"])

    def test_linkedin_post_history_saves_opener(self):
        from src.linkedin_state import append_post_entry

        state = {"posts": []}
        entry = append_post_entry(
            state,
            title="RAG vs Long Context",
            content="Most teams over-index on context size.\n\nDetails here.",
        )
        self.assertEqual(entry["opener"], "Most teams over-index on context size.")

    def test_bluesky_trending_topics_prioritizes_entertainment_and_keeps_all(self):
        from unittest.mock import MagicMock, patch
        from src.bluesky_client import BlueskyClient

        fake_resp = MagicMock()
        fake_resp.status_code = 200
        fake_resp.json.return_value = {
            "trends": [
                {"displayName": "Senate vote", "description": "Politics", "category": "politics", "postCount": 900},
                {"displayName": "Open source LLM release", "description": "AI", "category": "science-tech", "postCount": 500},
                {"displayName": "New sci-fi trailer", "description": "Movie", "category": "entertainment", "postCount": 400},
            ]
        }
        client = BlueskyClient()
        with patch("src.bluesky_client.requests.get", return_value=fake_resp):
            ranked = client.get_trending_topics()

        self.assertEqual([t["category"] for t in ranked], ["entertainment", "science-tech", "politics"])


if __name__ == "__main__":
    unittest.main()
