import sys
import os
import time

import json

import random

import re

from datetime import datetime, timedelta, timezone

from pathlib import Path
from typing import Dict, List, Optional, Any



# Ensure UTF-8 output on Windows consoles

if sys.platform == "win32":

    try:

        sys.stdout.reconfigure(encoding="utf-8")

        sys.stderr.reconfigure(encoding="utf-8")

    except Exception:

        pass



from rich.console import Console



import config

from src.trend_hunter import TrendHunter, LINKEDIN_PILLAR_ROTATION, detect_trend_sensitivity, is_linkedin_relevant_trend

from src.ai_generator import AIGenerator

from src.twitter_client import TwitterClient

from src.bluesky_client import BlueskyClient

from src.tracker import ActivityTracker

from src.safety import SafetyEngine

from src.linkedin_state import (
    ENGAGEMENT_HISTORY_FILE,
    POST_HISTORY_FILE,
    append_post_entry,
    cadence_slot_key,
    content_hash,
    count_posts_on_date,
    engagement_count_on_date,
    last_post_at,
    linkedin_state_lock,
    load_engagement_history,
    load_post_history,
    post_is_duplicate,
    save_engagement_history,
    save_post_history,
    utc_now_iso,
)
from src.x_state import (
    complete_reservation,
    content_hash as x_content_hash,
    prepare_x_text,
    prune_unknown_reservations,
    reserve_original,
    reserve_target,
)
from src.platform_state import (
    complete_platform_action,
    reserve_platform_action,
    stable_hash,
)
from src.growth import (
    evidence_gate,
    filter_fresh_topics,
    first_comment_gate,
    is_near_duplicate_topic,
    sanitize_plan,
    sanitize_publish_text,
)



console = Console()



# Target high-engagement accounts for explosive reach across Tech, Viral Culture, Finance, and Global Discourse
VIRAL_ACCOUNTS = [
    # Talk of the Town, Cinema & Entertainment (Highest virality on X)
    "taran_adarsh",
    "HimeshMankad",
    "filmfare",
    "SacnilkEnt",
    "thetanmay",
    "peakbengaluru",
    "Zomato",
    "swiggy",
    "ANI",
    "NDTV",
    "Bhaiyyaji_Kahin",
    "kunalb11",
    # Global Tech, AI, & Founders
    "elonmusk",
    "sama",
    "satyanadella",
    "sundarpichai",
    "karpathy",
    "ylecun",
    "mkbhd",
    "levelsio",
    "paulg",
    "naval",
    # Mega-reach Indian National & Viral Culture
    "narendramodi",
    "AshwiniVaishnaw",
    "IndianTechGuide",
    # Viral Finance, Markets & Breaking News
    "WatcherGuru",
    "unusual_whales",
    "zerohedge",
    "DeItaone",
    "TrungTPhan"
]

# Growth-first reply targets: AI researchers, builders, and tools accounts.
# Engagement on these accounts converts into follows far better than generic
# entertainment threads.
GROWTH_ACCOUNTS = [
    "karpathy",
    "sama",
    "ylecun",
    "levelsio",
    "paulg",
    "simonw",
    "swyx",
    "drjimfan",
    "EMostaque",
    "demishassabis",
    "AndrewYNg",
    "JeffDean",
    "huggingface",
    "LangChainAI",
    "ollama",
    "vllm_project",
    "AIatMeta",
    "MistralAI",
    "deepseek_ai",
    "AnthropicAI",
    "OpenAI",
    "GoogleDeepMind",
    "perplexity_ai",
    "cursor_ai",
    "github",
]



def validate_topic_attachment(media_path: Optional[str], topic_title: str) -> bool:
    """
    Enforces strict topic affinity for social media attachments (GIFs, PDFs, images).
    Rejects any repeated, generic, or off-topic media to ensure zero slop.
    """
    if not media_path:
        return True

    path_obj = Path(media_path)
    if not path_obj.exists() or path_obj.stat().st_size == 0:
        return False

    raw_name = path_obj.name.lower()
    parent_name = path_obj.parent.name.lower()
    full_path_str = f"{parent_name}/{raw_name}"

    # Reject known generic / test file names
    generic_blocklist = [
        "test_code_arch", "test_token_pipe", "test_bench", "test_compress",
        "transformer_flow.gif", "casual_visual", "default_", "sample"
    ]
    for block in generic_blocklist:
        if block in full_path_str:
            return False

    # Extract significant topic words (len >= 3, non-stopwords)
    stop_words = {"the", "and", "for", "with", "how", "what", "why", "vs", "versus", "are", "from", "into"}
    title_words = [
        re.sub(r"[^a-z0-9]", "", w.lower())
        for w in topic_title.split()
    ]
    sig_words = [w for w in title_words if len(w) >= 3 and w not in stop_words]

    # If the title has significant words, at least one key word (or 2 if multiple exist) must be in the media path
    if sig_words:
        matched = sum(1 for w in sig_words if w in full_path_str)
        required = 1 if len(sig_words) <= 2 else 2
        if matched < required:
            return False

    return True


class AutomaterEngine:

    def __init__(self, dry_run: bool = False):

        self.hunter = TrendHunter()

        self.ai = AIGenerator()

        self.safety = SafetyEngine()
        self._ai_topic_reservations: set[str] = set()

        

        # Override dry_run if explicitly passed

        if dry_run:

            self.safety.dry_run = True



        self.twitter = TwitterClient(headless=True, dry_run=self.safety.dry_run)

        self.bluesky = BlueskyClient(

            handle=config.BLUESKY_HANDLE,

            app_password=config.BLUESKY_APP_PASSWORD,

            dry_run=self.safety.dry_run

        )

        

        self.history_file = config.BASE_DIR / "post_history.json"

        self.metrics_file = config.BASE_DIR / "trial_metrics.json"

        self.tracker = ActivityTracker(self.metrics_file, self.history_file)
        self.last_x_message = ""
        try:
            from src.linkedin_portfolio_manager import LinkedInPortfolioManager
            self.portfolio = LinkedInPortfolioManager(self.ai)
        except Exception:
            self.portfolio = None

    def _x_guard(self, action_type: str, start_time: float) -> bool:
        """Apply the normal trial and daily-cap policy to direct X actions."""

        trial_start = self.tracker.metrics.get("trial_meta", {}).get("trial_start_utc", "")
        active, reason = self.safety.check_trial_status(trial_start)
        if not active:
            self.last_x_message = reason
            self.tracker.record_event(
                action_type=action_type,
                status="skipped",
                target_identifier="X safety guard",
                skip_or_error_reason=reason,
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run,
            )
            return False

        allowed, reason = self.safety.can_perform_action(
            "post" if action_type == "original_post" else action_type,
            self.tracker.get_today_counts(),
        )
        if not allowed:
            self.last_x_message = reason
            self.tracker.record_event(
                action_type=action_type,
                status="skipped",
                target_identifier="X daily cap",
                skip_or_error_reason=reason,
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run,
            )
            return False
        return True

    def _reserve_platform(
        self,
        platform: str,
        action_type: str,
        identity: str,
        target: str = "",
        preview: str = "",
    ) -> tuple[Optional[str], str]:
        if self.safety.dry_run:
            return None, "Dry run"
        try:
            return reserve_platform_action(
                self.history_file,
                platform=platform,
                action_type=action_type,
                identity=identity,
                target=target,
                preview=preview,
            )
        except Exception as error:
            return None, f"Could not reserve {platform} state: {error}"

    def _complete_platform(
        self,
        reservation_id: Optional[str],
        *,
        ok: bool,
        unknown: bool = False,
        reason: str = "",
    ) -> str:
        outcome = "success" if ok else "unknown" if unknown else "failed"
        if reservation_id:
            complete_platform_action(
                self.history_file,
                reservation_id,
                outcome=outcome,
                reason=reason,
            )
        return outcome

    def _reserve_ai_topic(self, title: str) -> None:
        if not title or self.safety.dry_run:
            return
        try:
            topics = self.tracker.history.setdefault("posted_ai_topics", [])
            if title not in topics:
                topics.append(title)
                self.tracker.save_history()
                self._ai_topic_reservations.add(title)
        except Exception:
            pass

    def _commit_ai_topic(self, title: str) -> None:
        if title:
            self._ai_topic_reservations.discard(title)

    def _release_ai_topic(self, title: str) -> None:
        if not title or self.safety.dry_run or title not in self._ai_topic_reservations:
            return
        try:
            topics = self.tracker.history.get("posted_ai_topics", [])
            removed = False
            while title in topics:
                topics.remove(title)
                removed = True
            if removed:
                self.tracker.save_history()
            self._ai_topic_reservations.discard(title)
        except Exception:
            pass

    def execute_x_custom_post(self, text: str, media_path: Optional[str] = None) -> bool:
        """Publish a custom X post through the same guarded path as autopilot."""

        start_time = time.time()
        self.last_x_message = ""
        text = prepare_x_text(text)
        if not text:
            self.last_x_message = "X post text is empty."
            self.tracker.record_event(
                action_type="original_post",
                status="skipped",
                target_identifier="X input",
                skip_or_error_reason=self.last_x_message,
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run,
            )
            return False
        if not self._x_guard("original_post", start_time):
            return False

        text = self._publish_gate(
            text,
            action_type="original_post",
            target="X custom post",
            start_time=start_time,
            require_voice=True,
        )
        if not text:
            self.last_x_message = "Custom post rejected by evidence/voice gate"
            return False

        target = f"X custom post {x_content_hash(text)[:16]}"
        reservation_id = None
        if not self.safety.dry_run:
            try:
                reservation_id, reason = reserve_original(
                    self.history_file,
                    target_identifier=target,
                    text=text,
                )
            except Exception as error:
                reason = f"Could not reserve X post state: {error}"
            if not reservation_id:
                self.last_x_message = reason
                self.tracker.record_event(
                    action_type="original_post",
                    status="skipped",
                    target_identifier=target,
                    skip_or_error_reason=reason,
                    duration_seconds=time.time() - start_time,
                    is_dry_run=False,
                )
                return False

        try:
            ok = self.twitter.post_tweet(text, media_path=media_path)
        except Exception as error:
            self.twitter.last_outcome_unknown = False
            self.twitter.last_message = f"X post client error: {error}"
            ok = False
        outcome = "success" if ok else "unknown" if self.twitter.last_outcome_unknown else "failed"
        if reservation_id:
            complete_reservation(
                self.history_file,
                reservation_id,
                outcome=outcome,
                target_identifier=target,
                text=text,
                reason=self.twitter.last_message,
            )
        self.last_x_message = self.twitter.last_message or (
            "X post published." if ok else "X post failed."
        )
        self.tracker.record_event(
            action_type="original_post",
            status="success" if ok else "failed",
            target_identifier=target,
            content_preview=text,
            skip_or_error_reason="" if ok else self.last_x_message,
            duration_seconds=time.time() - start_time,
            is_dry_run=self.safety.dry_run,
        )
        return ok

    def execute_x_reply(self, tweet_url: str, target_text: str = "Viral debate") -> bool:
        """Publish a direct X reply with target reservation and cap checks."""

        start_time = time.time()
        self.last_x_message = ""
        if not tweet_url:
            self.last_x_message = "X reply URL is empty."
            self.tracker.record_event(
                action_type="reply",
                status="skipped",
                target_identifier="X input",
                skip_or_error_reason=self.last_x_message,
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run,
            )
            return False
        if not self._x_guard("reply", start_time):
            return False
        try:
            reply_text = self._publish_gate(
                self.ai.generate_sniper_reply("tweet_author", target_text or "Viral debate"),
                action_type="reply", target="tweet_author", start_time=start_time,
                source_context=target_text or "",
            )
            if not reply_text:
                return False
        except Exception as error:
            self.last_x_message = f"X reply generation failed: {error}"
            self.tracker.record_event(
                action_type="reply",
                status="failed",
                target_identifier=tweet_url,
                skip_or_error_reason=self.last_x_message,
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run,
            )
            return False

        reservation_id = None
        if not self.safety.dry_run:
            try:
                reservation_id, reason = reserve_target(
                    self.history_file,
                    action_type="reply",
                    target_identifier=tweet_url,
                    text=reply_text,
                )
            except Exception as error:
                reason = f"Could not reserve X reply state: {error}"
            if not reservation_id:
                self.last_x_message = reason
                self.tracker.record_event(
                    action_type="reply",
                    status="skipped",
                    target_identifier=tweet_url,
                    skip_or_error_reason=reason,
                    duration_seconds=time.time() - start_time,
                    is_dry_run=False,
                )
                return False

        try:
            ok = self.twitter.post_reply(tweet_url, reply_text)
        except Exception as error:
            self.twitter.last_outcome_unknown = False
            self.twitter.last_message = f"X reply client error: {error}"
            ok = False
        outcome = "success" if ok else "unknown" if self.twitter.last_outcome_unknown else "failed"
        if reservation_id:
            complete_reservation(
                self.history_file,
                reservation_id,
                outcome=outcome,
                target_identifier=tweet_url,
                text=reply_text,
                reason=self.twitter.last_message,
            )
        self.last_x_message = self.twitter.last_message or ("X reply published." if ok else "X reply failed.")
        self.tracker.record_event(
            action_type="reply",
            status="success" if ok else "failed",
            target_identifier=tweet_url,
            content_preview=reply_text,
            skip_or_error_reason="" if ok else self.last_x_message,
            duration_seconds=time.time() - start_time,
            is_dry_run=self.safety.dry_run,
        )
        return ok

    def execute_x_quote(self, tweet_url: str, target_text: str = "Viral debate") -> bool:
        """Publish a direct X quote-tweet with target reservation and caps."""

        start_time = time.time()
        self.last_x_message = ""
        if not tweet_url:
            self.last_x_message = "X quote-tweet URL is empty."
            self.tracker.record_event(
                action_type="quote_tweet",
                status="skipped",
                target_identifier="X input",
                skip_or_error_reason=self.last_x_message,
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run,
            )
            return False
        if not self._x_guard("quote_tweet", start_time):
            return False
        try:
            quote_text = self._publish_gate(
                self.ai.generate_quote_tweet_commentary("tweet_author", target_text or "Viral debate"),
                action_type="quote_tweet", target="tweet_author", start_time=start_time,
                source_context=target_text or "",
            )
            if not quote_text:
                return False
        except Exception as error:
            self.last_x_message = f"X quote-tweet generation failed: {error}"
            self.tracker.record_event(
                action_type="quote_tweet",
                status="failed",
                target_identifier=tweet_url,
                skip_or_error_reason=self.last_x_message,
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run,
            )
            return False

        reservation_id = None
        if not self.safety.dry_run:
            try:
                reservation_id, reason = reserve_target(
                    self.history_file,
                    action_type="repost",
                    target_identifier=tweet_url,
                    text=quote_text,
                )
            except Exception as error:
                reason = f"Could not reserve X quote-tweet state: {error}"
            if not reservation_id:
                self.last_x_message = reason
                self.tracker.record_event(
                    action_type="quote_tweet",
                    status="skipped",
                    target_identifier=tweet_url,
                    skip_or_error_reason=reason,
                    duration_seconds=time.time() - start_time,
                    is_dry_run=False,
                )
                return False

        try:
            ok = self.twitter.post_quote_tweet(tweet_url, quote_text)
        except Exception as error:
            self.twitter.last_outcome_unknown = False
            self.twitter.last_message = f"X quote-tweet client error: {error}"
            ok = False
        outcome = "success" if ok else "unknown" if self.twitter.last_outcome_unknown else "failed"
        if reservation_id:
            complete_reservation(
                self.history_file,
                reservation_id,
                outcome=outcome,
                target_identifier=tweet_url,
                text=quote_text,
                reason=self.twitter.last_message,
            )
        self.last_x_message = self.twitter.last_message or ("X quote-tweet published." if ok else "X quote-tweet failed.")
        self.tracker.record_event(
            action_type="quote_tweet",
            status="success" if ok else "failed",
            target_identifier=tweet_url,
            content_preview=quote_text,
            skip_or_error_reason="" if ok else self.last_x_message,
            duration_seconds=time.time() - start_time,
            is_dry_run=self.safety.dry_run,
        )
        return ok

    def execute_bluesky_custom_post(self, text: str) -> bool:
        """Publish a direct Bluesky draft with the same cap/idempotency policy."""

        start_time = time.time()
        if not text or not str(text).strip():
            self.tracker.record_event(
                action_type="bluesky_post",
                status="skipped",
                target_identifier="Bluesky input",
                skip_or_error_reason="Bluesky post text is empty.",
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run,
            )
            return False
        allowed, reason = self.safety.can_perform_action("bluesky", self.tracker.get_today_counts())
        if not allowed:
            self.tracker.record_event(
                action_type="bluesky_post",
                status="skipped",
                target_identifier="Bluesky safety guard",
                skip_or_error_reason=reason,
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run,
            )
            return False

        text = self._publish_gate(
            text,
            action_type="bluesky_post",
            target="Bluesky custom post",
            start_time=start_time,
            require_voice=True,
        )
        if not text:
            return False

        identity = f"post:{stable_hash(text)}"
        reservation_id, reservation_reason = self._reserve_platform(
            "bluesky", "post", identity, target="Bluesky direct post", preview=text
        )
        if not self.safety.dry_run and not reservation_id:
            self.tracker.record_event(
                action_type="bluesky_post",
                status="skipped",
                target_identifier="Bluesky direct post",
                content_preview=text,
                skip_or_error_reason=reservation_reason,
                duration_seconds=time.time() - start_time,
                is_dry_run=False,
            )
            return False

        try:
            ok, msg = self.bluesky.post(text)
        except Exception as error:
            ok, msg = False, f"Bluesky client error: {error}"
        self._complete_platform(
            reservation_id,
            ok=ok,
            unknown=getattr(self.bluesky, "last_outcome_unknown", False),
            reason=msg,
        )
        self.tracker.record_event(
            action_type="bluesky_post",
            status="success" if ok else "failed",
            target_identifier="Bluesky direct post",
            content_preview=text,
            skip_or_error_reason="" if ok else msg,
            duration_seconds=time.time() - start_time,
            is_dry_run=self.safety.dry_run,
        )
        return ok



    def run_single_cycle(self, force_action: str = "auto") -> bool:

        """

        Executes one verifiable cycle within the safety envelope.

        force_action can be: 'auto', 'post', 'reply', 'repost'

        """

        start_time = time.time()

        start_iso = datetime.now(timezone.utc).isoformat()

        console.print(f"\n[cyan]⏱️  Cycle triggered at {start_iso} (Dry Run: {self.safety.dry_run})[/cyan]")



        # 1. Check Global Trial Status & Window

        trial_start = self.tracker.metrics.get("trial_meta", {}).get("trial_start_utc", "")

        is_active, status_msg = self.safety.check_trial_status(trial_start)

        if not is_active:

            console.print(f"[bold red]⛔ Trial Safety Stop: {status_msg}[/bold red]")

            self.tracker.record_event(

                action_type="lifecycle",

                status="skipped",

                skip_or_error_reason=status_msg,

                duration_seconds=time.time() - start_time,

                is_dry_run=self.safety.dry_run

            )

            return False



        # 2. Get today's quota usage

        today_counts = self.tracker.get_today_counts()

        console.print(

            f"[dim]Today's Verifiable Totals -> Original: {today_counts['original_posts']}/{self.safety.max_daily_original} | "

            f"Replies: {today_counts['replies']}/{self.safety.max_daily_replies} | "

            f"Reposts: {today_counts['reposts']}/{self.safety.max_daily_reposts} | "

            f"Total: {today_counts['total_actions']}/{self.safety.max_daily_total}[/dim]"

        )



        # 3. Determine action type
        valid_forces = ("post", "reply", "repost", "mentions", "debate-sniper", "indian", "bluesky", "bluesky-replies", "linkedin", "linkedin-replies", "linkedin-peers", "omnichannel", "post-all")
        if force_action in valid_forces:
            action_choice = force_action
        else:
            action_choice = "omnichannel"

        # 4. Enforce quota check
        can_proceed, reason = self.safety.can_perform_action(action_choice, today_counts)

        if not can_proceed:

            console.print(f"[yellow]⚠️ Action '{action_choice}' blocked: {reason}[/yellow]")

            # Attempt fallback to alternative action if total limit is not exceeded

            linkedin_only = action_choice in ("linkedin", "linkedin-replies", "linkedin-peers")
            if force_action == "auto" and not linkedin_only and today_counts.get("total_actions", 0) < self.safety.max_daily_total:

                fallbacks = [a for a in ["reply", "post", "repost"] if a != action_choice]

                for fb in fallbacks:

                    fb_ok, _ = self.safety.can_perform_action(fb, today_counts)

                    if fb_ok:

                        console.print(f"[green]Falling back to action: '{fb}'[/green]")

                        action_choice = fb

                        can_proceed = True

                        break



            if not can_proceed:

                self.tracker.record_event(

                    action_type=action_choice,

                    status="skipped",

                    skip_or_error_reason=reason,

                    duration_seconds=time.time() - start_time,

                    is_dry_run=self.safety.dry_run

                )

                return False



        # 5. Dispatch chosen action
        if action_choice in ("omnichannel", "post-all"):
            results = self.run_six_hour_omnichannel_cycle()
            return any(results.values())
        elif action_choice == "mentions":
            return self._execute_x_mentions_replies(start_time)
        elif action_choice == "debate-sniper":
            return self._execute_x_debate_sniper(start_time)
        elif action_choice == "indian":
            return self._execute_indian_engagement(start_time)
        elif action_choice == "reply":
            ok = self._execute_sniper_reply(start_time)
            if not ok:
                if self.twitter.last_outcome_unknown:
                    console.print("[red]X reply outcome is unknown; stopping without retry to prevent a duplicate.[/red]")
                    return False
                console.print("[yellow]Reply mode skipped/failed. Falling back to 𝕏 post...[/yellow]")
                return self._execute_original_post(start_time)
            return ok
        elif action_choice == "repost":
            ok = self._execute_quote_tweet(start_time)
            if not ok:
                if self.twitter.last_outcome_unknown:
                    console.print("[red]X quote-tweet outcome is unknown; stopping without retry to prevent a duplicate.[/red]")
                    return False
                console.print("[yellow]Quote tweet mode skipped/failed. Falling back to 𝕏 post...[/yellow]")
                return self._execute_original_post(start_time)
            return ok
        elif action_choice == "bluesky":
            return self._execute_bluesky_post(start_time)
        elif action_choice == "linkedin":
            # Scheduled/CLI runs must honour the shared daily cap and cooldown.
            # force=True is reserved for explicit dashboard/manual overrides.
            return self._execute_linkedin_post(start_time, force=False)
        elif action_choice == "linkedin-replies":
            return self._execute_linkedin_comment_replies(start_time)
        elif action_choice == "linkedin-peers":
            return self._execute_linkedin_peer_engagement(start_time)
        elif action_choice == "bluesky-replies":
            return self._execute_bluesky_sniper_replies(start_time)
        else:
            return self._execute_original_post(start_time)



    def _pick_trending_target(self, history_key: str) -> Optional[Dict[str, Any]]:
        """Pick the highest-engagement unreplied tweet, biased toward AI/tech accounts."""
        already_used = set(self.tracker.history.get(history_key, []))
        try:
            released = prune_unknown_reservations(self.history_file)
            if released:
                console.print(f"[dim]Released {released} stale unknown X reservations.[/dim]")
        except Exception:
            pass
        # AI-engineering accounts only. The old viral/gossip list produced
        # off-niche roasts on a personal developer profile (red-team veto).
        accounts = random.sample(GROWTH_ACCOUNTS, min(8, len(GROWTH_ACCOUNTS)))
        best: Optional[Dict[str, Any]] = None
        target_account = ""

        if not self.safety.dry_run:
            try:
                if not self.twitter.is_logged_in():
                    console.print("[yellow]X session is not authenticated. Skipping reply discovery early.[/yellow]")
                    self.tracker.record_event(
                        action_type="reply",
                        status="skipped",
                        target_identifier="X session",
                        skip_or_error_reason="X browser session not authenticated; discovery skipped",
                        duration_seconds=0,
                        is_dry_run=False,
                    )
                    return None
            except Exception as exc:
                console.print(f"[dim]X session check note: {exc}[/dim]")

        try:
            batch = self.twitter.get_top_tweets_from_accounts(accounts, limit=2)
        except Exception as exc:
            console.print(f"[dim]Batch profile scan note: {exc}[/dim]")
            batch = []

        for tweet in batch:
            url = tweet.get("tweet_url")
            if not url or url in already_used:
                continue
            if best is None or tweet.get("engagement_score", 0) > best.get("engagement_score", 0):
                best = dict(tweet)
                target_account = tweet.get("username") or ""

        if best is None:
            try:
                trends = self.hunter.get_candidate_trends(platform="x", limit=5)
                queries = [t.get("title", "") for t in trends if t.get("title")]
            except Exception:
                queries = []
            queries += [
                "LLM benchmark", "inference cost", "AI agents", "GPU memory",
                "open source model", "context window", "fine-tuning", "vibe coding",
            ]
            for query in queries[:8]:
                try:
                    for res in self.twitter.search_public_tweets(query, limit=5):
                        url = res.get("tweet_url")
                        if not url or url in already_used:
                            continue
                        if best is None or res.get("engagement_score", 0) > best.get("engagement_score", 0):
                            best = dict(res)
                            target_account = res.get("author") or "user"
                except Exception as exc:
                    console.print(f"[dim]Trending search note: {exc}[/dim]")

        if best:
            best["target_account"] = target_account
        return best

    def _execute_sniper_reply(self, start_time: float) -> bool:

        """Finds a viral account, extracts latest tweet, and replies with high-engagement AI take."""

        console.print("[bold yellow]🎯 Mode: Sniper Reply on Viral Account[/bold yellow]")
        self.twitter.last_outcome_unknown = False

        

        tweet_data = self._pick_trending_target("replied_urls")
        if not tweet_data:
            self.tracker.record_event(
                action_type="reply",
                status="skipped",
                target_identifier="High-engagement target",
                skip_or_error_reason="No high-engagement unreplied trending tweet found",
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run,
            )
            console.print("[yellow]No high-engagement unreplied tweet found. Skipping X engagement.[/yellow]")
            return False

        tweet_url = tweet_data.get("tweet_url")
        tweet_text = tweet_data.get("tweet_text")
        target_account = tweet_data.get("target_account", "user")
        console.print(f"[bold]Target Tweet (@{target_account}) [engagement {tweet_data.get('engagement_score', 0)}]:[/bold] {tweet_text[:80]}...")

        self.tracker.metrics["lifetime_summary"]["ai_generation_requests"] += 1

        try:

            reply_content = self._publish_gate(
                self.ai.generate_sniper_reply(target_account, tweet_text),
                action_type="reply", target=target_account, start_time=start_time,
                source_context=tweet_text or "",
            )
            if not reply_content:
                return False

        except Exception as e:

            self.tracker.metrics["lifetime_summary"]["ai_generation_failures"] += 1

            console.print(f"[red]AI Generation Error: {e}[/red]")

            self.tracker.record_event(

                action_type="reply",

                status="failed",

                target_identifier=tweet_url,

                skip_or_error_reason=f"AI generation failed: {e}",

                duration_seconds=time.time() - start_time,

                is_dry_run=self.safety.dry_run

            )

            return False



        console.print(f"[green]Generated Reply Draft:[/green] {reply_content}")



        reservation_id = None
        if not self.safety.dry_run:
            try:
                reservation_id, reservation_reason = reserve_target(
                    self.history_file,
                    action_type="reply",
                    target_identifier=tweet_url,
                    text=reply_content,
                )
            except Exception as error:
                reservation_reason = f"Could not reserve X reply state: {error}"
            if not reservation_id:
                self.tracker.record_event(
                    action_type="reply",
                    status="skipped",
                    target_identifier=tweet_url,
                    skip_or_error_reason=reservation_reason,
                    duration_seconds=time.time() - start_time,
                    is_dry_run=False,
                )
                return False

        try:
            success = self.twitter.post_reply(tweet_url, reply_content)
        except Exception as error:
            self.twitter.last_outcome_unknown = False
            self.twitter.last_message = f"X reply client error: {error}"
            success = False
        outcome = "success" if success else "unknown" if self.twitter.last_outcome_unknown else "failed"
        if reservation_id:
            complete_reservation(
                self.history_file,
                reservation_id,
                outcome=outcome,
                target_identifier=tweet_url,
                text=reply_content,
                reason=self.twitter.last_message,
            )

        status = "success" if success else "failed"

        self.tracker.record_event(

            action_type="reply",

            status=status,

            target_identifier=tweet_url,

            content_preview=reply_content,

            skip_or_error_reason="" if success else self.twitter.last_message or "Playwright selector or network failure",

            duration_seconds=time.time() - start_time,

            is_dry_run=self.safety.dry_run

        )

        if success:

            console.print("[bold green]✅ Successfully sniped reply![/bold green]")

        return success



    def _execute_quote_tweet(self, start_time: float) -> bool:

        """Finds a viral tweet and Quote-Tweets it with commentary ('masala on top')."""

        console.print("[bold blue]🔁 Mode: Quote-Tweet ('Repost with Masala')[/bold blue]")
        self.twitter.last_outcome_unknown = False

        

        tweet_data = self._pick_trending_target("reposted_urls")
        if not tweet_data:
            self.tracker.record_event(
                action_type="quote_tweet",
                status="skipped",
                target_identifier="High-engagement target",
                skip_or_error_reason="No high-engagement unquoted trending tweet found",
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run,
            )
            console.print("[yellow]No high-engagement unquoted tweet found. Skipping X quote-tweet.[/yellow]")
            return False

        tweet_url = tweet_data.get("tweet_url")
        tweet_text = tweet_data.get("tweet_text")
        target_account = tweet_data.get("target_account", "user")
        console.print(f"[bold]Target Tweet (@{target_account}) [engagement {tweet_data.get('engagement_score', 0)}]:[/bold] {tweet_text[:80]}...")

        self.tracker.metrics["lifetime_summary"]["ai_generation_requests"] += 1

        try:

            commentary = self._publish_gate(
                self.ai.generate_quote_tweet_commentary(target_account, tweet_text),
                action_type="quote_tweet", target=target_account, start_time=start_time,
                source_context=tweet_text or "",
            )
            if not commentary:
                return False

        except Exception as e:

            self.tracker.metrics["lifetime_summary"]["ai_generation_failures"] += 1

            console.print(f"[red]AI Generation Error: {e}[/red]")

            self.tracker.record_event(

                action_type="quote_tweet",

                status="failed",

                target_identifier=tweet_url,

                skip_or_error_reason=f"AI generation failed: {e}",

                duration_seconds=time.time() - start_time,

                is_dry_run=self.safety.dry_run

            )

            return False



        console.print(f"[green]Generated Quote Draft:[/green] {commentary}")



        reservation_id = None
        if not self.safety.dry_run:
            try:
                reservation_id, reservation_reason = reserve_target(
                    self.history_file,
                    action_type="repost",
                    target_identifier=tweet_url,
                    text=commentary,
                )
            except Exception as error:
                reservation_reason = f"Could not reserve X quote-tweet state: {error}"
            if not reservation_id:
                self.tracker.record_event(
                    action_type="quote_tweet",
                    status="skipped",
                    target_identifier=tweet_url,
                    skip_or_error_reason=reservation_reason,
                    duration_seconds=time.time() - start_time,
                    is_dry_run=False,
                )
                return False

        try:
            success = self.twitter.post_quote_tweet(tweet_url, commentary)
        except Exception as error:
            self.twitter.last_outcome_unknown = False
            self.twitter.last_message = f"X quote-tweet client error: {error}"
            success = False
        outcome = "success" if success else "unknown" if self.twitter.last_outcome_unknown else "failed"
        if reservation_id:
            complete_reservation(
                self.history_file,
                reservation_id,
                outcome=outcome,
                target_identifier=tweet_url,
                text=commentary,
                reason=self.twitter.last_message,
            )

        status = "success" if success else "failed"

        self.tracker.record_event(

            action_type="quote_tweet",

            status=status,

            target_identifier=tweet_url,

            content_preview=commentary,

            skip_or_error_reason="" if success else self.twitter.last_message or "Playwright quote-tweet failure",

            duration_seconds=time.time() - start_time,

            is_dry_run=self.safety.dry_run

        )

        if success:

            console.print("[bold green]✅ Successfully published quote tweet![/bold green]")

        return success




    def _execute_x_mentions_replies(self, start_time: float) -> bool:
        """Checks incoming mentions and replies wittily to build authentic community."""
        console.print("[bold cyan]📬 Mode: 𝕏 Community Mentions & Audience Replies[/bold cyan]")
        mentions = self.twitter.get_incoming_mentions(limit=3)
        if not mentions:
            console.print("[dim]No unreplied mentions found. All caught up![/dim]")
            return True

        replied_count = 0
        for m in mentions:
            tweet_url = m.get("tweet_url")
            author = m.get("author")
            text = m.get("tweet_text")
            if not tweet_url or tweet_url in self.tracker.history.get("replied_urls", []):
                continue

            console.print(f"[bold]Mention from @{author}:[/bold] {text[:70]}...")
            try:
                reply = self.ai.generate_audience_reply(author, text)
            except Exception as e:
                console.print(f"[red]Reply AI error: {e}[/red]")
                continue

            console.print(f"[green]Audience Reply:[/green] {reply}")
            if not self.safety.dry_run:
                ok = self.twitter.post_reply(tweet_url, reply)
                if ok:
                    self.tracker.record_event(
                        action_type="reply",
                        status="success",
                        target_identifier=tweet_url,
                        content_preview=reply,
                        duration_seconds=time.time() - start_time,
                        is_dry_run=False
                    )
                    replied_count += 1
            else:
                print(f"[TwitterClient] [DRY RUN] Would reply to mention from @{author}: {reply}")
                replied_count += 1

        console.print(f"[green]✅ Processed {replied_count} mention reply(ies).[/green]")
        return True

    def _execute_x_debate_sniper(self, start_time: float) -> bool:
        """Searches active debates across 𝕏 and drops a high-signal contrarian comment."""
        console.print("[bold yellow]🔥 Mode: 𝕏 Live Debate Search & Sniper[/bold yellow]")
        topics = self.hunter.get_x_unfiltered_topics()
        topic = random.choice(topics) if topics else {"title": "Tech & AI debates"}
        search_query = topic.get("title", "AI")
        
        results = self.twitter.search_public_tweets(search_query, limit=4)
        target_tweet = None
        for r in results:
            url = r.get("tweet_url")
            if url and url not in self.tracker.history.get("replied_urls", []):
                target_tweet = r
                break

        if not target_tweet:
            console.print("[dim]No unreplied debate tweets found in search. Falling back to account sniper...[/dim]")
            return self._execute_sniper_reply(start_time)

        console.print(f"[bold]Debate Target (@{target_tweet['author']}):[/bold] {target_tweet['tweet_text'][:80]}...")
        reply_take = self.ai.generate_debate_comprehension(search_query, target_tweet["tweet_text"])
        console.print(f"[green]Generated Debate Take:[/green] {reply_take}")

        if not self.safety.dry_run:
            ok = self.twitter.post_reply(target_tweet["tweet_url"], reply_take)
            self.tracker.record_event(
                action_type="reply",
                status="success" if ok else "failed",
                target_identifier=target_tweet["tweet_url"],
                content_preview=reply_take,
                duration_seconds=time.time() - start_time,
                is_dry_run=False
            )
            return ok
        else:
            print(f"[TwitterClient] [DRY RUN] Would reply to debate {target_tweet['tweet_url']}: {reply_take}")
            return True


    def _execute_indian_engagement(self, start_time: float) -> bool:
        """Monitors high-influence Indian accounts, enqueues opportunities, and publishes approved replies."""
        console.print("[bold cyan]🇮🇳 Mode: High-Influence Indian Public Engagement[/bold cyan]")
        from src.indian_influence_engine import IndianEngagementEngine
        engine = IndianEngagementEngine(
            twitter_client=self.twitter,
            ai_generator=self.ai,
            tracker=self.tracker
        )
        # 1. Publish approved opportunity if available
        published = engine.process_approved_queue(dry_run=self.safety.dry_run, max_actions=1)
        if published > 0:
            console.print(f"[bold green]✅ Published {published} queued Indian engagement reply![/bold green]")
            return True

        # 2. Monitor accounts & enqueue fresh opportunities
        discovered = engine.monitor_and_discover_opportunities(sample_size=3)
        return len(discovered) > 0

    def _execute_original_post(self, start_time: float) -> bool:

        """Discovers trending topics and posts a polarizing hot take."""

        console.print("[bold magenta]🚀 Mode: Unfiltered Sarcastic / Hot Take (𝕏)[/bold magenta]")

        # The omnichannel path must honour the same daily caps as direct CLI actions.
        if not self._x_guard("original_post", start_time):
            return False

        # 1. Primary: Discover candidate trends from Trend Intelligence system
        trends = []
        try:
            trends = self.hunter.get_candidate_trends(platform="x", limit=15, include_sensitive=True)
        except Exception as e:
            console.print(f"[dim]Trend Intelligence candidate fetch note: {e}[/dim]")

        # 1b. Growth-first blend: AI/tech pillars lead most original posts.
        # Pure trending-topic chasing competes with millions of accounts and does
        # not compound an audience.
        try:
            growth_topics = self.hunter.get_x_growth_topics()
        except Exception:
            growth_topics = []
        if growth_topics:
            if random.random() < 0.7:
                trends = growth_topics + trends
            else:
                trends = trends + growth_topics

        # Hard niche filter. Historical data showed 87% of shipped X posts were
        # sport/politics/finance/memes. Only AI-engineering pillars ship now.
        def _on_niche_x(topic: dict) -> bool:
            category = str(topic.get("category", "")).lower()
            source = str(topic.get("source", "")).lower()
            off_niche = {
                "viral_culture", "wealth_finance", "work_life_debates",
                "sports", "entertainment", "politics", "cinema", "celebrity",
            }
            if category in off_niche or source in {"casual topics", "viral culture"}:
                return False
            return True

        trends = [t for t in trends if _on_niche_x(t)]

        # 2. Fallback: only the curated builder bank or on-niche live signals.
        # Generic casual topics are never used for autonomous X posts.
        if not trends:
            try:
                trends = [t for t in self.hunter.get_candidate_trends(platform="x", limit=15) if _on_niche_x(t)]
            except Exception:
                trends = []
        if not trends:
            try:
                trends = list(self.hunter.get_x_growth_topics())
            except Exception:
                trends = []

        if not trends:
            console.print("[red]No topics discovered. Skipping...[/red]")
            self.tracker.record_event(
                action_type="original_post",
                status="skipped",
                skip_or_error_reason="Trend discovery returned 0 items",
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run
            )
            return False

        # Select an unused, non-sensitive topic for autonomous publishing
        selected_trend = None
        posted_history = set(self.tracker.history.get("posted_tweets", []))
        for t in trends:
            t_title = t.get("title", "")
            if not t_title or t_title in posted_history:
                continue
            # Sensitive topics must NOT be automatically published autonomously
            if t.get("is_sensitive", False):
                console.print(f"[yellow]⚠️ Trend '{t_title}' flagged as sensitive. Skipping autonomous publishing to require manual review.[/yellow]")
                continue
            selected_trend = t
            break

        # Fallback to curated builder topics if every live candidate was used or sensitive.
        if not selected_trend:
            try:
                legacy_topics = [
                    t for t in self.hunter.get_x_growth_topics()
                    if str(t.get("title", "")) not in posted_history and not t.get("is_sensitive", False)
                ]
            except Exception:
                legacy_topics = []
            for t in legacy_topics:
                t_title = t.get("title", "")
                if not t_title or t_title in posted_history:
                    continue
                # Enforce sensitivity classification on legacy fallback candidates
                is_sens, _ = detect_trend_sensitivity(t_title, t.get("context", t.get("summary", "")), "breaking_news")
                if is_sens:
                    continue
                selected_trend = t
                break

        # If every candidate and fallback topic is sensitive or used, safely skip autonomous post
        if not selected_trend:
            console.print("[yellow]⚠️ All candidate and fallback topics are flagged as sensitive or already used. Skipping autonomous publishing cycle.[/yellow]")
            self.tracker.record_event(
                action_type="original_post",
                status="skipped",
                skip_or_error_reason="All candidate and fallback topics are sensitive or already posted",
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run
            )
            return False

        console.print(f"[bold]𝕏 Topic:[/bold] {selected_trend['title']}")

        # Build enriched context with summary, source, category, and URL
        context_parts = []
        raw_summary = selected_trend.get("summary") or selected_trend.get("context") or ""
        if raw_summary and raw_summary != selected_trend["title"]:
            context_parts.append(raw_summary)
        source_name = selected_trend.get("source")
        if source_name and str(source_name).strip().lower() != "engineering briefs":
            context_parts.append(f"Source: {source_name}")
        cat = selected_trend.get("category")
        if cat:
            context_parts.append(f"Category: {cat}")
        enriched_context = " | ".join(context_parts) if context_parts else raw_summary

        self.tracker.metrics["lifetime_summary"]["ai_generation_requests"] += 1

        try:
            hot_take = self.ai.generate_hot_take(
                selected_trend["title"],
                enriched_context
            )
        except Exception as e:

            self.tracker.metrics["lifetime_summary"]["ai_generation_failures"] += 1

            console.print(f"[red]AI Generation Error: {e}[/red]")

            self.tracker.record_event(

                action_type="original_post",

                status="failed",

                target_identifier=selected_trend["title"],

                skip_or_error_reason=f"AI generation failed: {e}",

                duration_seconds=time.time() - start_time,

                is_dry_run=self.safety.dry_run

            )

            return False



        x_source_ctx = str(selected_trend.get("summary") or "")
        x_ok, x_cleaned, x_issues = evidence_gate(
            hot_take,
            topic_title=selected_trend["title"],
            source_context=x_source_ctx,
            require_question=False,
            require_voice=True,
        )
        if not x_ok:
            rewrite_fn = getattr(self.ai, "rewrite_for_evidence_gate", None)
            if callable(rewrite_fn):
                console.print(
                    f"[yellow]↩️ X draft hit evidence gate ({'; '.join(x_issues[:3])}); rewriting once...[/yellow]"
                )
                rewritten_take = rewrite_fn(
                    x_cleaned or hot_take,
                    x_issues,
                    topic=selected_trend["title"],
                    platform="x",
                    require_question=False,
                    max_chars=270,
                )
                if rewritten_take:
                    hot_take = rewritten_take

        hot_take = self._publish_gate(
            hot_take,
            action_type="original_post",
            target=selected_trend["title"],
            start_time=start_time,
            source_context=x_source_ctx,
            require_voice=True,
        )
        if not hot_take:
            return False
        console.print(f"[green]Generated Hot Take Draft:[/green] {hot_take}")



        # Text-only tweets on X: visual attachments removed completely for clean, native engagement
        twitter_media = None

        # 1. Post to X (Twitter) - Clean text-only tweet
        reservation_id = None
        if not self.safety.dry_run:
            try:
                reservation_id, reservation_reason = reserve_original(
                    self.history_file,
                    target_identifier=selected_trend["title"],
                    text=hot_take,
                )
            except Exception as error:
                reservation_reason = f"Could not reserve X post state: {error}"
            if not reservation_id:
                self.tracker.record_event(
                    action_type="original_post",
                    status="skipped",
                    target_identifier=selected_trend["title"],
                    skip_or_error_reason=reservation_reason,
                    duration_seconds=time.time() - start_time,
                    is_dry_run=False,
                )
                return False

        try:
            success = self.twitter.post_tweet(hot_take, media_path=twitter_media)
        except Exception as error:
            self.twitter.last_outcome_unknown = False
            self.twitter.last_message = f"X post client error: {error}"
            success = False
        outcome = "success" if success else "unknown" if self.twitter.last_outcome_unknown else "failed"
        if reservation_id:
            complete_reservation(
                self.history_file,
                reservation_id,
                outcome=outcome,
                target_identifier=selected_trend["title"],
                text=hot_take,
                reason=self.twitter.last_message,
            )
        status = "success" if success else "failed"
        self.last_x_message = self.twitter.last_message or (
            "X post published." if success else "X post failed."
        )
        self.tracker.record_event(
            action_type="original_post",
            status=status,
            target_identifier=selected_trend["title"],
            content_preview=hot_take,
            skip_or_error_reason="" if success else self.twitter.last_message or "Playwright compose failure",
            duration_seconds=time.time() - start_time,
            is_dry_run=self.safety.dry_run
        )
        if success:
            console.print("[bold green]✅ Successfully published tweet on 𝕏![/bold green]")
            self._record_x_outcome(
                posted_at=utc_now_iso(),
                title=selected_trend["title"],
                text=hot_take,
            )
            try:
                self.tracker.history.setdefault("posted_tweets", []).append(selected_trend["title"])
                self.tracker.save_history()
            except Exception:
                pass
            return True
        else:
            console.print("[yellow]⚠️ 𝕏 post could not be published.[/yellow]")
            return False
    def _execute_bluesky_post(self, start_time: float) -> bool:
        """Generates a developer-focused Bluesky take from a trending topic and publishes it."""
        console.print("[bold cyan]🦋 Mode: Bluesky Auto Post (AT Protocol)[/bold cyan]")

        today_counts = self.tracker.get_today_counts()
        allowed, reason = self.safety.can_perform_action("bluesky", today_counts)
        if not allowed:
            self.tracker.record_event(
                action_type="bluesky_post",
                status="skipped",
                target_identifier="Bluesky daily cap",
                skip_or_error_reason=reason,
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run,
            )
            return False

        # Vary daily Bluesky posts naturally between 1 and cap (1-3/day),
        # while holding one slot for the ~17:30 IST (12:00 UTC) window.
        max_bsky_cap = max(1, int(self.safety.caps.get("bluesky_posts", 3) or 3))
        if max_bsky_cap > 1:
            now_utc_str = utc_now_iso()
            utc_hour = int(now_utc_str[11:13])
            day_seed = int(stable_hash(now_utc_str[:10])[:8], 16)
            # Vary daily Bluesky posts naturally between 4 and 5 when cap >= 5
            # so every day covers a mix of live trending discussions.
            daily_target = (
                4 + (day_seed % 2)
                if max_bsky_cap >= 5
                else max(1, max_bsky_cap)
            )
            done_today = int(today_counts.get("bluesky_posts", 0) or 0)
            if done_today >= daily_target:
                self.tracker.record_event(
                    action_type="bluesky_post",
                    status="skipped",
                    target_identifier="Bluesky varied daily target",
                    skip_or_error_reason=f"Bluesky varied daily target reached ({done_today}/{daily_target}).",
                    duration_seconds=time.time() - start_time,
                    is_dry_run=self.safety.dry_run,
                )
                return False
            # Before 11:00 UTC (16:30 IST), reserve the last daily slot for the ~17:30 IST window
            if utc_hour < 11 and (done_today + 1) >= daily_target:
                self.tracker.record_event(
                    action_type="bluesky_post",
                    status="skipped",
                    target_identifier="Bluesky 17:30 IST slot",
                    skip_or_error_reason=f"Holding final Bluesky slot ({done_today}/{daily_target}) for ~17:30 IST.",
                    duration_seconds=time.time() - start_time,
                    is_dry_run=self.safety.dry_run,
                )
                return False

        # Cross-platform deduplication across Bluesky, LinkedIn, and X
        used_topics = set()
        for t in self.tracker.history.get("posted_tweets", []):
            clean = re.sub(r"^(bsky|th|li|rd):\s*", "", str(t)).strip().lower()
            if clean:
                used_topics.add(clean)
        for t in self.tracker.history.get("posted_ai_topics", []):
            clean = str(t).strip().lower()
            if clean:
                used_topics.add(clean)
        try:
            from src.linkedin_state import load_post_history, POST_HISTORY_FILE
            for p in load_post_history(POST_HISTORY_FILE).get("posts", []):
                t = str(p.get("title", "")).strip().lower()
                if t:
                    used_topics.add(t)
        except Exception:
            pass

        used_topics_list = list(used_topics)
        live_bsky_trends = [
            t for t in self.bluesky.get_trending_topics(limit=25)
            if str(t.get("title", "")).strip().lower() not in used_topics
            and not is_near_duplicate_topic(str(t.get("title", "")), used_topics_list)
        ]

        # Fallback tech trends if Trending Tab has no fresh items
        candidate_trends = [
            t for t in self.hunter.get_linkedin_topics()
            if str(t.get("title", "")).strip().lower() not in used_topics
            and not is_near_duplicate_topic(str(t.get("title", "")), used_topics_list)
        ]

        media_path = None
        selected_trend = None

        if live_bsky_trends:
            selected_trend = live_bsky_trends[0]
            console.print(
                f"[bold]🔥 Bluesky Trending Tab ({selected_trend.get('category', 'trending')}):[/bold] {selected_trend['title']}"
            )
            self.tracker.metrics["lifetime_summary"]["ai_generation_requests"] += 1
            bsky_take = self.ai.generate_bluesky_take(
                selected_trend["title"],
                selected_trend.get("summary", ""),
                category=selected_trend.get("category", ""),
            )
        else:
            trends = candidate_trends or self.hunter.get_linkedin_topics()
            if not trends:
                console.print("[dim]No unposted trends found. Ideating fresh topic via AI Content Creator for Bluesky...[/dim]")
                selected_trend = self.ai.ideate_autonomous_tech_topic(recent_topics=list(used_topics)[-30:])
            else:
                selected_trend = trends[0]
            self.tracker.metrics["lifetime_summary"]["ai_generation_requests"] += 1
            bsky_take = self.ai.generate_bluesky_take(
                selected_trend["title"],
                selected_trend.get("summary", ""),
                category=selected_trend.get("category", "science-tech"),
            )

        bsky_take = self._publish_gate(
            bsky_take,
            action_type="bluesky_post",
            target=selected_trend["title"],
            start_time=start_time,
            source_context=str(selected_trend.get("summary") or ""),
            require_voice=(selected_trend.get("category") == "science-tech"),
        )
        if not bsky_take:
            return False
        console.print(f"[green]Generated Bluesky Draft:[/green] {bsky_take}")

        if not self.safety.dry_run and not self.bluesky.is_configured():
            console.print("[yellow]⚠️ Bluesky credentials not configured. Skipping publish.[/yellow]")
            self.tracker.record_event(
                action_type="bluesky_post",
                status="skipped",
                target_identifier=selected_trend["title"],
                content_preview=bsky_take,
                skip_or_error_reason="Bluesky credentials not configured",
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run
            )
            return False

        identity = f"post:{stable_hash(bsky_take)}"
        reservation_id, reservation_reason = self._reserve_platform(
            "bluesky",
            "post",
            identity,
            target=selected_trend["title"],
            preview=bsky_take,
        )
        if not self.safety.dry_run and not reservation_id:
            self.tracker.record_event(
                action_type="bluesky_post",
                status="skipped",
                target_identifier=selected_trend["title"],
                content_preview=bsky_take,
                skip_or_error_reason=reservation_reason,
                duration_seconds=time.time() - start_time,
                is_dry_run=False,
            )
            return False

        # Clean text-only post on Bluesky: visual media removed completely for maximum quality & speed
        media_path = None

        try:
            ok, msg = self.bluesky.post(bsky_take, media_path=media_path)
        except Exception as error:
            ok, msg = False, f"Bluesky client error: {error}"
        outcome = self._complete_platform(
            reservation_id,
            ok=ok,
            unknown=getattr(self.bluesky, "last_outcome_unknown", False),
            reason=msg,
        )
        status = "success" if ok else "failed"
        self.tracker.record_event(
            action_type="bluesky_post",
            status=status,
            target_identifier=selected_trend["title"],
            content_preview=bsky_take,
            skip_or_error_reason="" if ok else msg,
            duration_seconds=time.time() - start_time,
            is_dry_run=self.safety.dry_run
        )

        if ok:
            console.print(f"[bold cyan]✅ {msg}[/bold cyan]")
            self._record_bluesky_outcome(
                posted_at=utc_now_iso(),
                title=selected_trend["title"],
                ref=str(msg or ""),
            )
            try:
                self.tracker.history.setdefault("posted_tweets", []).append(f"bsky:{selected_trend['title']}")
                self.tracker.save_history()
            except Exception:
                pass
        else:
            console.print(f"[red]Bluesky publish failed: {msg}[/red]")

        return ok


    def execute_linkedin_custom_post(self, text: str) -> bool:
        """Publish dashboard/CLI text through the same LinkedIn safety policy."""

        return self._execute_linkedin_post(time.time(), custom_text=text, force=True)


    def execute_linkedin_topic_post(self, topic: str) -> bool:
        """Publish an executive article on a user-specified topic through LinkedIn Portfolio Manager."""
        return self._execute_linkedin_post(time.time(), custom_topic=topic, force=True)

    def _scrub_unsourced_numbers(self, value, source_context: str = ""):
        """Remove fabricated metrics from visual specs before they are rendered."""
        from src.growth import validate_no_number_without_source

        if isinstance(value, dict):
            return {k: self._scrub_unsourced_numbers(v, source_context) for k, v in value.items()}
        if isinstance(value, list):
            return [self._scrub_unsourced_numbers(v, source_context) for v in value]
        if isinstance(value, str):
            ok, _ = validate_no_number_without_source(value, source_context)
            if not ok:
                return "Measure this in your own environment."
        return value

    def _publish_gate(
        self,
        text: str,
        *,
        action_type: str,
        target: str,
        start_time: float,
        source_context: str = "",
        require_voice: bool = False,
        allow_question_hook: bool = False,
    ) -> Optional[str]:
        """Reject fabricated numbers and template openers on X/Bluesky too."""
        ok, cleaned, issues = evidence_gate(
            text,
            topic_title=target or "",
            source_context=source_context,
            require_question=False,
            require_voice=require_voice,
            easy_medium=allow_question_hook,
        )
        if ok:
            return cleaned
        reason = "; ".join(issues[:4])
        console.print(f"[yellow]↩️ {action_type} blocked by evidence gate: {reason}[/yellow]")
        self.tracker.record_event(
            action_type=action_type,
            status="skipped",
            target_identifier=target or "Evidence gate",
            skip_or_error_reason=reason,
            duration_seconds=time.time() - start_time,
            is_dry_run=self.safety.dry_run,
        )
        return None

    def _ensure_linkedin_evidence_gate(
        self,
        text: str,
        *,
        topic_title: str,
        topic_summary: str = "",
        concept_a: str = "",
        concept_b: str = "",
        allow_deterministic_fallback: bool = True,
    ) -> tuple[bool, str, list[str]]:
        """Run evidence_gate on a LinkedIn draft, rewriting or falling back if needed."""
        source_ctx = f"{topic_title}\n{topic_summary}".strip()
        ok, cleaned, issues = evidence_gate(
            text,
            topic_title=topic_title,
            source_context=source_ctx,
            require_question=True,
            require_voice=False,
            easy_medium=True,
        )
        if ok:
            return True, cleaned, []

        rewrite_fn = getattr(self.ai, "rewrite_for_evidence_gate", None)
        if callable(rewrite_fn):
            for _ in range(2):
                console.print(
                    f"[yellow]↩️ Draft rejected by evidence gate ({'; '.join(issues[:3])}); rewriting...[/yellow]"
                )
                rewritten = rewrite_fn(
                    cleaned or text,
                    issues,
                    topic=topic_title,
                    platform="linkedin",
                    require_question=True,
                    max_chars=2400,
                )
                if rewritten:
                    ok, cleaned, issues = evidence_gate(
                        rewritten,
                        topic_title=topic_title,
                        source_context=source_ctx,
                        require_question=True,
                        require_voice=False,
                        easy_medium=True,
                    )
                    if ok:
                        return True, cleaned, []

        if allow_deterministic_fallback:
            from src.ai_generator import build_voice_safe_linkedin_post

            fallback = build_voice_safe_linkedin_post(
                topic_title,
                summary=topic_summary,
                concept_a=concept_a,
                concept_b=concept_b,
            )
            fb_ok, fb_cleaned, fb_issues = evidence_gate(
                fallback,
                topic_title=topic_title,
                source_context="",
                require_question=True,
                require_voice=True,
            )
            if fb_ok:
                console.print("[cyan]Using voice-safe deterministic LinkedIn post fallback after gate rejection.[/cyan]")
                return True, fb_cleaned, []
            return False, fb_cleaned, fb_issues

        return False, cleaned, issues

    def _record_x_outcome(self, *, posted_at: str, title: str, text: str) -> None:
        if self.safety.dry_run:
            return
        path = Path("data/x_outcomes.json")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"version": 1, "posts": []}
            if path.exists():
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and isinstance(loaded.get("posts"), list):
                    payload = loaded
            payload["posts"].append({
                "posted_at": posted_at,
                "title": str(title)[:200],
                "text": str(text)[:280],
                "impressions": None,
                "likes": None,
                "replies": None,
                "reposts": None,
                "profile_visits": None,
            })
            payload["posts"] = payload["posts"][-500:]
            path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:
            console.print(f"[dim]X outcome log note: {exc}[/dim]")

    def _record_bluesky_outcome(self, *, posted_at: str, title: str, ref: str) -> None:
        if self.safety.dry_run:
            return
        path = Path("data/bluesky_outcomes.json")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"version": 1, "posts": []}
            if path.exists():
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and isinstance(loaded.get("posts"), list):
                    payload = loaded
            payload["posts"].append({
                "posted_at": posted_at,
                "title": str(title)[:200],
                "post_ref": str(ref)[:300],
                "likes": None,
                "replies": None,
                "reposts": None,
                "quotes": None,
            })
            payload["posts"] = payload["posts"][-500:]
            path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:
            console.print(f"[dim]Bluesky outcome log note: {exc}[/dim]")

    def _record_linkedin_outcome(
        self,
        *,
        posted_at: str,
        title: str,
        post_urn: str,
        visual_format: str,
        category: str = "",
        hook_style: str = "",
    ) -> None:
        """Create a real per-post outcome record (no invented metrics).

        Tracks 24h/72h/7d/14d checkpoints plus category, format, and hook_style.
        Values stay null until real metrics are fetched or imported.
        """
        if self.safety.dry_run:
            return
        path = Path("data/linkedin_outcomes.json")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"version": 1, "posts": []}
            if path.exists():
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and isinstance(loaded.get("posts"), list):
                    payload = loaded
            try:
                base_dt = datetime.fromisoformat(posted_at.replace("Z", "+00:00"))
                due = (base_dt + timedelta(hours=24)).isoformat()
            except Exception:
                due = ""
            payload["posts"].append({
                "posted_at": posted_at,
                "title": str(title)[:160],
                "post_urn": post_urn,
                "visual_format": visual_format,
                "category": str(category or ""),
                "hook_style": str(hook_style or ""),
                "measure_due_at": due,
                "impressions": None,
                "reactions": None,
                "comments": None,
                "reposts": None,
                "saves": None,
                "profile_views": None,
                "follower_delta": None,
                "snapshots": {
                    "24h": None,
                    "72h": None,
                    "7d": None,
                    "14d": None,
                },
            })
            payload["posts"] = payload["posts"][-500:]
            path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:
            console.print(f"[dim]Outcome log note: {exc}[/dim]")

    def _execute_linkedin_post(
        self,
        start_time: float,
        custom_text: Optional[str] = None,
        custom_topic: Optional[str] = None,
        force: bool = False
    ) -> bool:
        """Publish one current AI/tech topic with cadence and durable dedupe guards."""

        console.print("[bold blue]💼 Mode: Dedicated LinkedIn Post (Standalone)[/bold blue]")

        if not config.LINKEDIN_ENABLED:
            console.print("[yellow]LinkedIn automation is disabled via LINKEDIN_ENABLED. Skipping.[/yellow]")
            return False

        from src.linkedin_automater import LinkedInAutomater

        automater = LinkedInAutomater(headless=True, dry_run=self.safety.dry_run)
        with linkedin_state_lock():
            post_state = load_post_history(POST_HISTORY_FILE)
            today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            max_li = config.CAPS_PER_PLATFORM.get("linkedin_posts", 4)
            event_count = sum(
                1
                for event in self.tracker.metrics.get("recent_events", [])
                if event.get("timestamp", "").startswith(today_str)
                and event.get("status") == "success"
                and not event.get("is_dry_run", False)
                and event.get("action_type") == "linkedin_post"
            )
            today_li = max(count_posts_on_date(post_state, today_str), event_count)

            # Enforce the daily LinkedIn post cap across every workflow/runner.
            if not self.safety.dry_run and not force and today_li >= max_li:
                reason = f"LinkedIn daily cap reached ({today_li}/{max_li})"
                console.print(f"[yellow][skip] {reason}. Skipping.[/yellow]")
                self.tracker.record_event(
                    action_type="linkedin_post",
                    status="skipped",
                    target_identifier="LinkedIn daily cap",
                    skip_or_error_reason=reason,
                    duration_seconds=time.time() - start_time,
                    is_dry_run=False,
                )
                return False

            # Enforce LinkedIn cadence and cooldown (~6-hour slots; 5h floor absorbs cron jitter unless forced or dry run)
            if not self.safety.dry_run and not force:
                last_time = last_post_at(post_state)
                min_interval_mins = int(os.getenv("LINKEDIN_MIN_INTERVAL_MINUTES", str(config.LINKEDIN_MIN_INTERVAL_MINUTES)))
                if last_time and min_interval_mins > 0:
                    elapsed_mins = (datetime.now(timezone.utc) - last_time).total_seconds() / 60.0
                    if elapsed_mins < min_interval_mins:
                        reason = f"LinkedIn cooldown active: last posted {elapsed_mins:.1f}m ago (minimum interval: {min_interval_mins}m)"
                        console.print(f"[yellow]⏳ {reason}. Skipping.[/yellow]")
                        self.tracker.record_event(
                            action_type="linkedin_post",
                            status="skipped",
                            target_identifier="LinkedIn cadence",
                            skip_or_error_reason=reason,
                            duration_seconds=time.time() - start_time,
                            is_dry_run=False,
                        )
                        return False

            has_linkedin_api = bool(
                os.getenv("LINKEDIN_ACCESS_TOKEN")
                and os.getenv("LINKEDIN_PERSON_URN")
            )
            if not self.safety.dry_run and not has_linkedin_api and not automater.is_session_available():
                reason = "LinkedIn session/API credentials are not authenticated"
                console.print(f"[yellow]⚠️ {reason}. Skipping.[/yellow]")
                self.tracker.record_event(
                    action_type="linkedin_post",
                    status="skipped",
                    target_identifier="LinkedIn session",
                    skip_or_error_reason=reason,
                    duration_seconds=time.time() - start_time,
                    is_dry_run=False,
                )
                return False

            selected_trend: Dict[str, Any]
            li_text = ""
            carousel_plan: Optional[Dict[str, Any]] = None
            target_demographic = "working_pro"
            chosen_format = "career_and_learning"
            if custom_text and custom_text.strip():
                li_text = custom_text.strip()
                first_line = li_text.splitlines()[0].strip() if li_text else ""
                clean_title = re.sub(r'^[#*\-•\s]+', '', first_line)[:60].strip()
                selected_trend = {
                    "title": clean_title if len(clean_title) >= 10 else f"Custom LinkedIn post {content_hash(li_text)[:16]}",
                    "summary": li_text[:300],
                    "company": "",
                    "url": "",
                }
                if post_is_duplicate(post_state, title=selected_trend["title"], content=li_text):
                    reason = "This LinkedIn post body was already published recently"
                    console.print(f"[yellow]♻️ {reason}. Skipping.[/yellow]")
                    self.tracker.record_event(
                        action_type="linkedin_post",
                        status="skipped",
                        target_identifier="LinkedIn dedupe",
                        skip_or_error_reason=reason,
                        duration_seconds=time.time() - start_time,
                        is_dry_run=self.safety.dry_run,
                    )
                    return False
            elif custom_text is not None:
                reason = "Custom LinkedIn text is empty"
                self.tracker.record_event(
                    action_type="linkedin_post",
                    status="skipped",
                    target_identifier="LinkedIn input",
                    skip_or_error_reason=reason,
                    duration_seconds=time.time() - start_time,
                    is_dry_run=self.safety.dry_run,
                )
                return False
            else:
                # Keep EVERY recent LinkedIn post intact (do NOT slice [-60:] after appending
                # Bluesky/X posts, which previously evicted all LinkedIn titles from memory!).
                recent_posts_li = [str(entry.get("title", "")).strip().lower() for entry in post_state.get("posts", [])[-120:] if entry.get("title")]
                recent_tweets = [re.sub(r"^(bsky|th|li|rd):\s*", "", str(t)).strip().lower() for t in self.tracker.history.get("posted_tweets", [])[-60:] if t]
                recent_ai = [str(t).strip().lower() for t in self.tracker.history.get("posted_ai_topics", [])[-60:] if t]
                recent_posted_topics = list(dict.fromkeys(recent_posts_li + recent_tweets + recent_ai))
                used_li = set(recent_posts_li) | set(recent_posted_topics)

                total_li = len(post_state.get("posts", [])) + len([e for e in self.tracker.metrics.get("recent_events", []) if "linkedin" in e.get("action_type", "")])

                # 7-day Easy-Medium, Practical & Interactive LinkedIn Rotation
                # Built for final-year college students, freshers, and 0-9 yr working pros.
                # Complicated staff-level / research-heavy posts are removed completely.
                DEMOGRAPHIC_SPECTRUM = [
                    "college_student",  # Final-year students & freshers (0-2 yrs)
                    "early_career",     # Developers & engineers (2-5 yrs)
                    "mid_career",       # Working professionals (5-9 yrs max)
                ]
                CONTENT_FORMATS = [
                    "trending_role",       # Day 1: Trending role explained (FDE, Applied AI, Platform Eng, etc.)
                    "interview_prep",      # Day 2: Interview prep + verified free resources
                    "versus_comparison",   # Day 3: Interactive A vs B career/dev dilemma
                    "career_mistake",      # Day 4: Relatable mistake + 1-line fix
                    "simple_tech_tip",     # Day 5: Easy plain-English tech/AI tip
                    "role_roadmap",        # Day 6: How to break into a trending role (30-day roadmap)
                    "community_question",  # Day 7: Relatable interactive poll/question
                ]

                target_demographic = DEMOGRAPHIC_SPECTRUM[total_li % len(DEMOGRAPHIC_SPECTRUM)]
                chosen_format = CONTENT_FORMATS[total_li % len(CONTENT_FORMATS)]
                console.print(f"[bold]🎯 Target Demographic:[/bold] {target_demographic.upper()} | [bold]Format:[/bold] {chosen_format.upper()}")

                # 1. Ingest live signals (HackerNews, arXiv, TechCrunch, engineering briefs)
                live_signals = []
                try:
                    live_signals = self.hunter.get_candidate_trends(platform="linkedin", limit=10)
                except Exception:
                    pass
                if not live_signals:
                    try:
                        live_signals = self.hunter.get_tech_news() + self.hunter.get_huggingface_daily_papers()
                    except Exception:
                        pass

                live_signals = [
                    signal for signal in live_signals
                    if is_linkedin_relevant_trend(
                        title=str(signal.get("title", "")),
                        summary=str(signal.get("summary", "")),
                        category=str(signal.get("category", "")),
                        source=str(signal.get("source", "")),
                    )
                ]

                # Filter live signals by recent deduplication
                available_live_trends = [
                    trend for trend in live_signals
                    if str(trend.get("title", "")).strip().lower() not in used_li
                    and not post_is_duplicate(post_state, title=str(trend.get("title", "")), url=str(trend.get("url", "")))
                ]
                available_live_trends = filter_fresh_topics(
                    available_live_trends,
                    recent_posted_topics,
                    limit=6,
                )

                # 2. Build candidate attempts dynamically (or from user-specified custom_topic)
                candidate_attempts = []
                if custom_topic and custom_topic.strip():
                    clean_topic = custom_topic.strip()
                    target_demographic = "working_pro"
                    chosen_format = "versus_comparison" if (" vs " in clean_topic.lower() or " versus " in clean_topic.lower()) else "systems_breakdown"
                    console.print(f"[bold magenta]🎯 Portfolio Manager Custom Topic:[/bold magenta] {clean_topic}")
                    mode_tag = "comparison" if chosen_format == "versus_comparison" else "concept"
                    candidate_attempts.append((mode_tag, {
                        "title": clean_topic,
                        "summary": f"In-depth architectural analysis and engineering breakdown of {clean_topic}.",
                        "company": "",
                        "url": ""
                    }))

                # If format is trend_news and live signals are available, try live trend first
                if chosen_format == "trend_news" and available_live_trends:
                    candidate_attempts.append(("trend", available_live_trends[0]))

                if not (custom_topic and custom_topic.strip()):
                    # First pull from our curated 36-topic 30/30/25/15 queue
                    # (with adaptive category weights once real metrics exist).
                    try:
                        from src.linkedin_topic_bank import pick_next_curated_topic
                        from src.linkedin_analytics import compute_category_weights, load_recent_categories
                        recent_cats = load_recent_categories()
                        cat_weights = compute_category_weights()
                        curated = pick_next_curated_topic(
                            recent_titles=list(used_li) + list(recent_posted_topics),
                            preferred_format=chosen_format,
                            recent_categories=recent_cats,
                            category_weights=cat_weights,
                        )
                    except Exception:
                        curated = None

                    if curated:
                        console.print(f"[bold cyan]📚 Curated LinkedIn Queue [{curated['format'].upper()}]:[/bold cyan] {curated['title']}")
                        cur_mode = (
                            "comparison"
                            if (curated.get("format") == "versus_comparison" or " vs " in curated["title"].lower())
                            else "career_and_learning"
                        )
                        candidate_attempts.append((cur_mode, curated))
                    else:
                        # Once all 32 curated topics are posted, fall back to Gemini Easy-Medium ideation
                        try:
                            console.print(f"[bold cyan]🧠 AI Content Creator ideating topic for [{target_demographic.upper()}] ({chosen_format.upper()})...[/bold cyan]")
                            dynamic_topic = self.ai.ideate_autonomous_tech_topic(
                                target_audience=target_demographic,
                                content_format=chosen_format,
                                recent_topics=recent_posted_topics,
                                live_news_signals=available_live_trends
                            )
                            mode_tag = (
                                "comparison"
                                if (chosen_format == "versus_comparison" or " vs " in dynamic_topic.get("title", "").lower())
                                else "career_and_learning"
                            )
                            if is_near_duplicate_topic(str(dynamic_topic.get("title", "")), recent_posted_topics):
                                console.print("[yellow]↩️ AI ideated a topic too close to a recent post. Skipping it.[/yellow]")
                            else:
                                candidate_attempts.append((mode_tag, dynamic_topic))
                        except Exception as ideate_err:
                            console.print(f"[yellow]Dynamic ideation notice: {ideate_err}[/yellow]")

                        # If needed, add remaining live trends as fallback
                        for trend in available_live_trends[:2]:
                            if ("trend", trend) not in candidate_attempts:
                                candidate_attempts.append(("trend", trend))

                media_path = None
                media_title = ""
                first_comm = None
                selected_trend = {}
                carousel_plan = None
                li_text = ""

                from src.ai_generator import select_linkedin_content_format, validate_educational_plan

                for mode, item in candidate_attempts:
                    title = str(item.get("title", "")).strip()
                    summary = str(item.get("summary") or item.get("golden_rule") or "").strip()
                    if is_near_duplicate_topic(title, recent_posted_topics):
                        console.print(f"[yellow]↩️ Skipping near-duplicate LinkedIn topic: {title}[/yellow]")
                        continue
                    self.tracker.metrics["lifetime_summary"]["ai_generation_requests"] += 1

                    try:
                        if mode == "comparison":
                            console.print(f"[bold]⚖️ LinkedIn Comparison Carousel (A vs B):[/bold] {title}")
                            plan = self.ai.generate_comparison_plan(
                                title,
                                summary,
                                concept_a=item.get("concept_a", ""),
                                concept_b=item.get("concept_b", "")
                            )
                        elif mode == "career_and_learning":
                            console.print(f"[bold]🧭 LinkedIn Career & Learning Guide:[/bold] {title}")
                            recent_hooks = [
                                (
                                    str(entry.get("opener") or "").strip()[:80]
                                    or (str(entry.get("content") or "").splitlines()[0][:80] if entry.get("content") else str(entry.get("title", ""))[:80])
                                )
                                for entry in post_state.get("posts", [])[-6:]
                            ]
                            plan = self.ai.generate_linkedin_carousel_plan(
                                title,
                                summary,
                                pillar="SURVIVAL",
                                recent_hooks=[h for h in recent_hooks if h],
                            )
                        elif mode == "concept":
                            console.print(f"[bold]🎓 LinkedIn Educational Notes (Deep Dive):[/bold] {title}")
                            plan = self.ai.generate_educational_notes_plan(item)
                        else:
                            # Trend format classification
                            fmt = select_linkedin_content_format(title, summary)
                            if fmt == "comparison_carousel":
                                console.print(f"[bold]⚖️ LinkedIn Trend (Versus Format):[/bold] {title}")
                                plan = self.ai.generate_comparison_plan(title, summary)
                            elif fmt == "handwritten_notes":
                                console.print(f"[bold]🎓 LinkedIn Trend (Study Notes Format):[/bold] {title}")
                                plan = self.ai.generate_educational_notes_plan({"title": title, "summary": summary, "pillar": "NEWS"})
                            else:
                                console.print(f"[bold]LinkedIn Topic (Professional Carousel):[/bold] {title}")
                                recent_hooks = [
                                    (
                                        str(entry.get("opener") or "").strip()[:80]
                                        or (str(entry.get("content") or "").splitlines()[0][:80] if entry.get("content") else str(entry.get("title", ""))[:80])
                                    )
                                    for entry in post_state.get("posts", [])[-6:]
                                ]
                                plan = self.ai.generate_linkedin_carousel_plan(
                                    title,
                                    summary,
                                    pillar="NEWS",
                                    recent_hooks=[h for h in recent_hooks if h],
                                )

                        candidate_text = str(plan.get("post_text") or "").strip()
                        if candidate_text:
                            # Gate #1: reject invented numbers and template
                            # openers before they reach the expensive review;
                            # rewrite or fall back cleanly instead of failing the run.
                            draft_ok, draft_text, draft_issues = self._ensure_linkedin_evidence_gate(
                                candidate_text,
                                topic_title=title,
                                topic_summary=summary,
                                concept_a=item.get("concept_a", ""),
                                concept_b=item.get("concept_b", ""),
                                allow_deterministic_fallback=True,
                            )
                            if not draft_ok:
                                console.print(
                                    f"[yellow]↩️ Draft rejected by evidence gate: {'; '.join(draft_issues[:3])}[/yellow]"
                                )
                                continue
                            candidate_text = draft_text
                        if candidate_text:
                            # Ensure full-length, highly descriptive technical article (never a 1-to-2 liner)
                            if len(candidate_text) < 600:
                                console.print(f"[cyan]Expanding LinkedIn draft into full descriptive technical article...[/cyan]")
                                candidate_text = self.ai.generate_full_linkedin_article(
                                    topic=title,
                                    summary=summary,
                                    concept_a=item.get("concept_a", ""),
                                    concept_b=item.get("concept_b", ""),
                                    format_type=mode,
                                    target_audience=target_demographic
                                )
                            # Validate plan density
                            is_valid, validation_msg = validate_educational_plan(plan)
                            if not is_valid:
                                console.print(f"[yellow]Plan validation warning: {validation_msg} (using with fallback normalization)[/yellow]")
                            selected_trend = {"title": sanitize_publish_text(title), "summary": summary, "url": str(item.get("url") or "")}
                            carousel_plan = self._scrub_unsourced_numbers(sanitize_plan(plan), summary)
                            li_text = sanitize_publish_text(candidate_text)
                            media_path = None
                            first_comm = sanitize_publish_text(
                                plan.get("first_comment")
                                or "One detail the post skips: the failure mode shows up at the boundary, not in the happy path. Test the boundary first."
                            )
                            break
                    except Exception as gen_err:
                        console.print(f"[yellow]Failed generation for '{title}' ({mode}): {gen_err}[/yellow]")
                        continue

                if not selected_trend:
                    console.print("[yellow]All LinkedIn candidate topics and concepts posted recently or failed generation.[/yellow]")
                    return False

            if not selected_trend:
                console.print("[yellow]No valid LinkedIn candidate topic could be resolved.[/yellow]")
                return False

            from src.linkedin_portfolio_manager import LinkedInPortfolioManager
            portfolio = getattr(self, "portfolio", None) or LinkedInPortfolioManager(self.ai)

            topic_title = str(selected_trend.get("title", "")).strip()
            topic_summary = str(selected_trend.get("summary") or "").strip()

            # Autonomous Portfolio Manager: decides best visual format (or text-only)
            recent_formats = [
                str(entry.get("visual_format", "")).strip()
                for entry in post_state.get("posts", [])[-6:]
                if isinstance(entry, dict) and entry.get("visual_format")
            ][::-1]
            # Select format based on the topic (text_only vs notebook_carousel) instead
            # of forcing one format for every post; real outcomes will guide future weighting.
            rec_fmt = str(selected_trend.get("recommended_format") or "").strip()
            explicit_fmt = rec_fmt if rec_fmt in ("notebook_carousel", "text_only") else None
            visual_fmt, format_reason = portfolio.decide_portfolio_format(
                topic_title,
                summary=topic_summary,
                audience=target_demographic,
                explicit_format=explicit_fmt,
                recent_formats=recent_formats
            )
            if visual_fmt == "animated_flow_gif":
                visual_fmt = "notebook_carousel"
                format_reason = "Converted animated flow diagram to swipeable PDF carousel for better LinkedIn mobile readability."
            console.print(f"[bold magenta]🎨 Portfolio Manager Format Decision:[/bold magenta] [cyan]{visual_fmt}[/cyan] ({format_reason})")

            media_path = None
            media_title = None
            arch_spec = None

            # Generate visual ONLY if format demands it
            if visual_fmt == "notebook_carousel":
                try:
                    from src.linkedin_pro_visuals import render_pro_carousel_pdf
                    assets = render_pro_carousel_pdf(
                        topic_title,
                        summary=topic_summary,
                        article_text=li_text,
                        carousel_plan=carousel_plan,
                    )
                    if assets.get("pdf_path") and Path(assets["pdf_path"]).exists():
                        media_path = assets["pdf_path"]
                        media_title = str((carousel_plan or {}).get("cover", {}).get("headline") or topic_title)[:100]
                        console.print(
                            f"[bold magenta]📚 LinkedIn Pro PDF Carousel ready: {media_path} "
                            f"({assets.get('slide_count', 0)} slides)[/bold magenta]"
                        )
                except Exception as car_err:
                    console.print(f"[yellow]Pro carousel render failed: {car_err}. Suppressing to text-only.[/yellow]")
                    media_path = None
                    visual_fmt = "text_only"

            elif visual_fmt == "animated_flow_gif":
                try:
                    from src.linkedin_pro_visuals import render_pro_architecture_png
                    pro_res = render_pro_architecture_png(
                        topic_title,
                        summary=topic_summary,
                        article_text=li_text,
                    )
                    if pro_res.get("png_path") and Path(pro_res["png_path"]).exists():
                        media_path = pro_res["png_path"]
                        media_title = str(topic_title)[:100]
                        console.print(
                            f"[bold magenta]🎨 Topic-Specific Pro Architecture Visual ready: {media_path}[/bold magenta]"
                        )
                except Exception as gif_err:
                    console.print(f"[yellow]Pro architecture visual skipped: {gif_err}. Suppressing to text-only.[/yellow]")
                    media_path = None
                    visual_fmt = "text_only"

            elif visual_fmt == "text_only":
                media_path = None
                media_title = None
                console.print(f"[bold cyan]✍️ Publishing as high-signal Text-Only article (no forced visual).[/bold cyan]")

            # Executive Pre-Publish Gate Audit
            console.print("[bold cyan]🛡️ Running Pre-Publish Executive Quality Gate...[/bold cyan]")
            approved, final_text, final_media, audit_notes = portfolio.pre_publish_review_and_gate(
                topic=topic_title,
                summary=topic_summary,
                candidate_text=li_text,
                media_path=media_path,
                visual_format=visual_fmt,
                spec=arch_spec,
                target_audience=target_demographic
            )

            for note in audit_notes:
                console.print(f"[dim]  • {note}[/dim]")

            if not approved:
                console.print(f"[bold red]❌ Quality Gate Rejected Post for '{topic_title}': Failed executive standards. Aborting to protect portfolio integrity.[/bold red]")
                return False

            gate_ok, gate_text, gate_issues = self._ensure_linkedin_evidence_gate(
                final_text,
                topic_title=topic_title,
                topic_summary=topic_summary,
                concept_a=str(selected_trend.get("concept_a") or ""),
                concept_b=str(selected_trend.get("concept_b") or ""),
                allow_deterministic_fallback=True,
            )
            if not gate_ok:
                reason = "; ".join(gate_issues[:4])
                console.print(f"[bold red]❌ Evidence gate rejected post: {reason}[/bold red]")
                self.tracker.record_event(
                    action_type="linkedin_post",
                    status="skipped",
                    target_identifier="Evidence gate",
                    skip_or_error_reason=reason,
                    duration_seconds=time.time() - start_time,
                    is_dry_run=self.safety.dry_run,
                )
                return False
            li_text = gate_text
            media_path = final_media

            # Ensure hashtags are included cleanly if present in plan (max 3).
            if carousel_plan:
                tags = [
                    str(tag).strip()
                    for tag in carousel_plan.get("hashtags", [])
                    if str(tag).strip()
                ]
                if tags and "#" not in li_text[-200:]:
                    tag_line = " ".join(tags[:3])
                    li_text = f"{li_text.rstrip()}\n\n{tag_line}"

            console.print(f"[green]✅ Approved LinkedIn Post ({len(li_text)} chars):[/green] {li_text[:180]}...")

            first_comm = None
            if carousel_plan:
                cand_comment = str(carousel_plan.get("first_comment") or "").strip()
                comment_ok, comment_text, comment_issues = first_comment_gate(cand_comment)
                if comment_ok:
                    first_comm = comment_text
                    console.print(
                        f"[dim]💬 First comment ready (value only, no link/question):[/dim] "
                        f"{first_comm[:100]}..."
                    )
                elif comment_issues:
                    console.print(
                        f"[dim]First comment skipped: {'; '.join(comment_issues[:2])}[/dim]"
                    )

            if media_path:
                if not validate_topic_attachment(media_path, selected_trend.get("title", "")):
                    console.print(
                        f"[bold red]🚫 Suppressing media attachment '{media_path}': off-topic or generic. "
                        f"Posting text-only to prevent repeating off-topic visuals.[/bold red]"
                    )
                    media_path = None
                else:
                    console.print(f"[bold green]🎯 Verified topic-specific LinkedIn attachment:[/bold green] {media_path}")

            recorded_visual_format = visual_fmt if media_path else "text_only"

            ok, msg = automater.post(
                li_text,
                image_path=media_path,
                first_comment=first_comm,
                media_title=media_title or None,
            )
            now_iso = utc_now_iso()
            post_urn_match = re.search(r"urn:li:[^\s,)]+", msg or "")
            post_urn = post_urn_match.group(0) if post_urn_match else ""

            if ok and not self.safety.dry_run:
                self._record_linkedin_outcome(
                    posted_at=now_iso,
                    title=selected_trend.get("title", ""),
                    post_urn=post_urn,
                    visual_format=recorded_visual_format,
                    category=str(selected_trend.get("category") or ""),
                    hook_style=str(selected_trend.get("hook_style") or ""),
                )
                try:
                    append_post_entry(
                        post_state,
                        title=selected_trend["title"],
                        url=selected_trend.get("url", ""),
                        content=li_text,
                        status="success",
                        posted_at=now_iso,
                        post_urn=post_urn,
                        visual_format=recorded_visual_format,
                    )
                    save_post_history(post_state, POST_HISTORY_FILE)
                    self.tracker.history.setdefault("posted_tweets", []).append(f"li:{selected_trend['title']}")
                    self.tracker.save_history()
                except Exception as error:
                    console.print(f"[red]LinkedIn history persistence error after successful post: {error}[/red]")
            elif not ok and not self.safety.dry_run and getattr(automater, "last_post_outcome_unknown", False):
                # A timeout after submission may mean LinkedIn accepted the post. Reserve
                # the topic/body so the next CI runner cannot publish a duplicate.
                try:
                    append_post_entry(
                        post_state,
                        title=selected_trend["title"],
                        url=selected_trend.get("url", ""),
                        content=li_text,
                        status="unknown",
                        posted_at=now_iso,
                        visual_format=recorded_visual_format,
                    )
                    save_post_history(post_state, POST_HISTORY_FILE)
                except Exception as error:
                    console.print(f"[red]Unknown-outcome history persistence error: {error}[/red]")

            status = "success" if ok else "failed"
            self.tracker.record_event(
                action_type="linkedin_post",
                status=status,
                target_identifier="LinkedIn B2B",
                content_preview=li_text,
                skip_or_error_reason="" if ok else msg,
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run,
            )

            if ok:
                console.print(f"[bold blue]✅ {msg}[/bold blue]")
            else:
                console.print(f"[red]LinkedIn publish failed: {msg}[/red]")
            return ok




    def _omnichannel_budget_ok(self, action_type: str) -> bool:
        """Stop dispatching once the shared daily action budget is consumed."""
        counts = self.tracker.get_today_counts()
        if self.safety.max_daily_total > 0 and counts.get("total_actions", 0) >= self.safety.max_daily_total:
            reason = f"Total daily limit reached ({counts.get('total_actions')}/{self.safety.max_daily_total})."
            console.print(f"[yellow][skip] {reason}[/yellow]")
            self.tracker.record_event(
                action_type=action_type,
                status="skipped",
                target_identifier="Total daily cap",
                skip_or_error_reason=reason,
                duration_seconds=0.0,
                is_dry_run=self.safety.dry_run,
            )
            return False
        return True

    def run_six_hour_omnichannel_cycle(self) -> Dict[str, bool]:
        """
        Executes unified 6-hour broadcast cycle across all 3 active platforms:
        1. 𝕏 (Twitter): AI/engineering take or reply under a growth account.
        2. LinkedIn: long-form engineering post (capped at 1/day).
        3. Bluesky: high-signal technical insight (no links, no brand).
        """
        start_time = time.time()
        start_iso = datetime.now(timezone.utc).isoformat()
        console.print(f"\n[bold cyan]🚀 Starting 6-Hour Broadcast Cycle at {start_iso} (Dry Run: {self.safety.dry_run})...[/bold cyan]")
        
        results = {"x": False, "linkedin": False, "bluesky": False}
        had_exception = False

        # 1. 𝕏 (Twitter) - Unfiltered, Sarcastic, Roasting Hot Debate Take
        try:
            console.print("[bold magenta]🐦 1. Dispatching to 𝕏 (Unfiltered Sarcastic / Hot Debate Take)...[/bold magenta]")
            if self._omnichannel_budget_ok("original_post"):
                results["x"] = self._execute_original_post(time.time())
        except Exception as e:
            had_exception = True
            console.print(f"[red]𝕏 Error: {e}[/red]")

        # 2. LinkedIn - Professional Educational Article with Looping GIF
        try:
            console.print("[bold blue]💼 2. Dispatching to LinkedIn (Professional Educational Article + Looping GIF)...[/bold blue]")
            if self._omnichannel_budget_ok("linkedin_post"):
                results["linkedin"] = self._execute_linkedin_post(time.time())
        except Exception as e:
            had_exception = True
            console.print(f"[red]LinkedIn Error: {e}[/red]")

        # 3. Bluesky - Professional Technical Summary with Matching Looping GIF
        try:
            console.print("[bold cyan]🦋 3. Dispatching to Bluesky (Professional Summary + Looping GIF)...[/bold cyan]")
            if self._omnichannel_budget_ok("bluesky_post"):
                results["bluesky"] = self._execute_bluesky_post(time.time())
        except Exception as e:
            had_exception = True
            console.print(f"[red]Bluesky Error: {e}[/red]")

        self.last_cycle_all_skipped = (not any(results.values())) and (not had_exception)
        duration = round(time.time() - start_time, 1)
        console.print(f"\n[bold green]🏁 6-Hour Broadcast Cycle Complete in {duration}s! Results: {results}[/bold green]\n")
        return results

    # Backwards-compatible alias for older callers/scripts.
    run_three_hour_omnichannel_cycle = run_six_hour_omnichannel_cycle

    def start_scheduler(self) -> None:
        """Run the omnichannel broadcast cycle forever on a ~6-hour cadence."""
        min_interval = max(1, config.POST_INTERVAL_MIN_MINUTES) * 60
        max_interval = max(min_interval, config.POST_INTERVAL_MAX_MINUTES * 60)
        while True:
            try:
                self.run_six_hour_omnichannel_cycle()
            except KeyboardInterrupt:
                console.print("[yellow]Scheduler stopped.[/yellow]")
                return
            except Exception as exc:
                console.print(f"[red]Cycle error: {exc}[/red]")

            wait_seconds = random.randint(min_interval, max_interval)
            next_run = datetime.now(timezone.utc) + timedelta(seconds=wait_seconds)
            console.print(
                f"[dim]Next cycle at {next_run.isoformat()} "
                f"(sleeping {wait_seconds / 3600:.1f}h)...[/dim]"
            )
            try:
                time.sleep(wait_seconds)
            except KeyboardInterrupt:
                console.print("[yellow]Scheduler stopped.[/yellow]")
                return

    def _execute_linkedin_comment_replies(self, start_time: float) -> bool:
        """Scans recent LinkedIn posts and replies professionally to incoming comments."""
        console.print("[bold blue]💬 Mode: LinkedIn Comment Replies (Professional B2B)[/bold blue]")
        from src.linkedin_automater import LinkedInAutomater
        automater = LinkedInAutomater(headless=True, dry_run=self.safety.dry_run)
        with linkedin_state_lock():
            engagements = load_engagement_history(ENGAGEMENT_HISTORY_FILE)
            today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            max_daily = config.CAPS_PER_PLATFORM.get("linkedin_peer_comments", 6)
            remaining = max_daily - engagement_count_on_date(engagements, today_str)
            if remaining <= 0:
                msg = f"LinkedIn engagement daily cap reached ({max_daily}/{max_daily})."
                self.tracker.record_event(
                    action_type="linkedin_reply",
                    status="skipped",
                    target_identifier="LinkedIn Comments",
                    skip_or_error_reason=msg,
                    duration_seconds=time.time() - start_time,
                    is_dry_run=self.safety.dry_run,
                )
                return False

            if not self.safety.dry_run and not automater.is_browser_session_available():
                msg = "LinkedIn browser session not authenticated for comment replies."
                console.print(f"[yellow]{msg}[/yellow]")
                self.tracker.record_event(
                    action_type="linkedin_reply",
                    status="skipped",
                    target_identifier="LinkedIn session",
                    skip_or_error_reason=msg,
                    duration_seconds=time.time() - start_time,
                    is_dry_run=False,
                )
                return False

            already_replied = {
                entry.get("key")
                for entry in engagements
                if entry.get("type") in {"own_reply", "reply"} and entry.get("key")
            }
            replied_ids: List[str] = []
            count, msg = automater.reply_to_own_post_comments(
                max_replies=min(remaining, 5),
                already_replied=already_replied,
                replied_ids=replied_ids,
            )
            now_iso = utc_now_iso()
            new_entries = [
                {"key": key, "type": "own_reply", "ts": now_iso}
                for key in replied_ids
            ]
            if not self.safety.dry_run:
                # Always persist the state file, even on a zero-action run, so the
                # cloud workflow has observable evidence that engagement ran.
                engagements.extend(new_entries)
                save_engagement_history(engagements, ENGAGEMENT_HISTORY_FILE)

            actual = len(new_entries)
            console.print(f"[bold green]✅ {msg}[/bold green]")
            self.tracker.record_event(
                action_type="linkedin_reply",
                status="success" if actual > 0 else "skipped",
                target_identifier="LinkedIn Comments",
                content_preview=msg,
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run,
            )
            return actual > 0

    def _execute_linkedin_peer_engagement(self, start_time: float) -> bool:
        """Comments on viral LinkedIn posts and replies to suitable questions, within a daily cap."""
        console.print("[bold blue]🌐 Mode: LinkedIn Viral Engagement (Comments + Replies)[/bold blue]")
        if not config.LINKEDIN_ENABLED:
            console.print("[yellow]LinkedIn automation is disabled via LINKEDIN_ENABLED. Skipping.[/yellow]")
            return False

        from src.linkedin_automater import LinkedInAutomater
        automater = LinkedInAutomater(headless=True, dry_run=self.safety.dry_run)
        with linkedin_state_lock():
            engagements = load_engagement_history(ENGAGEMENT_HISTORY_FILE)
            today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            today_count = engagement_count_on_date(engagements, today_str)
            max_daily = config.CAPS_PER_PLATFORM.get("linkedin_peer_comments", 6)
            remaining = max_daily - today_count
            if remaining <= 0:
                msg = f"LinkedIn engagement daily cap reached ({today_count}/{max_daily})."
                console.print(f"[yellow]{msg} Skipping.[/yellow]")
                self.tracker.record_event(
                    action_type="linkedin_peer_comment",
                    status="skipped",
                    target_identifier="LinkedIn daily cap",
                    skip_or_error_reason=msg,
                    duration_seconds=time.time() - start_time,
                    is_dry_run=self.safety.dry_run,
                )
                return False

            if not self.safety.dry_run and not automater.is_browser_session_available():
                msg = "LinkedIn browser session not authenticated for engagement."
                console.print(f"[yellow]{msg} Skipping.[/yellow]")
                self.tracker.record_event(
                    action_type="linkedin_peer_comment",
                    status="skipped",
                    target_identifier="LinkedIn session",
                    skip_or_error_reason=msg,
                    duration_seconds=time.time() - start_time,
                    is_dry_run=False,
                )
                return False

            already_commented = {
                entry.get("key")
                for entry in engagements
                if entry.get("type") == "comment" and entry.get("key")
            }
            already_replied = {
                entry.get("key")
                for entry in engagements
                if entry.get("type") in {"own_reply", "reply"} and entry.get("key")
            }
            commented_ids: List[str] = []
            replied_ids: List[str] = []
            messages: List[str] = []

            # Answer comments on our own posts first, then spend any remaining
            # budget on high-signal peer comments/replies.
            own_count, own_msg = automater.reply_to_own_post_comments(
                max_replies=min(remaining, 4),
                already_replied=already_replied,
                replied_ids=replied_ids,
            )
            if own_msg:
                messages.append(own_msg)
            remaining -= len(replied_ids)

            if remaining > 0:
                _, peer_msg = automater.engage_with_peer_posts(
                    max_comments=min(remaining, 2),
                    max_replies=min(remaining, 1),
                    max_total=remaining,
                    already_commented=already_commented,
                    already_replied=already_replied,
                    commented_ids=commented_ids,
                    replied_ids=replied_ids,
                )
                if peer_msg:
                    messages.append(peer_msg)

            now_iso = utc_now_iso()
            # The first reply IDs are own-post replies; preserve their type.
            own_reply_count = min(own_count, len(replied_ids))
            new_entries = [
                {"key": key, "type": "own_reply", "ts": now_iso}
                for key in replied_ids[:own_reply_count]
            ] + [
                {"key": key, "type": "reply", "ts": now_iso}
                for key in replied_ids[own_reply_count:]
            ] + [
                {"key": key, "type": "comment", "ts": now_iso}
                for key in commented_ids
            ]

            if not self.safety.dry_run:
                # Always persist the state file, even on a zero-action run, so the
                # cloud workflow has observable evidence that engagement ran.
                engagements.extend(new_entries)
                save_engagement_history(engagements, ENGAGEMENT_HISTORY_FILE)

            actual = len(new_entries)
            msg = " ".join(messages) or "No suitable LinkedIn engagement targets found."
            console.print(f"[bold green]✅ {msg}[/bold green]")
            self.tracker.record_event(
                action_type="linkedin_peer_comment",
                status="success" if actual > 0 else "skipped",
                target_identifier="LinkedIn Viral Engagement",
                content_preview=msg,
                duration_seconds=time.time() - start_time,
                is_dry_run=self.safety.dry_run,
            )
            return actual > 0


    def _execute_bluesky_sniper_replies(self, start_time: float) -> bool:
        """Finds active Bluesky discussions & incoming replies, ranking candidates and posting up to 3 technical replies."""
        console.print("[bold cyan]🌌 Mode: Bluesky Professional Technical Replies[/bold cyan]")
        if not self.bluesky.is_configured():
            console.print("[yellow]Bluesky credentials not configured. Skipping.[/yellow]")
            return False

        own_handle = (config.BLUESKY_HANDLE or "").lower().lstrip("@")
        replied = set(self.tracker.history.get("bluesky_replied_uris", []))
        max_replies = 3
        replies_sent = 0
        candidates: List[Dict[str, Any]] = []

        # 1. Prioritize incoming replies/mentions so active conversations get fast follow-ups
        try:
            for notif in self.bluesky.list_notifications(limit=15):
                if notif.get("reason") not in {"reply", "mention"}:
                    continue
                uri = notif.get("uri") or ""
                cid = notif.get("cid") or ""
                author_handle = (notif.get("author", {}).get("handle") or "").lower()
                text = (notif.get("record", {}) or {}).get("text", "")
                if not uri or not cid or uri in replied or not text:
                    continue
                if own_handle and author_handle == own_handle:
                    continue
                candidates.append({
                    "uri": uri,
                    "cid": cid,
                    "author": notif.get("author", {}),
                    "record": notif.get("record", {}),
                    "_score": 10_000,
                })
        except Exception:
            pass

        # 2. Pull live Bluesky Trending Tab topics (entertainment + science-tech + general) and search active threads
        trending_queries: List[str] = []
        try:
            for tr in self.bluesky.get_trending_topics(limit=15, preferred_categories=("entertainment", "science-tech")):
                t_name = str(tr.get("title") or "").strip()
                if t_name:
                    trending_queries.append(t_name)
        except Exception:
            pass
        fallback_queries = ["AI benchmark OR LLM", "open source model", "inference latency"]
        search_queries = trending_queries[:4] + fallback_queries[:2]
        seen_uris = {c["uri"] for c in candidates}
        for q in search_queries[:5]:
            for post in self.bluesky.search_viral_posts(query=q, limit=8):
                uri = post.get("uri") or post.get("cid") or ""
                author_handle = (post.get("author", {}).get("handle") or "").lower()
                if not uri or uri in replied or uri in seen_uris:
                    continue
                if own_handle and author_handle == own_handle:
                    continue
                if not post.get("record", {}).get("text"):
                    continue
                seen_uris.add(uri)
                score = (
                    int(post.get("likeCount") or 0) * 2
                    + int(post.get("replyCount") or 0) * 3
                    + int(post.get("repostCount") or 0)
                )
                post["_score"] = score
                post["_trend_query"] = q
                candidates.append(post)

        if not candidates:
            console.print("[yellow]No fresh technical Bluesky discussions found. Skipping.[/yellow]")
            return False

        candidates.sort(key=lambda p: p.get("_score", 0), reverse=True)
        for target_p in candidates[: max_replies * 2]:
            if replies_sent >= max_replies:
                break
            target_uri = target_p.get("uri") or target_p.get("cid") or ""
            author = target_p.get("author", {}).get("handle", "user")
            text = target_p.get("record", {}).get("text", "")
            reply_take = self._publish_gate(
                self.ai.generate_bluesky_sniper_reply(
                    author,
                    text,
                    trending_topic=str(target_p.get("_trend_query") or ""),
                ),
                action_type="bluesky_reply", target=author, start_time=start_time,
                source_context=text or "",
                allow_question_hook=True,
            )
            if not reply_take:
                continue
            ok, msg = self.bluesky.reply(target_p, reply_take)
            if ok:
                replies_sent += 1
                console.print(f"[bold green]✅ Replied professionally on Bluesky to @{author}: {reply_take[:60]}...[/bold green]")
                uri_history = self.tracker.history.setdefault("bluesky_replied_uris", [])
                uri_history.append(target_uri)
                replied.add(target_uri)
                self.tracker.history["bluesky_replied_uris"] = uri_history[-200:]
                self.tracker.save_history()
                self.tracker.record_event(
                    action_type="bluesky_reply",
                    status="success",
                    target_identifier=f"@{author}",
                    content_preview=reply_take,
                    duration_seconds=time.time() - start_time,
                    is_dry_run=self.safety.dry_run
                )
        return replies_sent > 0

