"""
Bluesky Client for the Omnichannel Suite.
Uses official AT Protocol XRPC REST endpoints (100% free, no paid API keys, official protocol).
"""
import re
import time
import os
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict, Any, Optional, Tuple, List
import requests


def detect_facets(text: str) -> List[Dict[str, Any]]:
    """
    Parses URLs and #hashtags from text and creates AT Protocol facets
    (app.bsky.richtext.facet#link and #tag) using UTF-8 byte indices.
    """
    facets = []

    # URL pattern (http, https)
    url_regex = re.compile(r"(https?://[^\s()<>]+)")
    for match in url_regex.finditer(text):
        raw_url = match.group(0).rstrip(".,!?:;)'\"")
        full_url = raw_url if raw_url.startswith("http") else f"https://{raw_url}"

        start_char = match.start()
        end_char = start_char + len(raw_url)

        byte_start = len(text[:start_char].encode("utf-8"))
        byte_end = len(text[:end_char].encode("utf-8"))

        facets.append({
            "index": {
                "byteStart": byte_start,
                "byteEnd": byte_end
            },
            "features": [{
                "$type": "app.bsky.richtext.facet#link",
                "uri": full_url
            }]
        })

    # Hashtag pattern (#Tag -> app.bsky.richtext.facet#tag)
    tag_regex = re.compile(r"(?:^|(?<=\s))#([A-Za-z][A-Za-z0-9_]{1,63})\b")
    for match in tag_regex.finditer(text):
        tag_name = match.group(1)
        start_char = match.start()
        end_char = match.end()

        byte_start = len(text[:start_char].encode("utf-8"))
        byte_end = len(text[:end_char].encode("utf-8"))

        facets.append({
            "index": {
                "byteStart": byte_start,
                "byteEnd": byte_end
            },
            "features": [{
                "$type": "app.bsky.richtext.facet#tag",
                "tag": tag_name
            }]
        })

    return facets


class BlueskyClient:
    def __init__(self, handle: str = "", app_password: str = "", dry_run: bool = False):
        self.handle = handle.strip() if handle else ""
        self.app_password = app_password.strip() if app_password else ""
        self.dry_run = dry_run
        self.session: Optional[Dict[str, Any]] = None
        self.last_outcome_unknown = False
        self.last_message = ""

    def _reset_outcome(self):
        self.last_outcome_unknown = False
        self.last_message = ""

    def _finish(self, success: bool, message: str, unknown: bool = False) -> Tuple[bool, str]:
        self.last_outcome_unknown = unknown
        self.last_message = message
        return success, message

    def is_configured(self) -> bool:
        return bool(self.handle and self.app_password)

    def login(self) -> Tuple[bool, str]:
        if not self.is_configured():
            return False, "Bluesky handle and app password not configured in .env."

        url = "https://bsky.social/xrpc/com.atproto.server.createSession"
        try:
            res = requests.post(
                url,
                json={"identifier": self.handle, "password": self.app_password},
                headers={"Content-Type": "application/json"},
                timeout=10
            )
            if res.status_code == 200:
                self.session = res.json()
                return True, "Login successful"
            else:
                return False, f"Bluesky authentication failed: {res.text}"
        except Exception as e:
            return False, f"Bluesky network error: {e}"

    def upload_blob(self, file_path: str, mime_type: str = "image/png") -> Optional[Dict[str, Any]]:
        """Uploads a media blob (image/GIF/video) to Bluesky XRPC endpoint."""
        if not self.session:
            ok, _ = self.login()
            if not ok:
                return None
        url = "https://bsky.social/xrpc/com.atproto.repo.uploadBlob"
        headers = {
            "Authorization": f"Bearer {self.session['accessJwt']}",
            "Content-Type": mime_type
        }
        try:
            with open(file_path, "rb") as f:
                data = f.read()
            res = requests.post(url, data=data, headers=headers, timeout=25)
            if res.status_code == 200:
                return res.json().get("blob")
            else:
                print(f"[BlueskyClient] Blob upload failed ({res.status_code}): {res.text}")
                return None
        except Exception as e:
            print(f"[BlueskyClient] Blob upload error: {e}")
            return None

    def post(self, text: str, media_path: Optional[str] = None) -> Tuple[bool, str]:
        """Publishes a post to Bluesky AT Protocol with optional media embed and automatic URL facets."""
        self._reset_outcome()
        if self.dry_run:
            return self._finish(True, f"[DRY RUN] Bluesky post simulated: {text[:60]}...")

        text = str(text or "").strip()
        if not text:
            return self._finish(False, "Bluesky post text is empty.")
        if len(text) > 295:
            text = text[:292].rsplit(" ", 1)[0].rstrip(".,:;") + "..."

        if not self.is_configured():
            return self._finish(False, "Bluesky credentials not configured. Set BLUESKY_HANDLE and BLUESKY_APP_PASSWORD in .env.")

        if not self.session:
            ok, msg = self.login()
            if not ok:
                return self._finish(False, msg)

        # Live profile duplicate guard: never double-post identical text even if CI state push raced.
        if self.handle:
            try:
                norm_new = " ".join(text.lower().split())[:90]
                feed_res = requests.get(
                    "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed",
                    params={"actor": self.handle, "limit": 10, "filter": "posts_no_replies"},
                    timeout=8,
                )
                if feed_res.status_code == 200:
                    for item in (feed_res.json() or {}).get("feed", []):
                        existing = ((item.get("post") or {}).get("record") or {}).get("text") or ""
                        if " ".join(existing.lower().split())[:90] == norm_new:
                            return self._finish(False, "Duplicate Bluesky post blocked (already live on profile).")
            except Exception:
                pass

        url = "https://bsky.social/xrpc/com.atproto.repo.createRecord"
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

        record: Dict[str, Any] = {
            "$type": "app.bsky.feed.post",
            "text": text,
            "langs": ["en"],
            "createdAt": now_iso
        }

        # Add clickable facets for any URLs
        facets = detect_facets(text)
        if facets:
            record["facets"] = facets

        # Attach image/GIF if provided (Bluesky app.bsky.embed.images strictly requires image/*)
        if media_path and os.path.exists(media_path):
            target_media = media_path
            # If an MP4 video was passed, resolve to the companion .gif or convert it
            if target_media.lower().endswith(".mp4"):
                gif_candidate = Path(target_media).with_suffix(".gif")
                if gif_candidate.exists() and gif_candidate.stat().st_size > 0:
                    target_media = str(gif_candidate)
                else:
                    try:
                        from src.ffmpeg_utils import convert_mp4_to_gif
                        if convert_mp4_to_gif(target_media, str(gif_candidate)):
                            target_media = str(gif_candidate)
                    except Exception as ex:
                        print(f"[BlueskyClient] Conversion from MP4 to GIF note: {ex}")

            if target_media.lower().endswith((".mp4", ".mov", ".avi", ".mkv", ".webm")):
                print(f"[BlueskyClient] Warning: '{target_media}' is a video. Bluesky image embed requires image/*; skipping video blob to prevent API error.")
            else:
                mime = "image/gif" if target_media.lower().endswith(".gif") else "image/png"
                blob = self.upload_blob(target_media, mime_type=mime)
                if blob:
                    blob_mime = str(blob.get("mimeType", ""))
                    if blob_mime.startswith("image/"):
                        record["embed"] = {
                            "$type": "app.bsky.embed.images",
                            "images": [
                                {
                                    "alt": "Technical architecture and benchmark visualizer",
                                    "image": blob
                                }
                            ]
                        }
                    else:
                        print(f"[BlueskyClient] Warning: uploaded blob mimeType '{blob_mime}' is not image/*; skipping embed.")

        payload = {
            "repo": self.session["did"],
            "collection": "app.bsky.feed.post",
            "record": record
        }

        headers = {
            "Authorization": f"Bearer {self.session['accessJwt']}",
            "Content-Type": "application/json"
        }

        try:
            res = requests.post(url, json=payload, headers=headers, timeout=10)
            if res.status_code == 200:
                data = res.json()
                uri = data.get("uri", "")
                return self._finish(True, f"Post published to Bluesky successfully! (URI: {uri})")
            else:
                return self._finish(False, f"Bluesky posting error: {res.text}")
        except Exception as e:
            return self._finish(False, f"Bluesky network error after submission: {e}", unknown=True)


    def get_trending_topics(
        self,
        limit: int = 25,
        preferred_categories: Tuple[str, ...] = (
            "science-tech",
            "entertainment",
            "science-tech",
            "gaming",
            "culture",
            "news",
            "sports",
        ),
    ) -> List[Dict[str, Any]]:
        """Fetches live Bluesky Trending Tab topics: tech-first, mixed with gaming, entertainment, culture, news, and sports."""
        url = "https://public.api.bsky.app/xrpc/app.bsky.unspecced.getTrends"
        try:
            res = requests.get(url, params={"limit": limit}, timeout=10)
            if res.status_code != 200:
                return []
            raw_trends = res.json().get("trends", []) or []
        except Exception:
            return []

        unique_keys = list(dict.fromkeys(c.lower() for c in preferred_categories))
        buckets: Dict[str, List[Dict[str, Any]]] = {c: [] for c in unique_keys}
        others: List[Dict[str, Any]] = []
        for item in raw_trends:
            title = str(item.get("displayName") or item.get("topic") or "").strip()
            if not title:
                continue
            category = str(item.get("category") or "other").strip().lower()
            entry = {
                "title": title,
                "summary": str(item.get("description") or "").strip(),
                "category": category,
                "postCount": int(item.get("postCount") or 0),
                "topic": str(item.get("topic") or "").strip(),
                "_cat_rank": unique_keys.index(category) if category in unique_keys else len(unique_keys),
            }
            if category in buckets:
                buckets[category].append(entry)
            else:
                others.append(entry)

        for cat in unique_keys:
            buckets[cat].sort(key=lambda t: -t["postCount"])
        others.sort(key=lambda t: -t["postCount"])

        # Interleave using preferred_categories weights (tech appears 2x for a tech-first human persona)
        interleaved: List[Dict[str, Any]] = []
        cursors = {c: 0 for c in unique_keys}
        while True:
            added_any = False
            for cat in preferred_categories:
                key = cat.lower()
                idx = cursors[key]
                if idx < len(buckets[key]):
                    interleaved.append(buckets[key][idx])
                    cursors[key] = idx + 1
                    added_any = True
            if not added_any:
                break
        interleaved.extend(others)
        return interleaved

    def update_profile_description(
        self,
        description: str,
        display_name: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """Update Bluesky profile bio via official ATProto API, preserving avatar & banner."""
        if not self.session:
            ok, msg = self.login()
            if not ok:
                return False, msg
        did = self.session["did"]
        headers = {"Authorization": f"Bearer {self.session['accessJwt']}"}
        existing: Dict[str, Any] = {}
        try:
            r = requests.get(
                "https://bsky.social/xrpc/com.atproto.repo.getRecord",
                params={"repo": did, "collection": "app.bsky.actor.profile", "rkey": "self"},
                headers=headers,
                timeout=15,
            )
            if r.status_code == 200:
                existing = r.json().get("value") or {}
        except Exception:
            pass

        record = dict(existing)
        record["$type"] = "app.bsky.actor.profile"
        record["description"] = description.strip()[:256]
        if display_name is not None:
            record["displayName"] = display_name.strip()[:64]

        try:
            res = requests.post(
                "https://bsky.social/xrpc/com.atproto.repo.putRecord",
                json={
                    "repo": did,
                    "collection": "app.bsky.actor.profile",
                    "rkey": "self",
                    "record": record,
                },
                headers=headers,
                timeout=15,
            )
            if res.status_code == 200:
                return True, "updated profile description"
            return False, f"HTTP {res.status_code}: {res.text[:200]}"
        except Exception as exc:
            return False, str(exc)

    def update_profile_avatar(self, image_path: str) -> Tuple[bool, str]:
        """Upload and set Bluesky profile avatar via official ATProto API (preserving bio & banner)."""
        if not self.session:
            ok, msg = self.login()
            if not ok:
                return False, msg
        did = self.session["did"]
        headers = {"Authorization": f"Bearer {self.session['accessJwt']}"}
        from pathlib import Path
        img_file = Path(image_path)
        if not img_file.exists():
            return False, f"avatar file missing: {image_path}"
        mime = "image/png" if img_file.suffix.lower() == ".png" else "image/jpeg"
        try:
            up = requests.post(
                "https://bsky.social/xrpc/com.atproto.repo.uploadBlob",
                headers={**headers, "Content-Type": mime},
                data=img_file.read_bytes(),
                timeout=30,
            )
            if up.status_code != 200:
                return False, f"uploadBlob HTTP {up.status_code}: {up.text[:200]}"
            blob = up.json().get("blob")
            if not blob:
                return False, "uploadBlob returned no blob"

            existing: Dict[str, Any] = {}
            r = requests.get(
                "https://bsky.social/xrpc/com.atproto.repo.getRecord",
                params={"repo": did, "collection": "app.bsky.actor.profile", "rkey": "self"},
                headers=headers,
                timeout=15,
            )
            if r.status_code == 200:
                existing = r.json().get("value") or {}
            record = dict(existing)
            record["$type"] = "app.bsky.actor.profile"
            record["avatar"] = blob

            res = requests.post(
                "https://bsky.social/xrpc/com.atproto.repo.putRecord",
                json={
                    "repo": did,
                    "collection": "app.bsky.actor.profile",
                    "rkey": "self",
                    "record": record,
                },
                headers=headers,
                timeout=15,
            )
            if res.status_code == 200:
                return True, "updated profile avatar"
            return False, f"putRecord HTTP {res.status_code}: {res.text[:200]}"
        except Exception as exc:
            return False, str(exc)

    def search_viral_posts(self, query: str = "AI LLM benchmark", limit: int = 5) -> List[Dict[str, Any]]:
        """Searches top relevant posts on Bluesky via XRPC API."""
        if not self.session:
            ok, _ = self.login()
            if not ok:
                return []
        url = "https://bsky.social/xrpc/app.bsky.feed.searchPosts"
        headers = {"Authorization": f"Bearer {self.session['accessJwt']}"}
        try:
            res = requests.get(url, params={"q": query, "limit": limit, "sort": "top"}, headers=headers, timeout=10)
            if res.status_code == 200:
                return res.json().get("posts", [])
        except Exception:
            pass
        return []

    def list_notifications(self, limit: int = 15) -> List[Dict[str, Any]]:
        """Fetches recent Bluesky notifications (replies, mentions) via XRPC API."""
        if not self.session:
            ok, _ = self.login()
            if not ok:
                return []
        url = "https://bsky.social/xrpc/app.bsky.notification.listNotifications"
        headers = {"Authorization": f"Bearer {self.session['accessJwt']}"}
        try:
            res = requests.get(url, params={"limit": limit}, headers=headers, timeout=10)
            if res.status_code == 200:
                return res.json().get("notifications", [])
        except Exception:
            pass
        return []

    def reply(self, parent_post: Dict[str, Any], reply_text: str) -> Tuple[bool, str]:
        """
        Replies to a specific Bluesky post using official AT Protocol thread refs (root and parent).
        """
        self._reset_outcome()
        if self.dry_run:
            return self._finish(True, f"[DRY RUN] Bluesky reply simulated: {reply_text[:60]}...")
        reply_text = str(reply_text or "").strip()
        if len(reply_text) > 295:
            reply_text = reply_text[:292].rsplit(" ", 1)[0].rstrip(".,:;") + "..."
        if not reply_text:
            return self._finish(False, "Bluesky reply text is empty.")
        if not self.session:
            ok, msg = self.login()
            if not ok:
                return self._finish(False, msg)

        parent_uri = parent_post.get("uri", "")
        parent_cid = parent_post.get("cid", "")
        if not parent_uri or not parent_cid:
            return self._finish(False, "Invalid parent post details (missing uri or cid).")

        # Determine root: if the post is already a reply, use its record.reply.root, otherwise it is the root
        record_reply = parent_post.get("record", {}).get("reply", {})
        root_ref = record_reply.get("root", {"uri": parent_uri, "cid": parent_cid})

        url = "https://bsky.social/xrpc/com.atproto.repo.createRecord"
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

        record: Dict[str, Any] = {
            "$type": "app.bsky.feed.post",
            "text": reply_text,
            "langs": ["en"],
            "createdAt": now_iso,
            "reply": {
                "root": root_ref,
                "parent": {"uri": parent_uri, "cid": parent_cid}
            }
        }

        facets = detect_facets(reply_text)
        if facets:
            record["facets"] = facets

        payload = {
            "repo": self.session["did"],
            "collection": "app.bsky.feed.post",
            "record": record
        }
        headers = {
            "Authorization": f"Bearer {self.session['accessJwt']}",
            "Content-Type": "application/json"
        }
        try:
            res = requests.post(url, json=payload, headers=headers, timeout=10)
            if res.status_code == 200:
                return self._finish(True, "Reply posted to Bluesky successfully!")
            else:
                return self._finish(False, f"Bluesky reply error: {res.text}")
        except Exception as e:
            return self._finish(False, f"Bluesky network error after submission: {e}", unknown=True)
