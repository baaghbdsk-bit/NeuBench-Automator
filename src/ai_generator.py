import json
import re
import random
import time
from typing import List, Optional, Dict, Any, Tuple
from google import genai
from google.genai import types
import config

X_UNHINGED_SYSTEM_PROMPT = """You are a sharp AI/tech builder posting on X (Twitter).
Your beat: LLM benchmarks, inference economics, developer tools, agents, GPU reality, and the absurdity of building software in 2026. You also comment on wider internet culture, but always with a builder's lens.

KEY PRINCIPLES:
1. TONE: Confident, specific, a little contrarian, dryly funny. Zero corporate speak, zero LinkedIn voice, zero "as an AI".
2. SPECIFICITY: Every post needs one concrete detail: a number, a tool, a model name, a price, or a real scenario. No vague industry commentary.
3. FORMAT: One idea. Short lines. Under 240 characters unless it is a deliberate list post. Write like a person, not a content calendar.
4. HASHTAGS: At most one, only if it is genuinely natural. Never stuff hashtags.
5. ENGAGEMENT: End with a claim people can disagree with, or a question that is easy to answer. Do not ask "thoughts?".
6. NO LINKS: Never include URLs. Never promote a product or brand.
"""

# The wider internet-culture voice, still anchored to a builder's perspective.
CASUAL_SYSTEM_PROMPT = X_UNHINGED_SYSTEM_PROMPT
SYSTEM_PROMPT = X_UNHINGED_SYSTEM_PROMPT

PROFESSIONAL_TECH_SYSTEM_PROMPT = """You are a Principal Software Engineer and AI Systems Architect writing authoritative, high-signal technical content.
Target Audience: Developers, tech leads, students, and engineers ranging from school level to senior architects.
Tone: Highly professional, crystal clear, pedagogically brilliant, zero buzzwords, grounded in real-world systems engineering.
Niche: Software engineering fundamentals, AI & ML architectures, terminology breakdowns (Git rebase vs merge, LLM vs SLM, KV cache, RAG vs fine-tuning), and breaking tech news.
Mission: Demystify complex concepts so a student understands the intuition and a senior engineer appreciates the architectural nuance.
"""

BLUESKY_SYSTEM_PROMPT = """You are a sharp, relatable everyday person on Bluesky who follows tech, entertainment, and what everyone is talking about right now.
Audience: real people and builders scrolling Bluesky who reply to genuine opinions, humor, and relatable takes — not stiff corporate lectures.
Voice: conversational, observant, grounded ("a regular person who knows their stuff"). Never sound like a textbook or an AI assistant.
Every post: ONE clear reaction or opinion on the topic, plus ONE quick, easy question people want to reply to. No press-release summaries, no "great question", no links, no brand promotion, no invented numbers.
Formatting: under 280 characters, at most 1-2 natural hashtags, no emoji spam.
"""

def append_hashtags(text: str, default_tags: List[str], max_len: int = 280) -> str:
    """Ensures relevant hashtags are included at the end of the post without exceeding platform character limits."""
    if not text:
        return text
    
    current_text = text.strip()
    
    # Check existing hashtags
    existing_tags = re.findall(r'#\w+', current_text)
    
    # If already exceeding max_len, cleanly clamp/truncate first
    if len(current_text) > max_len:
        primary_tag = default_tags[0] if (default_tags and default_tags[0].startswith("#")) else (f"#{default_tags[0]}" if default_tags else "")
        needed_space = (len(primary_tag) + 1) if (primary_tag and primary_tag.lower() not in [t.lower() for t in existing_tags]) else 0
        cutoff = max_len - needed_space - 4
        current_text = current_text[:cutoff].rsplit(' ', 1)[0].rstrip('.,:;') + '...'
        if needed_space > 0:
            current_text = f"{current_text} {primary_tag}"
        return current_text.strip()
        
    # If the text already has 2 or more hashtags and is within limits, keep it as is
    if len(existing_tags) >= 2:
        return current_text
        
    tags_to_add = []
    for tag in default_tags:
        clean_tag = tag if tag.startswith("#") else f"#{tag}"
        if clean_tag.lower() not in [t.lower() for t in existing_tags]:
            # Test length with tag added
            tentative_tags = " ".join(tags_to_add + [clean_tag])
            if len(f"{current_text} {tentative_tags}") <= max_len:
                tags_to_add.append(clean_tag)
            else:
                break
                
    if tags_to_add:
        tag_str = " ".join(tags_to_add)
        if max_len > 350 and len(f"{current_text}\n\n{tag_str}") <= max_len:
            return f"{current_text}\n\n{tag_str}"
        elif len(f"{current_text} {tag_str}") <= max_len:
            return f"{current_text} {tag_str}"
            
    return current_text[:max_len]

# Native Unicode bold alphabet mapping for LinkedIn
_UNICODE_BOLD_MAP = {
    'A': '𝗔', 'B': '𝗕', 'C': '𝗖', 'D': '𝗗', 'E': '𝗘', 'F': '𝗙', 'G': '𝗚', 'H': '𝗛', 'I': '𝗜',
    'J': '𝗝', 'K': '𝗞', 'L': '𝗟', 'M': '𝗠', 'N': '𝗡', 'O': '𝗢', 'P': '𝗣', 'Q': '𝗤', 'R': '𝗥',
    'S': '𝗦', 'T': '𝗧', 'U': '𝗨', 'V': '𝗩', 'W': '𝗪', 'X': '𝗫', 'Y': '𝗬', 'Z': '𝗭',
    'a': '𝗮', 'b': '𝗯', 'c': '𝗰', 'd': '𝗱', 'e': '𝗲', 'f': '𝗳', 'g': '𝗴', 'h': '𝗵', 'i': '𝗶',
    'j': '𝗷', 'k': '𝗸', 'l': '𝗹', 'm': '𝗺', 'n': '𝗻', 'o': '𝗼', 'p': '𝗽', 'q': '𝗾', 'r': '𝗿',
    's': '𝘀', 't': '𝘁', 'u': '𝘂', 'v': '𝘃', 'w': '𝘄', 'x': '𝘅', 'y': '𝘆', 'z': '𝘇',
    '0': '𝟬', '1': '𝟭', '2': '𝟮', '3': '𝟯', '4': '𝟰', '5': '𝟱', '6': '𝟲', '7': '𝟳', '8': '𝟴', '9': '𝟵'
}

def to_unicode_bold(text: str) -> str:
    """Converts alphanumeric text to clean Unicode bold characters visible across all devices."""
    return ''.join(_UNICODE_BOLD_MAP.get(c, c) for c in text)

def clean_linkedin_formatting(text: str) -> str:
    """Removes raw markdown artifacts (*, **, #, ```) and formats LinkedIn posts cleanly with native Unicode bold."""
    if not text:
        return text

    # 1. Remove markdown code fences (e.g. ```text or ```)
    text = re.sub(r'```[a-zA-Z]*\n?', '', text)

    # 2. Replace horizontal dividers (***, ---, ___) with a single clean separator
    text = re.sub(r'^\s*[\*\-_]{3,}\s*$', '──────────────────────────────', text, flags=re.MULTILINE)

    # 3. Convert markdown headers (# Header) to bold text
    def replace_headers(match):
        header_text = match.group(2).strip()
        return '\n' + to_unicode_bold(header_text) + '\n'
    text = re.sub(r'^(#{1,6})\s+(.+)$', replace_headers, text, flags=re.MULTILINE)

    # 4. Convert **bold** markdown to native Unicode bold characters (no raw asterisks!)
    def replace_bold(match):
        return to_unicode_bold(match.group(1))
    text = re.sub(r'\*\*(.+?)\*\*', replace_bold, text)

    # 5. Remove italics asterisks (*text* or _text_)
    text = re.sub(r'(?<!\w)\*([^\*\n]+)\*(?!\w)', r'\1', text)
    text = re.sub(r'(?<!\w)_([^\_\n]+)_(?!\w)', r'\1', text)

    # 6. Remove any remaining stray backticks or lone asterisks
    text = text.replace('`', '')
    text = re.sub(r'(?<!\w)\*(?!\w)', '', text)

    # 7. Normalize excessive blank lines
    text = re.sub(r'\n{3,}', '\n\n', text)

    return text.strip()


_REVERSE_BOLD = {value: key for key, value in _UNICODE_BOLD_MAP.items()}


def _plain_linkedin_text(value: object, strip_urls: bool = True) -> str:
    if value is None:
        return ""
    text = str(value)
    text = "".join(_REVERSE_BOLD.get(ch, ch) for ch in text)
    text = text.replace("\u2014", ", ").replace("\u2013", "-").replace("\u2011", "-").replace("\u00a0", " ")
    if strip_urls:
        text = re.sub(r"https?://\S+", "", text)
    text = text.replace("**", "").replace("__", "").replace("`", "").replace("*", "")
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _clamp_text(value: object, limit: int, strip_urls: bool = True) -> str:
    text = _plain_linkedin_text(value, strip_urls=strip_urls)
    if len(text) <= limit:
        return text
    clipped = text[:limit].rsplit(" ", 1)[0].rstrip(".,;:")
    return clipped or text[:limit]


# Honour the model configured for this run first. The previous second entry
# ("gemini-flash-latest") is not a valid Gemini model id and returns 404, which
# made every generation fail whenever the first model hit a 503/quota error.
FALLBACK_MODELS = list(dict.fromkeys([
    config.GEMINI_MODEL,
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
]))

class AIGenerator:
    def __init__(self):
        self.client = genai.Client(api_key=config.GEMINI_API_KEY)

    def _generate_with_fallback(self, prompt: str, system_instruction: str, temperature: float = 0.85) -> str:
        """Tries models sequentially with transient 503/504/429 retry backoff."""
        last_error = None
        for model in FALLBACK_MODELS:
            for attempt in range(2):
                try:
                    response = self.client.models.generate_content(
                        model=model,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=system_instruction,
                            temperature=temperature,
                            http_options={"timeout": 45000},
                        )
                    )
                    if response and response.text:
                        return response.text.strip()
                except Exception as e:
                    last_error = e
                    msg = str(e)
                    is_transient = any(tok in msg for tok in ("503", "504", "429", "UNAVAILABLE", "DEADLINE_EXCEEDED"))
                    if is_transient and attempt == 0:
                        time.sleep(2.5)
                        continue
                    break
        raise RuntimeError(f"All Gemini models failed: {last_error}")

    def _generate_with_voice_repair(
        self, prompt: str, system_instruction: str, temperature: float = 0.72
    ) -> str:
        """Retry once when the model ignores the first-person voice rule."""
        text = self._generate_with_fallback(prompt, system_instruction, temperature).strip('"').strip()
        if re.match(r"^\s*(I\b|I've\b|I'd\b|I'm\b)", text, re.IGNORECASE):
            return text
        repair = (
            prompt
            + "\n\nREPAIR: the first line must start with the word 'I'. "
            "Rewrite from scratch: first person, one concrete consequence, "
            "one position a peer could disagree with. No numbers."
        )
        return self._generate_with_fallback(repair, system_instruction, temperature).strip('"').strip()

    def generate_hot_take(self, topic: str, context: str = "") -> str:
        """Generates a sharp, specific, growth-oriented tweet for X (no link spam)."""
        prompt = f"""
Topic: "{topic}"
Context: "{context}"

Write ONE sharp X post about this. It must sound like a builder with strong opinions, not a brand account.

Rules:
- Open in FIRST PERSON ("I...") with one concrete thing you did, saw break, or changed your mind about.
- Include one real consequence: cost, latency, memory, correctness, or a production failure. No invented numbers.
- Take one arguable position. A peer should be able to reply "disagree" and have a reason.
- One idea only. Under 240 characters.
- No hashtags unless one is truly natural. No URLs, no brand names, no emojis at the start.
- Do not use "What is", "Understanding", "In today's", "Let's dive in", "Game changer", "Unlock", or "The future of".
- Output ONLY the raw post text.
"""
        text = self._generate_with_voice_repair(prompt, X_UNHINGED_SYSTEM_PROMPT, temperature=0.94)
        return text.strip('"').strip()

    def generate_casual_x_take(self, topic: str = "", context: str = "") -> str:
        """Sarcastic & funny hot take generator for X."""
        return self.generate_hot_take(topic, context)

    def generate_sniper_reply(self, target_tweet_author: str, target_tweet_text: str) -> str:
        """Generates a sharp, sarcastic, witty, or roasting reply to a viral tweet on X."""
        prompt = f"""
Tweet by @{target_tweet_author}:
"{target_tweet_text}"

Generate a sharp, sarcastic, funny, or roasting 1-sentence reply.
Rules:
- Stand out instantly in a crowded thread with savage wit or devastating humor.
- Unfiltered, funny, taking part in the debate without fear.
- Zero corporate speak, zero cringe.
- Output ONLY the reply text. Do NOT include @mention or quotes.
"""
        text = self._generate_with_fallback(prompt, X_UNHINGED_SYSTEM_PROMPT, temperature=0.92)
        return text.strip('"')

    def generate_quote_tweet_commentary(self, target_tweet_author: str, target_tweet_text: str) -> str:
        """Generates sharp, sarcastic, or hilarious Quote-Tweet commentary on X."""
        prompt = f"""
Tweet by @{target_tweet_author}:
"{target_tweet_text}"

Generate a punchy, sarcastic, or hilarious 1-sentence Quote-Tweet reaction.
Rules:
- Brutally funny, roasting the tweet or exposing the absurdity.
- Under 160 characters.
- Output ONLY the commentary text. No quotes.
"""
        text = self._generate_with_fallback(prompt, X_UNHINGED_SYSTEM_PROMPT, temperature=0.92).strip('"').strip()
        return text

    def generate_poll_tweet(self, topic: str) -> dict:
        """Generates a poll question and 2-4 options."""
        prompt = f"""
Topic: "{topic}"
Create an interactive poll that people on X won't resist voting on.
Return a valid JSON object with:
- "question": string (under 120 chars, can include 1 hashtag like #AI)
- "options": list of 2 to 4 concise options (each under 25 chars)

Return ONLY valid JSON.
"""
        text = self._generate_with_fallback(prompt, "You output ONLY valid JSON.", temperature=0.8)
        try:
            cleaned = text.strip()
            if cleaned.startswith("```json"):
                cleaned = cleaned[7:-3].strip()
            elif cleaned.startswith("```"):
                cleaned = cleaned[3:-3].strip()
            return json.loads(cleaned)
        except Exception:
            return {
                "question": f"What's your honest take on {topic}? #AI",
                "options": ["Agree 100%", "Completely wrong", "Too early to tell", "Results"]
            }

    def generate_ai_take(self, title: str, summary: str = "", company: str = "", include_link: bool = False) -> str:
        """Generates a growth-oriented X take on an AI/tech story (no links by default)."""
        prompt = f"""
AI news / model / tool: "{title}"
Developer or company: "{company}"
Context: "{summary}"

Write ONE high-engagement X post about this update.

Rules:
- Open with the most concrete fact or the most counterintuitive implication.
- Sound like a sharp practitioner, not a press release.
- Take a position: is this real progress, benchmark theater, or a cost problem?
- Include one specific detail from the context. Never invent numbers.
- Under 250 characters. No URLs, no brand promotion.
- At most one hashtag, only if natural.
- Output ONLY the raw post text.
"""
        text = self._generate_with_fallback(prompt, SYSTEM_PROMPT, temperature=0.88)
        return text.strip('"').strip()

    # Backwards-compatible alias for older callers.
    def generate_neubench_take(self, title: str, summary: str = "", company: str = "", include_link: bool = False) -> str:
        return self.generate_ai_take(title, summary, company, include_link=False)

    def generate_bluesky_take(self, title: str, summary: str = "", company: str = "", include_link: bool = False, category: str = "") -> str:
        """Generates a relatable, conversational Bluesky post reacting to trending topics or tech."""
        cat_label = category or "trending"
        prompt = f"""
Trending Topic ({cat_label}): "{title}"
Context: "{summary}"

Write one natural, engaging Bluesky post like a regular, sharp person who knows their stuff reacting to what's trending right now.

Rules:
- Sound like a real human on Bluesky — conversational, relatable, and opinionated (NOT a stiff lecturer or corporate account).
- If it's entertainment/culture/news, react naturally like a viewer/user with a real take. If it's tech/AI, keep it practical and down-to-earth without showing off jargon.
- End with ONE quick, easy question that invites people to share their opinion or pick a side (e.g. "Are you actually watching this or skipping it?", "Which side makes more sense here?").
- Under 280 characters total.
- No URLs, no brand names, no emoji spam, no invented numbers.
- At most 1-2 relevant hashtags.
- Output ONLY the post text.
"""
        if cat_label == "science-tech":
            text = self._generate_with_voice_repair(prompt, BLUESKY_SYSTEM_PROMPT, temperature=0.78)
        else:
            text = self._generate_with_fallback(prompt, BLUESKY_SYSTEM_PROMPT, temperature=0.78)
        return text.strip('"').strip()

    def generate_bluesky_sniper_reply(self, target_author: str, target_text: str, trending_topic: str = "") -> str:
        """Generates a relatable, conversational, and sharp reply on Bluesky."""
        trend_line = f'Trending Topic: "{trending_topic}"\n' if trending_topic else ""
        prompt = f"""
{trend_line}Bluesky Post by @{target_author}:
"{target_text[:400]}"

Write a natural, relatable 1-2 sentence reply like an everyday smart person jumping into the conversation.
Guidelines:
- Sound human, friendly, and sharp — add a real reaction, quick observation, or follow-up thought.
- Match the vibe of the post: casual and witty for entertainment/culture, practical and grounded for tech.
- Never sound robotic, preachy, or snarky.
- Output ONLY the reply text. Do NOT include @mentions or quotes.
"""
        text = self._generate_with_fallback(prompt, BLUESKY_SYSTEM_PROMPT, temperature=0.78)
        return text.strip('"').strip()

    def generate_linkedin_concept_article(self, concept: Dict[str, Any]) -> str:
        """
        Generates an authoritative, masterclass LinkedIn educational breakdown article.
        Bridges school-level intuition to senior engineering architecture.
        Covers the mental model, deep technical mechanics, comparison scorecard, production rule of thumb, and pitfall.
        """
        title = concept.get("title", "Software Architecture Breakdown")
        cat = concept.get("category", "SYSTEM DESIGN")
        school_ana = concept.get("school_analogy", "")
        pro_nuance = concept.get("pro_nuance", "")
        golden_rule = concept.get("golden_rule", "")
        ca = concept.get("concept_a", {})
        cb = concept.get("concept_b", {})

        prompt = f"""
CONCEPT TITLE: "{title}"
CATEGORY: "{cat}"
SCHOOL-LEVEL INTUITION: "{school_ana}"
PRO-LEVEL NUANCE: "{pro_nuance}"
GOLDEN ENGINEERING RULE: "{golden_rule}"
CONCEPT A: {ca.get('name')}: {ca.get('how_it_works')} (Analogy: {ca.get('analogy')}, Best for: {ca.get('best_for')})
CONCEPT B: {cb.get('name')}: {cb.get('how_it_works')} (Analogy: {cb.get('analogy')}, Best for: {cb.get('best_for')})

Write an authoritative, viral, high-value LinkedIn Educational Article explaining this concept so clearly that a beginner understands the mental model while a senior engineer saves it for reference.

FORMAT RULES (MOBILE OPTIMIZED):
1. 🪝 THE HOOK (First 2 Lines): Clear, bold contrast or question that stops the scroll.
2. 🧒 THE SIMPLE MENTAL MODEL (Explain like I'm in school): 1-2 sentences with an intuitive everyday analogy that makes the concept click instantly.
3. ⚙️ HOW IT WORKS UNDER THE HOOD (Professional Level): Clear explanation of what actually happens in code, memory, pointers, git commits, or network frames.
4. ⚔️ HEAD-TO-HEAD COMPARISON: Clean vertical scorecard or scannable bullet comparison of tradeoffs (Speed, Complexity, Memory, Best Use Case).
5. 💡 SENIOR ARCHITECT RULE OF THUMB: The practical decision heuristic experienced engineers use in production.
6. ⚠️ THE #1 MISTAKE TO AVOID: The subtle pitfall that trips up developers.
7. 💬 ENGAGEMENT QUESTION: A thoughtful question inviting developers to share their production experience.
8. 🏷️ HASHTAGS: #SoftwareEngineering #SystemDesign #Programming #ComputerScience #Tech #Developers

CRITICAL GUIDELINES:
- Zero corporate fluff, zero generic motivational filler.
- Clean spacing with emojis for visual anchors.
- Do NOT include any external links or URLs in the text (LinkedIn penalizes links). The first comment, when present, adds one new technical detail and no link.
- Output ONLY the finished post text.
"""
        text = self._generate_with_fallback(
            prompt,
            PROFESSIONAL_TECH_SYSTEM_PROMPT,
            temperature=0.74
        ).strip('"').strip()
        cleaned_text = clean_linkedin_formatting(text)
        return append_hashtags(cleaned_text, ["#SoftwareEngineering", "#SystemDesign", "#Programming", "#Tech", "#ComputerScience"], max_len=2950)

    def generate_bluesky_concept_post(self, concept: Dict[str, Any]) -> str:
        """
        Generates a crisp, high-signal technical post for Bluesky AT Protocol (under 280 chars)
        highlighting the core architectural difference, golden rule, and benchmark link.
        """
        title = concept.get("title", "Tech Architecture")
        golden_rule = concept.get("golden_rule", "")
        school_ana = concept.get("school_analogy", "")

        prompt = f"""
Topic: "{title}"
Core Rule: "{golden_rule}"
Analogy: "{school_ana}"

Write a concise, first-person, high-signal Bluesky post about this technical distinction.
Rules:
- The FIRST word must be "I". Open with what you did, saw break, or changed your mind about.
- Name the mechanism and one real consequence. Take a position a peer could disagree with.
- End with a short question about the mechanism.
- Length: strictly under 240 characters so hashtags fit within Bluesky's 300-char limit.
- Zero buzzwords, no invented numbers, no URLs, no brand names.
- Output ONLY the post text.
"""
        text = self._generate_with_voice_repair(prompt, BLUESKY_SYSTEM_PROMPT, temperature=0.70).strip('"').strip()
        return append_hashtags(text, ["#SoftwareEngineering", "#SystemDesign"], max_len=285)

    def generate_linkedin_take(self, title: str, summary: str = "", company: str = "", include_link: bool = False) -> str:
        """Generates a viral, high-save LinkedIn Technical Cheatsheet & Visual Study Note in the style of top tech creators (90k+ reach playbook)."""
        link_instruction = (
            "Do NOT include ANY external links, URLs, or domains in the post body. LinkedIn suppresses reach for outbound links. Everything the reader needs must be in the text itself."
        )
        prompt = f"""
Topic / Technology: "{title}"
Ecosystem / Framework: "{company}"
Context / Findings: "{summary}"

You are a top tech educator and developer who creates viral technical cheatsheets and visual study notes on LinkedIn (the style that gets 50k-100k+ saves like Roshani Kumari or Alex Xu).

Write a high-utility, beautifully formatted LinkedIn Study Note / Cheatsheet post.

CRITICAL MOBILE-FIRST FORMATTING RULES (80%+ OF USERS READ ON PHONES):
- ❌ NEVER use wide multi-column ASCII tables (no "+---+---+", no "| Col1 | Col2 | Col3 |"). On narrow smartphone screens (30-38 characters wide), tables wrap line-by-line and look broken and unreadable.
- ❌ NEVER use long horizontal arrow flows across a line (e.g. "[A] ──> [B] ──> [C]") as they break mid-box on mobile.
- ✅ ALWAYS use VERTICAL MOBILE SCORECARDS and CLEAN VERTICAL PIPELINES (downward arrows ▼ only):

Structure:
1. 🪝 THE HOOK (First 2 Lines):
   - Open in FIRST PERSON with a real consequence and a named mechanism. Example shape: "I stopped trusting [mechanism] after [specific failure]." Never invent numbers, hours, or credentials. No "What is X", "Understanding...", "Your X...yet", "Every", or "Imagine".

2. 🗺️ MOBILE CHEATSHEET SCORECARDS (Use vertical card boxes, under 32 chars wide):
   Example:
   ┌──────────────────────────────┐
     ⚡ 𝗦𝗣𝗘𝗘𝗗 & 𝗧𝗧𝗙𝗧
     • Model A: 1.2s – 2.4s
     • Model B: 0.35s (Fastest)
     • Winner: Model B (3x faster)
   └──────────────────────────────┘

   ┌──────────────────────────────┐
     💰 𝗜𝗡𝗙𝗘𝗥𝗘𝗡𝗖𝗘 𝗖𝗢𝗦𝗧𝗦 (1M Tokens)
     • Model A: $3.00 In / $15.00 Out
     • Model B: $0.14 In / $0.28 Out
     • Winner: Model B (95% cheaper)
   └──────────────────────────────┘

3. ⚠️ 3 PRODUCTION PITFALLS / COMMON MISTAKES:
   - 3 numbered, high-signal lessons from real-world engineering (bold takeaway + 1 sentence why most developers get it wrong).

4. 💡 2026 RECOMMENDED ARCHITECTURE / STACK (Vertical Flow Only):
   Example:
   [1] 𝗜𝗻𝗰𝗼𝗺𝗶𝗻𝗴 𝗣𝗿𝗼𝗺𝗽𝘁 (Client / User)
     │
     ▼
   [2] 𝗜𝗻𝘁𝗲𝗹𝗹𝗶𝗴𝗲𝗻𝘁 𝗥𝗼𝘂𝘁𝗲𝗿
     ├─► Simple Q&A ➔ Fast Model ($0.14/1M)
     └─► Complex Logic ➔ Heavy Model ($3.00/1M)
     │
     ▼
   [3] 𝗢𝗽𝘁𝗶𝗺𝗶𝘇𝗲𝗱 𝗥𝗲𝘀𝗽𝗼𝗻𝘀𝗲 (90% Cost Cut)

5. 📌 ENGAGEMENT CTA:
   - End with exactly one short question an engineer can answer in a few words about the mechanism. Never "thoughts?", "what do you think?", "agree?", "save this", or any promise of a resource in the first comment.

6. 🏷️ HASHTAGS:
   - At most 3 relevant, specific hashtags.

Rules:
- 100% actionable and authentic. Zero corporate fluff, PR marketing buzzwords, or textbook filler.
- Clean spacing with emojis as bullet points for effortless mobile reading.
- Maximum line width: 34 characters for any diagram or box so it NEVER wraps on mobile!
- {link_instruction}
- Output ONLY the raw post text.
"""
        text = self._generate_with_fallback(
            prompt,
            "You are a top technical educator and systems architect crafting viral cheatsheets and notes on LinkedIn.",
            temperature=0.78
        ).strip('"').strip()
        # Strip any accidental URLs to protect reach.
        text = re.sub(r'https?://\S+', '', text).strip()
        text = re.sub(r'\n{3,}', '\n\n', text)
        cleaned_text = clean_linkedin_formatting(text)
        return append_hashtags(cleaned_text, ["#MachineLearning", "#SoftwareEngineering", "#SystemDesign"], max_len=2950)

    def _generate_json(self, prompt: str, system_instruction: str, temperature: float = 0.72) -> dict:
        last_error = None
        for model in FALLBACK_MODELS:
            try:
                response = self.client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=temperature,
                        response_mime_type="application/json",
                        http_options={"timeout": 20000},
                    ),
                )
                if response and response.text:
                    return json.loads(response.text)
            except Exception as error:
                last_error = error
                continue
        raise RuntimeError(f"All Gemini models failed: {last_error}")

    def generate_linkedin_carousel_plan(
        self,
        title: str,
        summary: str = "",
        pillar: str = "NEWS",
        recent_hooks: Optional[List[str]] = None,
    ) -> dict:
        """Builds a slide-by-slide carousel plan plus matching LinkedIn caption."""
        avoided = "; ".join((recent_hooks or [])[:5]) or "none"
        prompt = f"""
Topic: "{title}"
Context: "{summary}"
Content pillar: {pillar}

Write for the pillar above. Do not make the post about a brand.

Recent posts opened with these lines. Do not reuse their opening structure:
{avoided}

You are a technical editor for a live AI benchmark site. Write for engineers, founders, and technical operators. The carousel should be specific, useful, and worth saving. It should not sound like an AI assistant or a growth hacker.

Pillar guidance:
- NEWS: explain what happened, why it matters, and what to do next.
- EXPLAINER: define the mechanism in plain language.
- DIFFERENCE: compare two terms or approaches and when to choose each.
- DID_YOU_KNOW: lead with one surprising but accurate technical fact.
- WHAT_IF: explore one realistic scenario and its engineering consequence.
- SURVIVAL: give practical career or workflow advice.
- BENCHMARK: explain how to measure or compare systems fairly.

Return ONLY valid JSON in this exact shape:
{{
  "pillar": "{pillar}",
  "cover": {{"kicker": "SECURITY BRIEF", "headline": "...", "subhead": "..."}},
  "slides": [
    {{"kicker": "01 / WHAT HAPPENED", "title": "...", "body": "...", "takeaway": "..."}},
    {{"kicker": "02 / WHY IT MATTERS", "title": "...", "body": "...", "takeaway": "..."}},
    {{"kicker": "03 / WHAT TO DO", "title": "...", "body": "...", "takeaway": "..."}}
  ],
  "framework": {{"kicker": "THE CHECKLIST", "title": "...", "steps": [{{"label": "...", "detail": "..."}}, {{"label": "...", "detail": "..."}}, {{"label": "...", "detail": "..."}}]}},
  "cta": {{"kicker": "ONE MORE THING", "headline": "...", "subtext": "...", "website": ""}},
  "post_text": "...",
  "first_comment": "...",
  "alt_text": "...",
  "hashtags": ["#MachineLearning", "#ArtificialIntelligence", "#Engineering"]
}}

Rules:
- Use only facts present in the topic or context. Never invent a number, date, name, quote, funding amount, or study result. If a metric is not provided, describe the risk or the action qualitatively instead.
- Use the named company, product, model, or incident from the topic. Do not swap a provided name for a generic label like "a major exchange" or "a leading model".
- Vary the opening line across posts! Rotate between: (a) a contrarian claim ("Most teams overcomplicate X when..."), (b) a concrete trade-off ("A beats B on latency, until..."), (c) a production failure pattern, (d) a myth-buster, or (e) a direct first-person observation. Never reuse the exact same opening structure as the recent posts above.
- Never use em dashes or en dashes. Use a period, comma, or colon.
- Do not open with "I spent", "I wasted", "Here is", "Let us dive in", "In today's", "Game changer", "Unlock", or "The future of".
- Each slide makes one point. Cover headline <= 70 chars, subhead <= 120 chars.
- Slide title <= 60 chars, body <= 240 chars, takeaway <= 120 chars.
- Framework: 3 or 4 steps. Label <= 30 chars, detail <= 90 chars.
- Cover subhead states the consequence for the reader, not a generic industry observation.
- CTA headline <= 60 chars and gives one concrete action tied to this topic that the reader can do today. Do not use a generic "test your systems" or "benchmark your workflows" pitch unless the topic is about benchmarks. Keep the website field empty.
- post_text: 600 to 1000 chars. Plain text only. No markdown, no bold, no tables, no URLs, no emoji bullets. Short lines. End with ONE opinion-forcing question where readers pick a side or share what they recommend (e.g. "Which side are you picking?", "Option A or Option B in your stack?", "What do you recommend instead?"). Never ask generic "Thoughts?" or abstract homework questions. Do not mention a first comment.
- first_comment: <= 350 chars. Add ONE new engineering detail or decision rule absent from the post. No question, no URLs, no invented stats.
- alt_text: <= 180 chars, describe what the carousel shows.
- hashtags: 3 to 5 specific tags. Mix one broad tag with two or three topic-specific tags. Avoid generic tags like #Tech or #Business. Do not repeat the same three tags on every post.
"""
        system = "You are a precise LinkedIn technical editor. You write plain, specific English and you never invent facts."
        raw = self._generate_json(prompt, system)
        plan = self._normalize_carousel_plan(raw, title, pillar)
        if (
            len(plan["slides"]) < 3
            or len(plan["framework"]["steps"]) < 3
            or not plan["post_text"]
            or any(not slide["title"] or not slide["body"] for slide in plan["slides"])
            or any(not step["label"] for step in plan["framework"]["steps"])
        ):
            raise RuntimeError("Gemini returned an incomplete carousel plan")
        return plan

    def _normalize_carousel_plan(self, raw: object, title: str, pillar: str) -> dict:
        data = raw if isinstance(raw, dict) else {}
        cover_raw = data.get("cover") if isinstance(data.get("cover"), dict) else {}
        cover = {
            "kicker": _clamp_text(cover_raw.get("kicker") or pillar, 40),
            "headline": _clamp_text(cover_raw.get("headline") or title, 70),
            "subhead": _clamp_text(cover_raw.get("subhead") or "", 120),
        }

        slides = []
        for index, item in enumerate(data.get("slides") or []):
            if not isinstance(item, dict):
                continue
            slides.append(
                {
                    "kicker": _clamp_text(item.get("kicker") or f"0{index + 1} / KEY POINT", 40),
                    "title": _clamp_text(item.get("title") or "", 60),
                    "body": _clamp_text(item.get("body") or "", 240),
                    "takeaway": _clamp_text(item.get("takeaway") or "", 120),
                }
            )
            if len(slides) == 3:
                break

        framework_raw = data.get("framework") if isinstance(data.get("framework"), dict) else {}
        steps = []
        for item in framework_raw.get("steps") or []:
            if not isinstance(item, dict):
                continue
            steps.append(
                {
                    "label": _clamp_text(item.get("label") or "", 30),
                    "detail": _clamp_text(item.get("detail") or "", 90),
                }
            )
            if len(steps) == 4:
                break
        framework = {
            "kicker": _clamp_text(framework_raw.get("kicker") or "THE CHECKLIST", 40),
            "title": _clamp_text(framework_raw.get("title") or "A short checklist", 60),
            "steps": steps,
        }

        cta_raw = data.get("cta") if isinstance(data.get("cta"), dict) else {}
        cta = {
            "kicker": _clamp_text(cta_raw.get("kicker") or "ONE MORE THING", 40),
            "headline": _clamp_text(cta_raw.get("headline") or "One thing to try next.", 70),
            "subtext": _clamp_text(cta_raw.get("subtext") or "", 150),
            "website": _clamp_text(cta_raw.get("website") or "", 48),
        }

        hashtags = [str(tag).strip() for tag in (data.get("hashtags") or []) if str(tag).strip().startswith("#")]
        if len(hashtags) < 3:
            hashtags = ["#MachineLearning", "#ArtificialIntelligence", "#Engineering", "#LLM"]

        post_text = _clamp_text(data.get("post_text") or "", 2900)
        if len(post_text.strip()) < 800:
            post_text = self.generate_full_linkedin_article(
                topic=str(cover.get("headline") or "System Architecture"),
                summary=str(cover.get("subhead") or ""),
                format_type=_clamp_text(data.get("pillar") or pillar, 32)
            )

        res = {
            "pillar": _clamp_text(data.get("pillar") or pillar, 32),
            "cover": cover,
            "slides": slides,
            "framework": framework,
            "cta": cta,
            "post_text": post_text,
            "first_comment": _clamp_text(data.get("first_comment") or "", 350, strip_urls=False),
            "alt_text": _clamp_text(data.get("alt_text") or cover["headline"], 180),
            "hashtags": hashtags[:5],
        }
        if data.get("pages") and isinstance(data["pages"], list):
            res["pages"] = data["pages"]
        return res

    def generate_full_linkedin_article(
        self,
        topic: str,
        summary: str = "",
        concept_a: str = "",
        concept_b: str = "",
        format_type: str = "explainer",
        target_audience: str = "working_pro",
        visual_format: str = "animated_flow_gif"
    ) -> str:
        """
        Generates an authoritative, highly descriptive, multi-paragraph LinkedIn article
        (1,200 to 2,000 characters) with hook, intuition, mechanics, trade-offs, and discussion.
        Matches the visual format (animated flow GIF vs notebook carousel vs hero image).
        """
        audience_notes = {
            "school_kid": "Explain with crystal-clear, relatable everyday analogies so even a curious teenager grasps the intuition.",
            "college_student": "Focus on core algorithms, memory/compute mental models, and software engineering foundations.",
            "working_pro": "Focus on production software trade-offs, architecture choices, and real-world system design.",
            "staff_engineer": "Focus on distributed systems scaling, tail latency (p99), failure domains, and operational invariants.",
            "ai_curious": "Focus on frontier LLM mechanics, inference optimization, memory bandwidth, and GPU compute efficiency."
        }
        aud_note = audience_notes.get(target_audience, audience_notes["working_pro"])

        comp_context = f"\nComparing: '{concept_a}' vs '{concept_b}'" if (concept_a and concept_b) else ""

        # Visual references are banned: a weak post cannot be rescued by an
        # attachment, and the copy should stand on its own in the feed.
        visual_ref_instruction = 'Do not mention any attached image, visual, diagram, carousel, or guide. The text must stand alone.'

        hook_styles = [
            "Open with a sharp contrarian engineering or career claim (e.g. 'Most teams...', 'Stop treating...') with a clear consequence and mechanism.",
            "Open with a head-to-head trade-off ('A beats B on X, until Y breaks...') so the reader immediately sees both sides.",
            "Open with a production or hiring myth-buster that challenges the industry default and explains why.",
            "Open with a crisp first-person lesson or decision you changed your mind about ('I switched from...', 'I stopped...') without inventing fake day/week stories.",
            "Open with a direct, high-stakes scenario readers recognize immediately and explain the hidden cost.",
        ]
        chosen_hook = random.choice(hook_styles)

        career_guidance = ""
        if format_type == "career_and_learning":
            career_guidance = (
                "\nCAREER & LEARNING MODE: Help software/AI engineers practically with job search, resume/portfolio bullets, interview prep, or top free learning resources.\n"
                "- If recommending a video/talk/course, name REAL, well-known engineering resources by exact title and creator (e.g. Andrej Karpathy's 'Intro to Large Language Models', Anthropic's 'Building Effective Agents' guide, Stanford CS224N, Designing Data-Intensive Applications) so readers can search them directly — NEVER invent a YouTube URL or fake link.\n"
                "- Ask readers which approach, job board, resume fix, or learning resource they recommend so people share their own picks in the comments.\n"
            )

        prompt = f"""You are a sharp AI engineer writing on LinkedIn for other engineers. You are not a brand and not a lecturer.

Topic: "{topic}"
Summary / Context: "{summary}"{comp_context}
Audience Tier: {target_audience} ({aud_note}){career_guidance}

STRUCTURE REQUIREMENTS (1,200 to 1,900 characters total):
1. THE HOOK — {chosen_hook} The reader must be able to take a side or disagree with you.
   BANNED openers: "What is X", "Understanding the real-world mechanics of X", "Your X ... yet/but", "Every time", "Imagine", "In today's", "Game changer", "Unlock", "I spent X days/weeks", "I wasted three days".
   BANNED: invented numbers. Use NO number unless the exact value and unit appear in the Summary / Context above. If no number is supplied, describe the trade-off qualitatively. Never use "up to", ranges, or hedged statistics.
2. PLAIN-ENGLISH INTUITION:
   Explain WHAT this mechanism or career rule is and WHY it matters in simple language. Zero gatekeeping, zero buzzwords without definition.
3. UNDER-THE-HOOD EXECUTION OR PRACTICAL PLAYBOOK:
   Walk through what actually happens, step by step, and where people get stuck in production or job/interview prep.
4. THE REAL TRADE-OFFS (BOTH SIDES):
   Present the real trade-offs clearly so engineers have a reason to pick a side. Take a clear stance; do not hedge with "it depends".
5. NO VISUAL REFERENCES:
   {visual_ref_instruction}
6. OPINION-FORCING DISCUSSION QUESTION:
   End with exactly one short, low-friction question (< 100 chars) that pushes readers to pick a side or share their recommendation (e.g. "Which side are you picking?", "A or B in your stack?", "Which resource or approach do you recommend?"). Never "thoughts?", "what do you think?", "agree?", or "comment below".
7. FORMATTING RULES:
   - Short paragraphs (1 to 3 sentences) separated by double newlines.
   - Simple bullet points (- ) where appropriate.
   - NO markdown bolding with asterisks.
   - NO emoji overload. Clean, editorial, professional.
   - End with at most 3 relevant hashtags.
"""
        system_instruction = (
            "You are an AI systems engineer posting on LinkedIn. Write like a builder with a stake in being right: "
            "first person, specific mechanisms, real trade-offs, an arguable position, and zero invented facts. "
            "Output ONLY the complete article text."
        )
        try:
            text = self._generate_with_fallback(prompt, system_instruction, temperature=0.7).strip('"').strip()
            if len(text) >= 600:
                return text
        except Exception as e:
            print(f"[AIGenerator] Full article generation notice: {e}")

        # Safe fallback: first person, no invented numbers, no absolute claims,
        # substantive length for text_only, one answerable question.
        clean_topic = str(topic or "Distributed Systems Architecture").strip().rstrip("?")
        context = str(summary or "").strip() or (
            "The mechanism matters more than the label: where work is routed, "
            "what state is kept, and which failure mode appears first under load."
        )
        if format_type == "career_and_learning":
            return (
                f"Most engineers rewrite their resume or binge random tutorials instead of fixing what hiring managers and real builds actually test on {clean_topic}.\n\n"
                f"The trap is spending weeks optimizing the wrong signal. {context}\n\n"
                "Three practical moves consistently separate candidates who get callbacks from those stuck in automated rejections:\n"
                "- Lead with concrete production trade-offs: explain what broke, what constraint you hit, and why you chose one architecture over another.\n"
                "- Study high-signal engineering talks instead of surface summaries: Andrej Karpathy's LLM deep dives and Anthropic's 'Building Effective Agents' give real mental models.\n"
                "- Go beyond generic Easy Apply queues by reaching out to small engineering teams shipping in public.\n\n"
                "Between shipping one real public project and tailoring resumes for fifty roles, which one do you recommend first?\n\n"
                "#SoftwareEngineering #TechCareers #AIEngineering"
            )
        return (
            f"Most teams treat {clean_topic} as a solved default until latency, memory, and failure domains diverge fast under real traffic.\n\n"
            f"Teams pick the easy option early and pay the operational cost later. {context}\n\n"
            "When you trace the execution lifecycle end to end, three boundaries decide whether the system holds up:\n"
            "- Admission and backpressure: queues grow silently when upstream producers outpace downstream drains.\n"
            "- State ownership and invalidation: stale caches and split-brain state create subtle correctness bugs before throughput even saturates.\n"
            "- Recovery under partial failure: retries without jitter or idempotency turn a small blip into cascading latency.\n\n"
            "The cost is paid at the boundary, not in the happy path. Measure tail behaviour and memory pressure there before tuning anything else.\n\n"
            "Would you prioritize backpressure or state invalidation first in your stack?\n\n"
            "#SystemDesign #SoftwareEngineering #Architecture"
        )

    def generate_editorial_architecture_spec(
        self,
        title: str,
        summary: str = "",
        category: str = "SYSTEMS ARCHITECTURE",
        target_audience: str = "working_pro"
    ) -> dict:
        """
        Dynamically generates a 100% topic-specific architecture diagram specification
        for the 1080x1350 editorial GIF renderer.
        Never relies on hardcoded generic components or fallbacks.
        """
        clean_title = title.strip()
        prompt = f"""You are an elite Principal Systems Architect and Technical Illustrator.
Topic: "{clean_title}"
Context / Summary: "{summary}"
Category: "{category}"
Audience: "{target_audience}"

Your task is to design an authentic, highly specific technical blueprint / architecture diagram specification for this EXACT topic.
The diagram has:
1. INPUT: What raw data, signal, query, or packet enters this specific system? (e.g. for Active Noise Cancellation: 'EXT MIC ACOUSTIC WAVE'; for Bloom Filter: 'SEARCH KEY / ITEM'; for Raft Consensus: 'CLIENT WRITE COMMAND'; for GPU AllReduce: 'LOCAL GRADIENT TENSOR'; for CDC: 'DATABASE WAL EVENT').
2. ROUTER / GATEWAY: What core processing element or algorithm ingests and routes it? (e.g. for Noise Cancellation: 'DSP ADC & FIR Filter'; for Bloom Filter: 'K Independent Hash Functions'; for Raft: 'Raft Leader Log Engine'; for GPU AllReduce: 'Ring Pipeline Controller'; for CDC: 'WAL Log Reader & Parser').
3. COMPONENTS (Exactly 4 boxes): The 4 real, concrete internal components or workers for THIS SPECIFIC TOPIC (NEVER use generic names like 'Parser & Schema', 'Core Engine', 'Cache Layer', 'Storage Sink'). At least 2 should be active.
4. METRICS (Exactly 3 bars): Real-world engineering benchmarks, latency budgets, or resource consumption for this topic with concrete units (e.g. microseconds, dB attenuation, VRAM, bits/key, FLOPs, or IOPS).
5. LIFECYCLE STEPS (Exactly 4 stages): The 4 chronological stages of execution when a payload moves through this system.

Return valid JSON with this exact schema:
{{
  "title": "{clean_title}",
  "subtitle": "Short 1-line subtitle explaining the core mechanism (under 75 chars)",
  "input_label": "Specific input under 22 chars",
  "router_label": "Specific engine under 24 chars",
  "components": [
    {{"name": "Specific Component 1 (under 20 chars)", "role": "Precise role (under 28 chars)", "active": true, "score": "HOT"}},
    {{"name": "Specific Component 2 (under 20 chars)", "role": "Precise role (under 28 chars)", "active": true, "score": "ACTIVE"}},
    {{"name": "Specific Component 3 (under 20 chars)", "role": "Precise role (under 28 chars)", "active": false}},
    {{"name": "Specific Component 4 (under 20 chars)", "role": "Precise role (under 28 chars)", "active": true, "score": "SYNC"}}
  ],
  "metrics": [
    {{"label": "Specific Metric 1 (under 24 chars)", "val": "Realistic value with units (under 30 chars)", "pct": 0.85, "color": "emerald"}},
    {{"label": "Specific Metric 2 (under 24 chars)", "val": "Realistic value with units (under 30 chars)", "pct": 0.65, "color": "amber"}},
    {{"label": "Specific Metric 3 (under 24 chars)", "val": "Realistic value with units (under 30 chars)", "pct": 0.40, "color": "slate"}}
  ],
  "steps": [
    {{"num": "1", "name": "Stage 1 Name (under 24 chars)", "desc": "Concrete description of stage 1 (under 65 chars)"}},
    {{"num": "2", "name": "Stage 2 Name (under 24 chars)", "desc": "Concrete description of stage 2 (under 65 chars)"}},
    {{"num": "3", "name": "Stage 3 Name (under 24 chars)", "desc": "Concrete description of stage 3 (under 65 chars)"}},
    {{"num": "4", "name": "Stage 4 Name (under 24 chars)", "desc": "Concrete description of stage 4 (under 65 chars)"}}
  ]
}}
"""
        system = "You are an elite Systems Architect. Output strictly valid JSON conforming to the schema. Make all labels, components, and metrics 100% specific to the given topic. Never use generic placeholder names."
        try:
            data = self._generate_json(prompt, system, temperature=0.6)
            if (
                data
                and isinstance(data.get("components"), list)
                and len(data["components"]) >= 4
                and isinstance(data.get("metrics"), list)
                and len(data["metrics"]) >= 3
                and isinstance(data.get("steps"), list)
                and len(data["steps"]) >= 4
            ):
                data["title"] = clean_title
                data.setdefault("subtitle", (summary[:72] if summary else f"How {clean_title[:45]} operates end-to-end").strip())
                return data
        except Exception as e:
            print(f"[AIGenerator] Dynamic architecture spec LLM generation notice: {e}")

        return self._build_deterministic_architecture_spec(clean_title, summary)

    def _build_deterministic_architecture_spec(self, title: str, summary: str = "") -> dict:
        """Topic-aware deterministic fallback that detects domain keywords rather than emitting static placeholders."""
        tl = title.lower()
        if any(w in tl for w in ["noise", "sound", "headphone", "audio", "acoustic"]):
            return {
                "title": title,
                "subtitle": "How anti-sound phase inversion cancels acoustic waves in real time",
                "input_label": "EXT MIC ACOUSTIC",
                "router_label": "DSP Sampling & ADC",
                "components": [
                    {"name": "External Mic ADC", "role": "30µs ambient sampling", "active": True, "score": "HOT"},
                    {"name": "Adaptive FIR Filter", "role": "LMS coefficient tuning", "active": True, "score": "ACTIVE"},
                    {"name": "Feedback Sensor", "role": "In-ear error residual", "active": False},
                    {"name": "180° Inverter DAC", "role": "Anti-sound wave output", "active": True, "score": "PHASE 180°"},
                ],
                "metrics": [
                    {"label": "Algorithmic Latency", "val": "28 microseconds", "pct": 0.88, "color": "emerald"},
                    {"label": "Noise Attenuation", "val": "-28 dB at 250 Hz", "pct": 0.90, "color": "amber"},
                    {"label": "Silicon Power Draw", "val": "< 7.5 mW per earbud", "pct": 0.22, "color": "slate"},
                ],
                "steps": [
                    {"num": "1", "name": "Acoustic Capture", "desc": "External mic samples air pressure fluctuations at 96 kHz"},
                    {"num": "2", "name": "Adaptive Modeling", "desc": "LMS filter estimates transfer function and room acoustics"},
                    {"num": "3", "name": "Phase Inversion", "desc": "DSP synthesizes 180-degree inverted anti-noise signal"},
                    {"num": "4", "name": "Destructive Collision", "desc": "Speaker pushes anti-sound; waves flatten at eardrum"},
                ]
            }
        elif any(w in tl for w in ["bloom", "filter", "hash"]):
            return {
                "title": title,
                "subtitle": "Probabilistic membership testing with guaranteed zero false negatives",
                "input_label": "SEARCH KEY / ITEM",
                "router_label": "K Independent Hash Vector",
                "components": [
                    {"name": "Murmur3 Hashers", "role": "Computes k bit positions", "active": True, "score": "HOT"},
                    {"name": "Shared Bit Array", "role": "In-memory atomic bit probe", "active": True, "score": "ACTIVE"},
                    {"name": "Early-Exit Detector", "role": "Instant false if any bit 0", "active": True, "score": "FAST-PATH"},
                    {"name": "Disk / Storage DB", "role": "Verify bounded false positive", "active": False},
                ],
                "metrics": [
                    {"label": "Query Latency (p99)", "val": "< 120 nanoseconds", "pct": 0.95, "color": "emerald"},
                    {"label": "Space Efficiency", "val": "9.6 bits per stored key", "pct": 0.35, "color": "slate"},
                    {"label": "False Positive Rate", "val": "Bounded strictly at 1.0%", "pct": 0.15, "color": "amber"},
                ],
                "steps": [
                    {"num": "1", "name": "Key Ingestion", "desc": "Receives lookup key and feeds into k independent hash seeds"},
                    {"num": "2", "name": "Bit Index Mapping", "desc": "Computes array indices via modulo bit-array size m"},
                    {"num": "3", "name": "Atomic Bit Probe", "desc": "Tests if all mapped bit positions contain 1s"},
                    {"num": "4", "name": "Verdict Resolution", "desc": "Returns DEFINITELY NO or PROBABLY YES to caller"},
                ]
            }
        elif any(w in tl for w in ["allreduce", "ring", "distributed", "gpu", "training"]):
            return {
                "title": title,
                "subtitle": "Bandwidth-optimal gradient synchronization across GPU clusters",
                "input_label": "LOCAL GRADIENT TENSOR",
                "router_label": "Ring Topology Dispatcher",
                "components": [
                    {"name": "Rank Ingestion Ring", "role": "Peer-to-peer tensor buffer", "active": True, "score": "HOT"},
                    {"name": "Scatter-Reduce Stage", "role": "Accumulates partial chunks", "active": True, "score": "ACTIVE"},
                    {"name": "All-Gather Stage", "role": "Broadcasts reduced values", "active": True, "score": "SYNC"},
                    {"name": "Optimizer Step", "role": "Weight update commit", "active": False},
                ],
                "metrics": [
                    {"label": "Inter-GPU Bandwidth", "val": "900 GB/s via NVLink fabric", "pct": 0.95, "color": "emerald"},
                    {"label": "Ring Network Overhead", "val": "2*(N-1)/N chunks transferred", "pct": 0.30, "color": "slate"},
                    {"label": "Sync Jitter Tolerance", "val": "< 45 microseconds", "pct": 0.80, "color": "amber"},
                ],
                "steps": [
                    {"num": "1", "name": "Tensor Partitioning", "desc": "Splits local gradient tensor into N equal-sized chunks"},
                    {"num": "2", "name": "Scatter-Reduce Phase", "desc": "Sends chunk i to neighbor; accumulates with incoming chunk"},
                    {"num": "3", "name": "All-Gather Phase", "desc": "Circulates fully reduced chunks around the logical ring"},
                    {"num": "4", "name": "Weights Update", "desc": "All GPUs now hold complete reduced gradients for optimizer"},
                ]
            }
        elif any(w in tl for w in ["cdc", "change data", "wal", "debezium", "kafka"]):
            return {
                "title": title,
                "subtitle": "Eliminating dual-write anomalies via transaction log mining",
                "input_label": "DB WRITE COMMIT",
                "router_label": "WAL Engine & Decoder",
                "components": [
                    {"name": "Postgres WAL Log", "role": "Append-only source of truth", "active": True, "score": "SOURCE"},
                    {"name": "Debezium Reader", "role": "Non-blocking log tailing", "active": True, "score": "ACTIVE"},
                    {"name": "Schema Registry", "role": "Avro schema compatibility", "active": False},
                    {"name": "Kafka Event Bus", "role": "Durable ordered consumer log", "active": True, "score": "STREAM"},
                ],
                "metrics": [
                    {"label": "Replication Lag", "val": "< 50 milliseconds", "pct": 0.92, "color": "emerald"},
                    {"label": "Primary DB Overhead", "val": "< 2% CPU footprint", "pct": 0.18, "color": "slate"},
                    {"label": "Data Consistency", "val": "Exactly-once via log sequence", "pct": 0.99, "color": "amber"},
                ],
                "steps": [
                    {"num": "1", "name": "Transaction Commit", "desc": "Primary database writes row modification directly to WAL"},
                    {"num": "2", "name": "Logical Decoding", "desc": "CDC engine intercepts binary stream without query overhead"},
                    {"num": "3", "name": "Event Serialization", "desc": "Transforms binary delta into structured domain event"},
                    {"num": "4", "name": "Downstream Fan-out", "desc": "Pushes to event bus for real-time caches, search, and data lakes"},
                ]
            }
        elif any(w in tl for w in ["context", "kv cache", "llm", "attention", "transformer"]):
            return {
                "title": title,
                "subtitle": "Sliding attention windows and memory complexity in frontier LLMs",
                "input_label": "PROMPT TOKEN STREAM",
                "router_label": "KV Cache Dispatcher",
                "components": [
                    {"name": "FlashAttention V3", "role": "IO-aware tiled attention", "active": True, "score": "HOT"},
                    {"name": "PagedKV Ring Buffer", "role": "Non-contiguous VRAM cache", "active": True, "score": "ACTIVE"},
                    {"name": "Sliding Window Mask", "role": "Truncates distant history", "active": True, "score": "BOUNDED"},
                    {"name": "Disk Offload Pool", "role": "Standby context paging", "active": False},
                ],
                "metrics": [
                    {"label": "KV Cache Footprint", "val": "~1.2 GB per 10k tokens", "pct": 0.75, "color": "amber"},
                    {"label": "Time to First Token", "val": "< 45ms prefill latency", "pct": 0.90, "color": "emerald"},
                    {"label": "Memory Bandwidth", "val": "1.8 TB/s HBM throughput", "pct": 0.95, "color": "slate"},
                ],
                "steps": [
                    {"num": "1", "name": "Prefill Phase", "desc": "Parallel matrix multiplication across all input prompt tokens"},
                    {"num": "2", "name": "KV Tensor Allocation", "desc": "Allocates Key and Value vectors into PagedAttention chunks"},
                    {"num": "3", "name": "Decode Autoregression", "desc": "Generates one token per step using cached KV states"},
                    {"num": "4", "name": "Cache Eviction", "desc": "Prunes expired context tokens beyond attention horizon"},
                ]
            }
        else:
            return {
                "title": title,
                "subtitle": (summary[:72] if summary else f"How {title[:45]} operates under the hood").strip(),
                "input_label": "PAYLOAD DISPATCH",
                "router_label": "Pipeline Gateway",
                "components": [
                    {"name": f"{title[:14]} Ingest", "role": "Enforces state boundaries", "active": True, "score": "ACTIVE"},
                    {"name": "Core Engine Worker", "role": "Executes domain transition", "active": True, "score": "HOT"},
                    {"name": "Auxiliary Index", "role": "Secondary lookup table", "active": False},
                    {"name": "Result Synthesizer", "role": "Serializes response payload", "active": True, "score": "OUT"},
                ],
                "metrics": [
                    {"label": "Pipeline Throughput", "val": "Optimized execution path", "pct": 0.85, "color": "emerald"},
                    {"label": "Resource Overhead", "val": "Strict bounded memory pool", "pct": 0.35, "color": "slate"},
                    {"label": "Tail Latency (p99)", "val": "Sub-millisecond guarantees", "pct": 0.70, "color": "amber"},
                ],
                "steps": [
                    {"num": "1", "name": "Payload Ingestion", "desc": f"Ingests and verifies boundaries for {title[:28]}"},
                    {"num": "2", "name": "State Evaluation", "desc": "Evaluates invariants and selects active processing worker"},
                    {"num": "3", "name": "Execution & Compute", "desc": "Worker processes payload while standby units conserve resources"},
                    {"num": "4", "name": "Downstream Commit", "desc": "Synthesizes final state and streams result with minimal overhead"},
                ]
            }


    def generate_ai_series_lesson(self, day: int, topic: str, level: str, chapter: str, include_link: bool = False) -> str:
        """Generates an authoritative, mobile-first daily lesson for the 'AI Explained: Zero to Advanced' 90-day master curriculum."""
        prompt = f"""
Series: AI Explained: Zero to Advanced (90 Days. 90 Concepts. One AI Journey)
Current Day: Day {day:02d} / 90
Level: {level}
Chapter: {chapter}
Topic: "{topic}"

Role & Persona:
You are an elite AI Researcher and Technical Educator crafting a definitive daily lesson on LinkedIn.
Audience: Developers, QA automation engineers, students, and tech enthusiasts.

CRITICAL PEDAGOGY RULES:
1. GO SLOW & EXPLAIN ONLY THIS ONE TOPIC. Do not jump ahead or explain future concepts.
2. Assume the reader is sharp but new to this specific topic. Zero hand-waving, zero jargon without immediate definition.
3. Keep line width under 32 characters for any diagram so it NEVER wraps on mobile phones.

Structure Required:
A. SERIES HEADER & HOOK:
   🎓 [AI Explained: Zero to Advanced — Day {day:02d}/90]
   A 2-line curiosity hook that stops the scroll.

B. THE CORE INTUITION (Plain English & Simple Analogy):
   Explain WHAT this is and WHY it exists in simple terms before any math or technical jargon.

C. HOW IT WORKS (Mobile Card / Vertical Breakdown):
   Use a clean vertical ASCII card (under 30 chars wide) or step-by-step breakdown (downward arrows ▼ only).

D. REAL-WORLD SOFTWARE & ENGINEERING APPLICATION:
   Connect it directly to real software development, automation, or modern machine learning.

E. 3 KEY TAKEAWAYS:
   3 concise bullet points with bold sub-headers.

F. KNOWLEDGE CHECK & DISCUSSION:
   One thought-provoking question for comments to drive discussion.

G. CONTINUITY & RETENTION:
   - "📌 Hit 'Save' so you don't lose Day {day:02d} for your revision."
   - "🔔 Follow {config.CREATOR_NAME} for the full 90-day journey."
   - "💬 Comment \"AI90\" below to receive the complete 90-day curriculum roadmap sheet."

H. HASHTAGS:
   4-5 relevant hashtags (e.g. #ArtificialIntelligence #MachineLearning #AIEngineering #Coding #TechEducation).

Rules:
- 100% natural, authoritative, conversational engineer tone.
- Output ONLY the raw post text.
"""
        text = self._generate_with_fallback(
            prompt,
            "You are an elite computer science educator crafting the definitive daily AI curriculum on LinkedIn.",
            temperature=0.75
        ).strip('"').strip()
        cleaned_text = clean_linkedin_formatting(text)
        return append_hashtags(cleaned_text, ["#ArtificialIntelligence", "#MachineLearning", "#AIEngineering", "#Coding", "#TechEducation"], max_len=2950)

    def generate_linkedin_comment_reply(self, post_text: str, commenter_name: str, comment_text: str) -> str:
        """
        Generates a courteous, authoritative, and professional B2B engineering reply
        to a comment on our own LinkedIn posts.
        """
        prompt = f"""
Our LinkedIn Post Context:
"{post_text[:350]}..."

Commenter: {commenter_name}
Comment: "{comment_text}"

You are {config.CREATOR_NAME}, an AI engineer who writes about systems and evaluation.
Write a professional, warm, and technically sharp reply to this comment.
Guidelines:
- Tone: High-caliber B2B engineering professional, courteous, collegial, and insightful.
- If they asked for a PDF or cheatsheet, tell them you appreciate their interest and will share the key points in the thread.
- If they asked a technical or skeptical question, provide a concise, respectful engineering clarification with practical nuance.
- If they simply gave praise or agreement, acknowledge them politely with a brief thought-provoking follow-up question or gratitude.
- Length: 1-3 sentences. Never use generic bot phrases ("Thanks for reaching out!", "Great post!").
- Address them by their first name naturally if available.
- Output ONLY the reply text.
"""
        system_p = "You are a senior AI systems founder on LinkedIn. You write courteous, polished, and technically authoritative B2B responses."
        res = self._generate_with_fallback(prompt, system_p, temperature=0.7)
        return res.strip('"').strip()

    def generate_linkedin_peer_comment(self, post_author: str, post_text: str) -> str:
        """
        Generates a high-signal, professional thought-leadership comment on an external industry leader's LinkedIn post.
        """
        prompt = f"""
LinkedIn Post by {post_author}:
"{post_text[:600]}..."

You are {config.CREATOR_NAME}, an AI engineer and systems builder.
Write a thoughtful, high-value comment adding technical depth to this discussion.
Guidelines:
- Tone: Professional, collegial, thought-provoking, and constructive.
- Add a concrete perspective or observation relating to real-world latency, inference economics, evaluation benchmarks, or production reliability.
- Be genuinely supportive of their insight while adding a distinct value-add angle or question.
- Length: 2-4 sentences. Never pitch a product or include links.
- Output ONLY the comment text.
"""
        system_p = "You are a recognized AI systems engineer engaging thoughtfully on LinkedIn. Never sound promotional; always add technical substance."
        res = self._generate_with_fallback(prompt, system_p, temperature=0.75)
        return res.strip('"').strip()

    def generate_linkedin_congrats_comment(self, post_author: str, post_text: str) -> str:
        """
        Generates a warm, specific congratulation comment for a LinkedIn milestone
        (new role, promotion, launch, funding, certification, graduation, award).
        """
        prompt = f"""
LinkedIn Post by {post_author}:
"{post_text[:600]}..."

You are {config.CREATOR_NAME}, an AI engineer and systems builder.
Write a genuine, warm congratulation comment for this milestone.
Guidelines:
- Acknowledge the specific achievement mentioned (role, launch, funding, award, certification, graduation).
- Tone: Sincere, professional, and human. No corporate cliches ("Congrats on the well-deserved success!!!") and no over-the-top hype.
- Add one short, thoughtful sentence connecting it to their craft, growth, or the impact they will create.
- Optionally end with a light forward-looking line or question, but do not pitch or share links.
- Length: 2-3 sentences. Output ONLY the comment text.
"""
        system_p = "You are a respected AI systems founder who writes warm, specific, and credible LinkedIn congratulations."
        res = self._generate_with_fallback(prompt, system_p, temperature=0.7)
        return res.strip('"').strip()

    def generate_first_comment_value_drop(self, post_topic: str, post_text: str) -> str:
        """
        Generates an algorithmic high-engagement 'first-comment' value drop
        (clean takeaway, actionable code tip, or open question).
        """
        prompt = f"""
Post Topic: "{post_topic}"
Post Content:
"{post_text[:400]}..."

You are {config.CREATOR_NAME}, an AI engineer sharing a practical follow-up.
Generate a high-value 'first comment' to be posted directly under this LinkedIn post.

Guidelines:
- Goal: Spark meaningful technical discussion in the comments.
- Structure:
  1. A sharp 1-2 sentence engineering takeaway or implementation tip.
  2. One concrete implementation detail the post did not have room for.
- Keep it under 60-80 words. Professional, collegial, and high signal.
- No URLs, no product pitch, no brand names.
- Output ONLY the comment text.
"""
        system_p = "You are a senior AI systems engineer writing an insightful first-comment resource drop on LinkedIn."
        res = self._generate_with_fallback(prompt, system_p, temperature=0.7)
        return res.strip('"').strip()

    def generate_debate_comprehension(self, topic: str, context: str) -> str:
        """Analyzes an ongoing heated debate (political, religious, cultural, tech) and generates a savage contrarian take."""
        prompt = f"""
Debate / Controversial Topic: "{topic}"
Context & Ongoing Arguments: "{context}"

Task:
Analyze the opposing sides of this debate, pinpoint the hypocrisy, absurdity, or unspoken truth, and craft a devastatingly funny, sarcastic, or contrarian hot take.

Rules:
- Be unapologetically unfiltered, funny, and provocative.
- Call out both extremes if applicable, or expose the core absurdity of human behavior.
- Under 270 characters (strict X limit).
- Absolutely NO corporate PR speak, NO disclaimers, NO fence-sitting.
- Output ONLY the tweet text.
"""
        text = self._generate_with_fallback(prompt, X_UNHINGED_SYSTEM_PROMPT, temperature=0.95).strip('"').strip()
        import re
        clean = re.sub(r'https?://\S+', '', text).strip()
        return clean

    def generate_audience_reply(self, mention_author: str, mention_text: str, our_post_context: str = "") -> str:
        """Replies intelligently and wittily to incoming mentions/comments from our audience."""
        prompt = f"""
Our Original Tweet / Context: "{our_post_context[:200]}"
User @{mention_author} replied:
"{mention_text}"

Task:
Reply to @{mention_author}. Keep the conversation alive with sharp wit, sarcasm, playful banter, or agreement with an extra layer of humor.

Rules:
- Tone: Extremely sharp, funny, sarcastic creator who loves debating and roasting.
- 1-2 punchy sentences (under 240 chars).
- Do NOT include their @handle or quotes.
- Output ONLY the reply text.
"""
        text = self._generate_with_fallback(prompt, X_UNHINGED_SYSTEM_PROMPT, temperature=0.92).strip('"').strip()
        return text

    def select_linkedin_content_format(self, topic: str, summary: str = "") -> str:
        """Intelligently determines the ideal content format based on topic properties."""
        return select_linkedin_content_format(topic, summary)

    def validate_educational_plan(self, plan: dict) -> Tuple[bool, str]:
        """Validates that a generated carousel plan meets high information density standards."""
        return validate_educational_plan(plan)

    def generate_educational_notes_plan(self, topic: Any, context: str = "", category: str = "SYSTEMS ARCHITECTURE") -> dict:
        """Generates an authentic, in-depth 6-7 page handwritten engineering study notes plan with diagrams, mechanics, and pitfalls."""
        if isinstance(topic, dict):
            item = topic
            topic = str(item.get("title") or item.get("topic") or "").strip()
            context = str(item.get("summary") or item.get("golden_rule") or context).strip()
            category = str(item.get("category") or item.get("pillar") or category).strip()

        prompt = f"""You are a Principal Systems Architect and Distinguished Educator writing authentic, deeply detailed 6-7 page handwritten engineering study notes for LinkedIn.
Topic: "{topic}"
Context: "{context}"
Category: "{category}"

Produce an authoritative, comprehensive study note package that looks and reads like high-signal notes taken by a senior engineer or professor.
Avoid high-level generic bullet points. Provide real explanations, technical mechanisms, memory/runtime interactions, diagrams, and failure modes.
For AI retrieval systems like RAG, avoid absolute claims of 'deterministic factual grounding' or eliminating all errors; accurately explain that retrieval improves contextual grounding, source traceability, and hallucination mitigation, while remaining probabilistic and bounded by retrieval recall and model comprehension.

Return ONLY valid JSON with this exact schema:
{{
  "pillar": "EXPLAINER",
  "cover": {{
    "kicker": "{category}",
    "headline": "{topic}",
    "subhead": "In-depth engineering study notes on core mechanisms, state boundaries, and production reality.",
    "objectives": [
      "Understand foundational architecture & terminology",
      "Trace under-the-hood execution flow & memory model",
      "Identify critical production latency bottlenecks & failure modes"
    ]
  }},
  "pages": [
    {{
      "type": "cover",
      "kicker": "{category}",
      "headline": "{topic}",
      "subhead": "Comprehensive engineering field guide covering architectural mechanics, runtime execution, and production boundaries.",
      "learning_objectives": [
        "Core primitives & memory representation",
        "Step-by-step transaction / lifecycle mechanics",
        "Production tradeoffs, latency cliffs & antipatterns"
      ]
    }},
    {{
      "type": "concept",
      "kicker": "01 / FOUNDATIONS",
      "title": "Core Architecture & Definitions",
      "body": "Explain fundamental mechanics in 2-3 substantive paragraphs with high technical density.",
      "callout": "Crucial architectural distinction or invariant that engineers often miss.",
      "annotation": "Teacher note: Keep memory footprint in mind during high-concurrency spikes."
    }},
    {{
      "type": "diagram",
      "kicker": "02 / EXECUTION PIPELINE",
      "title": "Runtime Flow & Mechanics",
      "subtitle": "How requests transition across subsystem boundaries",
      "stages": [
        {{"name": "Stage 1", "desc": "Ingestion / Parse"}},
        {{"name": "Stage 2", "desc": "Validation / Index"}},
        {{"name": "Stage 3", "desc": "State Mutation"}},
        {{"name": "Stage 4", "desc": "Commit & Ack"}}
      ],
      "annotation": "End-to-end latency budget is dominated by serialization and disk flush."
    }},
    {{
      "type": "code",
      "kicker": "03 / IMPLEMENTATION",
      "title": "Minimal Reference Pattern",
      "subtitle": "Idiomatic production pattern illustrating correct invariants",
      "language": "python",
      "code": "# Production implementation pattern\nwith state_lock():\n    buffer.write(record)\n    flush_to_storage()",
      "annotation": "Notice explicit boundary validation before memory allocation."
    }},
    {{
      "type": "pitfalls",
      "kicker": "04 / PRODUCTION REALITY",
      "title": "Common Antipatterns & Traps",
      "traps": [
        {{"trap": "Premature buffering without backpressure", "impact": "OOM under traffic surges", "prevention": "Implement bounded channel queues with active load shedding"}},
        {{"trap": "Unindexed lookup in hot path", "impact": "High CPU lock contention", "prevention": "Maintain concurrent hash maps with generational pruning"}}
      ]
    }},
    {{
      "type": "cta",
      "kicker": "05 / REVISION CHECKLIST",
      "title": "Key Engineering Takeaways",
      "golden_rule": "Design for failure domains first; optimize latency second.",
      "checklist": [
        "Audit boundary timeouts across RPC calls",
        "Verify queue depth limits in production telemetry",
        "Benchmark tail latency (p99) against synthetic load"
      ],
      "discussion_prompt": "What unexpected failure mode have you hit when scaling this in production?"
    }}
  ],
  "post_text": "In-depth technical breakdown of {topic} for engineers and architects...\n\nDetailed 6-page field notes attached.\n\n#SoftwareEngineering #SystemDesign #Programming #DevOps #Architecture",
  "first_comment": "One detail the post skips: the failure mode shows up at the boundary, not in the happy path. Test the boundary first.",
  "hashtags": ["#SoftwareEngineering", "#SystemDesign", "#ComputerScience", "#Programming"]
}}
"""
        system_prompt = (
            "You are a Distinguished Systems Architect and Computer Science Professor writing in-depth handwritten engineering field notes. "
            "Return valid JSON only. Never use generic fluff or placeholder text. Ensure explanations are technically substantive."
        )

        try:
            data = self._generate_json(prompt, system_prompt, temperature=0.6)
            if data and data.get("pages") and len(data["pages"]) >= 4:
                return self._normalize_carousel_plan(data, topic, category)
        except Exception as e:
            print(f"[AIGenerator] Educational notes LLM generation notice: {e}. Building deterministic study notes plan...")

        # Deterministic rich fallback plan
        fallback_plan = {
            "pillar": "EXPLAINER",
            "cover": {
                "kicker": category,
                "headline": topic,
                "subhead": "In-depth engineering study notes on core mechanisms, state boundaries, and production reality.",
                "objectives": [
                    "Understand foundational architecture & terminology",
                    "Trace under-the-hood execution flow & memory model",
                    "Identify critical production latency bottlenecks & failure modes"
                ]
            },
            "pages": [
                {
                    "type": "cover",
                    "kicker": category,
                    "headline": topic,
                    "subhead": f"Comprehensive engineering field guide covering architectural mechanics, runtime execution, and production boundaries for {topic}.",
                    "learning_objectives": [
                        "Core primitives & memory representation",
                        "Step-by-step transaction / lifecycle mechanics",
                        "Production tradeoffs, latency cliffs & antipatterns"
                    ]
                },
                {
                    "type": "concept",
                    "kicker": "01 / FOUNDATIONS",
                    "title": "Core Architecture & Definitions",
                    "body": (
                        f"{topic} forms a foundational component of modern production infrastructure. "
                        f"At its core, {context or 'it provides robust state management, deterministic ordering, and predictable resource bounds'}. "
                        "When designing around these constraints, engineers must balance access latency, consistency semantics, and fault tolerance across distributed boundaries."
                    ),
                    "callout": "Architectural Invariant: Retrieved context provides grounding and provenance to mitigate hallucinations, but model synthesis remains probabilistic and bounded by chunk fidelity.",
                    "annotation": "Teacher note: Keep cache hit rates and memory footprint in mind during high-concurrency spikes."
                },
                {
                    "type": "diagram",
                    "kicker": "02 / EXECUTION PIPELINE",
                    "title": "Runtime Flow & Mechanics",
                    "subtitle": "How requests transition across subsystem boundaries",
                    "stages": [
                        {"name": "Stage 1", "desc": "Ingestion / Client Request"},
                        {"name": "Stage 2", "desc": "Validation & Buffer Index"},
                        {"name": "Stage 3", "desc": "State Mutation & Lock"},
                        {"name": "Stage 4", "desc": "Flush Commit & Ack"}
                    ],
                    "annotation": "End-to-end latency budget is dominated by serialization and disk flush."
                },
                {
                    "type": "code",
                    "kicker": "03 / IMPLEMENTATION",
                    "title": "Reference Architecture Pattern",
                    "subtitle": "Idiomatic production pattern illustrating correct invariants",
                    "language": "python",
                    "code": f"# Idiomatic pattern for {topic}\ndef execute_operation(record, session):\n    with session.transaction():\n        session.validate(record)\n        return session.commit(record)",
                    "annotation": "Notice explicit boundary validation before memory allocation."
                },
                {
                    "type": "pitfalls",
                    "kicker": "04 / PRODUCTION REALITY",
                    "title": "Common Antipatterns & Traps",
                    "traps": [
                        {"trap": "Unbounded memory buffer growth", "impact": "OOM cascade during downstream latency spikes", "prevention": "Enforce strict bounded ring buffers with explicit load shedding"},
                        {"trap": "Silent timeout masking", "impact": "Leaked locks and cascading thread pool exhaustion", "prevention": "Use context deadlines and propagate cancellation tokens throughout"}
                    ]
                },
                {
                    "type": "cta",
                    "kicker": "05 / REVISION CHECKLIST",
                    "title": "Key Engineering Takeaways",
                    "golden_rule": f"Master the state transitions of {topic} before scaling traffic.",
                    "checklist": [
                        "Audit boundary timeouts across all RPC and storage calls",
                        "Verify queue depth limits in production telemetry",
                        "Benchmark tail latency (p99) against synthetic load spikes"
                    ],
                    "discussion_prompt": "What unexpected failure mode have you encountered when scaling this in production?"
                }
            ],
            "post_text": (
                f"I kept hitting latency and memory bottlenecks with {topic} because most teams optimize the happy path instead of the boundary.\n\n"
                f"In production, {context or 'state boundaries and backpressure decide whether throughput holds or stalls under load.'}\n\n"
                "I broke down the core mechanics in the field notes below:\n"
                "• Foundational Architecture & Invariants\n"
                "• Step-by-Step Runtime Execution Flow\n"
                "• Implementation Reference Pattern\n"
                "• Production Traps & Latency Pitfalls\n"
                "• Revision Checklist for System Designers\n\n"
                "Which side matches how your team runs this in production?\n\n"
                "#SoftwareEngineering #SystemDesign #ComputerScience #Programming #DevOps"
            ),
            "first_comment": "One detail the post skips: the failure mode shows up at the boundary, not in the happy path. Test the boundary first.",
            "hashtags": ["#SoftwareEngineering", "#SystemDesign", "#ComputerScience", "#Programming", "#Architecture"]
        }
        return self._normalize_carousel_plan(fallback_plan, topic, category)

    def generate_comparison_plan(self, topic: Any, summary: str = "", concept_a: str = "", concept_b: str = "") -> dict:
        """Generates an intelligent 6-page architectural versus/comparison carousel plan with side-by-side matrices."""
        if isinstance(topic, dict):
            item = topic
            topic = str(item.get("title") or item.get("topic") or "").strip()
            summary = str(item.get("summary") or item.get("golden_rule") or summary).strip()

        name_a = concept_a or "Approach A"
        name_b = concept_b or "Approach B"
        if not concept_a or not concept_b:
            if " vs. " in topic:
                parts = topic.split(" vs. ", 1)
                name_a, name_b = parts[0].strip(), parts[1].strip()
            elif " vs " in topic:
                parts = topic.split(" vs ", 1)
                name_a, name_b = parts[0].strip(), parts[1].strip()
            elif " versus " in topic.lower():
                parts = topic.lower().split(" versus ", 1)
                name_a, name_b = parts[0].strip(), parts[1].strip()

        prompt = f"""You are a Principal Software Architect writing an authoritative 6-page comparison carousel for LinkedIn.
Topic: "{topic}"
Option A: "{name_a}"
Option B: "{name_b}"
Context: "{summary}"

Produce an in-depth comparison note that helps senior engineers and architects make the right technical decision.
Explain what each concept means, why both exist, how each works internally, important trade-offs (performance, memory, scalability, cost), and concrete selection rules.
DO NOT declare an arbitrary winner—explain when to choose each.

Return ONLY valid JSON matching this schema:
{{
  "pillar": "DIFFERENCE",
  "cover": {{
    "kicker": "ARCHITECTURAL COMPARISON",
    "headline": "{topic}",
    "subhead": "A side-by-side engineering evaluation of trade-offs, internal mechanics, and decision criteria.",
    "objectives": [
      "Deconstruct internal mechanics of {name_a} vs {name_b}",
      "Compare throughput, memory, and operational complexity",
      "Actionable heuristics for production system selection"
    ]
  }},
  "pages": [
    {{
      "type": "cover",
      "kicker": "ARCHITECTURAL COMPARISON",
      "headline": "{topic}",
      "subhead": "A side-by-side engineering evaluation of trade-offs, internal mechanics, and decision criteria.",
      "learning_objectives": [
        "Deconstruct internal mechanics of {name_a} vs {name_b}",
        "Compare throughput, memory, and operational complexity",
        "Actionable heuristics for production system selection"
      ]
    }},
    {{
      "type": "concept",
      "kicker": "01 / CORE PHILOSOPHY",
      "title": "Foundations & Architectural Intent",
      "body": "Explain why both {name_a} and {name_b} exist. What fundamental engineering problem was each created to solve? Contrast their core paradigms in 2-3 detailed paragraphs.",
      "callout": "Key distinction: How each approach handles state and consistency.",
      "annotation": "Architect note: Choosing the wrong paradigm leads to heavy operational friction."
    }},
    {{
      "type": "comparison",
      "kicker": "02 / TRADE-OFF MATRIX",
      "title": "Side-by-Side Architectural Evaluation",
      "item_a": "{name_a}",
      "item_b": "{name_b}",
      "criteria": [
        {{"criterion": "Data Model", "item_a": "Streaming partitions / log offset", "item_b": "Discrete message queues / exchanges"}},
        {{"criterion": "Throughput", "item_a": "Millions msg/sec (sequential I/O)", "item_b": "Tens of thousands msg/sec (random I/O)"}},
        {{"criterion": "Ordering", "item_a": "Strict per-partition ordering", "item_b": "Best-effort queue ordering"}},
        {{"criterion": "Replayability", "item_a": "Persistent replay via consumer offset", "item_b": "Transient; deleted upon acknowledgment"}}
      ],
      "annotation": "Throughput comes at the cost of partition rebalancing overhead."
    }},
    {{
      "type": "code",
      "kicker": "03 / CODE PATTERNS",
      "title": "Consumer Implementation Patterns",
      "subtitle": "How client ergonomics differ in production code",
      "language": "python",
      "code": "# Option A ({name_a}) vs Option B ({name_b})\n# A: Pull model with consumer groups\nfor msg in consumer.poll(timeout=1.0):\n    process(msg)\n    consumer.commit()\n\n# B: Push model with callback listener\nchannel.basic_consume(queue='jobs', on_message_callback=handle)",
      "annotation": "Pull models provide superior backpressure; push models minimize consumer latency."
    }},
    {{
      "type": "pitfalls",
      "kicker": "04 / PRODUCTION MISTAKES",
      "title": "Common Pitfalls & Failure Modes",
      "traps": [
        {{"trap": "Misjudging scaling bounds", "impact": "Unexpected partition rebalance storms or broker OOM", "prevention": "Pre-provision partition counts based on peak consumer thread capacity"}},
        {{"trap": "Overcomplicating the simple path", "impact": "Excessive operational overhead for small workloads", "prevention": "Start with standard queues until audit log replay becomes a strict requirement"}}
      ]
    }},
    {{
      "type": "cta",
      "kicker": "05 / DECISION MATRIX",
      "title": "Golden Rules: When to Choose Which",
      "golden_rule": "Choose {name_a} for replayable event streaming and analytics; choose {name_b} for complex routing and task queues.",
      "checklist": [
        "Audit data retention requirements (ephemeral vs persistent)",
        "Estimate peak throughput and consumer concurrency limits",
        "Assess operational familiarity within your team"
      ],
      "discussion_prompt": "Which one do you rely on more in your current production stack?"
    }}
  ],
  "post_text": "{topic}: The Ultimate Engineering Comparison Guide\n\nBoth {name_a} and {name_b} are exceptional, but they were built for fundamentally different workloads...\n\nDetailed 6-page architectural matrix attached.\n\n#SystemDesign #SoftwareEngineering #Architecture #DevOps #Programming",
  "first_comment": "One detail the post skips: the failure mode shows up at the boundary, not in the happy path. Test the boundary first.",
  "hashtags": ["#SoftwareEngineering", "#SystemDesign", "#Architecture", "#DevOps"]
}}
"""
        system_prompt = (
            "You are a Distinguished Software Architect and Systems Design Educator. "
            "Return valid JSON only matching the schema exactly. Provide deep, technically nuanced comparisons."
        )

        try:
            data = self._generate_json(prompt, system_prompt, temperature=0.6)
            if data and data.get("pages") and len(data["pages"]) >= 4:
                return self._normalize_carousel_plan(data, topic, "DIFFERENCE")
        except Exception as e:
            print(f"[AIGenerator] Comparison plan LLM generation notice: {e}. Building deterministic comparison plan...")

        # Deterministic rich fallback plan
        fallback_plan = {
            "pillar": "DIFFERENCE",
            "cover": {
                "kicker": "ARCHITECTURAL COMPARISON",
                "headline": topic,
                "subhead": f"A side-by-side engineering evaluation of trade-offs, internal mechanics, and decision criteria for {name_a} vs {name_b}.",
                "objectives": [
                    f"Deconstruct internal mechanics of {name_a} vs {name_b}",
                    "Compare throughput, memory, and operational complexity",
                    "Actionable heuristics for production system selection"
                ]
            },
            "pages": [
                {
                    "type": "cover",
                    "kicker": "ARCHITECTURAL COMPARISON",
                    "headline": topic,
                    "subhead": f"A side-by-side engineering evaluation of trade-offs, internal mechanics, and decision criteria for {name_a} vs {name_b}.",
                    "learning_objectives": [
                        f"Deconstruct internal mechanics of {name_a} vs {name_b}",
                        "Compare throughput, memory, and operational complexity",
                        "Actionable heuristics for production system selection"
                    ]
                },
                {
                    "type": "concept",
                    "kicker": "01 / CORE PHILOSOPHY",
                    "title": "Foundations & Architectural Intent",
                    "body": (
                        f"Engineers frequently debate {name_a} versus {name_b}, but they solve fundamentally different architectural problems. "
                        f"{name_a} was engineered around sequential access, high-throughput batching, and append-only state retention. "
                        f"Conversely, {name_b} prioritizes dynamic message routing, discrete queue isolation, and immediate acknowledgment upon delivery."
                    ),
                    "callout": f"Fundamental Differentiator: {name_a} treats data as an immutable historical log, while {name_b} treats data as transient tasks.",
                    "annotation": "Architect note: Choosing the wrong paradigm leads to heavy operational friction."
                },
                {
                    "type": "comparison",
                    "kicker": "02 / TRADE-OFF MATRIX",
                    "title": "Side-by-Side Architectural Evaluation",
                    "item_a": name_a,
                    "item_b": name_b,
                    "criteria": [
                        {"criterion": "Primary Abstraction", "item_a": "Partitioned commit log", "item_b": "Routing exchange and queues"},
                        {"criterion": "Throughput Scaling", "item_a": "Millions/sec via sequential I/O", "item_b": "Tens of thousands/sec per node"},
                        {"criterion": "Message Retention", "item_a": "Configurable (days/weeks/months)", "item_b": "Deleted immediately after ACK"},
                        {"criterion": "Consumer Pattern", "item_a": "Pull model with partition offsets", "item_b": "Push/Pull with broker ACK tracking"}
                    ],
                    "annotation": "High throughput comes with the cost of client-side offset and partition management."
                },
                {
                    "type": "code",
                    "kicker": "03 / CODE PATTERNS",
                    "title": "Consumer Implementation Patterns",
                    "subtitle": "How client ergonomics differ in production code",
                    "language": "python",
                    "code": f"# Pattern comparison: {name_a} vs {name_b}\n# {name_a}: Offset-based consumer poll\nrecords = consumer.poll(timeout_ms=500)\nfor record in records:\n    process(record)\n\n# {name_b}: Callback-based worker queue\nqueue.subscribe(handle_message, ack_mode='manual')",
                    "annotation": "Pull models provide natural backpressure; push models minimize consumer latency."
                },
                {
                    "type": "pitfalls",
                    "kicker": "04 / PRODUCTION MISTAKES",
                    "title": "Common Pitfalls & Failure Modes",
                    "traps": [
                        {"trap": f"Using {name_a} as a simple work queue", "impact": "Partition head-of-line blocking when slow tasks stall a consumer", "prevention": f"Use {name_b} for independent, heterogeneous task execution"},
                        {"trap": f"Using {name_b} as an analytics event bus", "impact": "High memory pressure and queue broker failure under large backlogs", "prevention": f"Use {name_a} when event stream replay and long retention are required"}
                    ]
                },
                {
                    "type": "cta",
                    "kicker": "05 / DECISION MATRIX",
                    "title": "Golden Rules: When to Choose Which",
                    "golden_rule": f"Choose {name_a} for persistent event streaming and audit replay; choose {name_b} for granular task routing and immediate dispatch.",
                    "checklist": [
                        "Define retention: Do consumers ever need to replay historical messages?",
                        "Evaluate consumer scale: Will slow tasks block peer partitions?",
                        "Factor operational overhead into your infrastructure sizing"
                    ],
                    "discussion_prompt": f"Which one do you rely on more in production—{name_a} or {name_b}?"
                }
            ],
            "post_text": (
                f"I stopped treating {name_a} and {name_b} as interchangeable because latency, memory, and failure modes diverge under load.\n\n"
                f"Most teams pick the default early and pay the operational cost later. {summary or 'Here is how the internal trade-offs actually compare in production.'}\n\n"
                "I summarized the decision framework in the field note below:\n"
                "• Core Architecture & Founding Philosophy\n"
                "• Side-by-Side Trade-off Matrix (Throughput, Retention, Ordering)\n"
                "• Production Code Patterns & Consumer Ergonomics\n"
                "• Critical Pitfalls & Failure Modes\n"
                "• Golden Selection Rules\n\n"
                f"Between {name_a} and {name_b}, which side are you picking for production?\n\n"
                "#SystemDesign #SoftwareEngineering #Architecture #DevOps #Programming"
            ),
            "first_comment": "One detail the post skips: the failure mode shows up at the boundary, not in the happy path. Test the boundary first.",
            "hashtags": ["#SoftwareEngineering", "#SystemDesign", "#Architecture", "#DevOps"]
        }
        return self._normalize_carousel_plan(fallback_plan, topic, "DIFFERENCE")

    def ideate_autonomous_tech_topic(
        self,
        target_audience: Optional[str] = None,
        content_format: Optional[str] = None,
        recent_topics: Optional[List[str]] = None,
        live_news_signals: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Autonomously synthesizes a novel, high-engagement tech or AI topic without any hardcoded lists.
        Behaves as an expert Tech and AI Content Creator producing content tailored across diverse
        demographics—from school kids to working professionals, staff architects, and AI terminology seekers.
        """
        demographics = {
            "college_student": "Final-Year College Students & Freshers (0-2 yrs) - Clear plain-English explanations, career clarity, projects, and practical interview readiness. Zero intimidating jargon.",
            "early_career": "Early-Career Developers (2-5 yrs) - Relatable day-to-day dev struggles, practical AI/coding habits, smart career moves, and interview prep.",
            "mid_career": "Mid-Level Working Professionals (5-9 yrs max) - Practical tech decisions, role growth, staying relevant with AI, and clear trade-offs. Never staff-level/principal research jargon.",
            "working_pro": "Working Software Professionals (0-9 yrs) - Relatable, practical tech, career tips, and clear explanations anyone in tech can read in 20 seconds.",
            "ai_curious": "Students & Developers Learning AI - Simple, practical AI tools, workflows, and concepts in plain English."
        }
        formats = {
            "trending_role": "Trending Tech Role Explained - Break down one in-demand modern role in plain English (e.g., Forward Deployed Engineer (FDE), Applied AI Engineer, Platform Engineer, Solutions Architect, AI Product Engineer, DevRel, MLOps, Data Engineer): what they actually do, why companies hire them, and the 4 core skills to learn.",
            "interview_prep": "Interview Prep & Best Free Resource - Practical interview prep guide for students and 0-9 yr pros (e.g., 30-sec project pitch, SQL/API/debugging basics interviewers actually ask, resume bullet glow-up, behavioral answers) plus real verified free places to practice (roadmap.sh, NeetCode, System Design Primer, freeCodeCamp, official docs).",
            "versus_comparison": "Interactive A vs B Dilemma - Relatable, easy-to-debate choice for students and 0-9 yr devs (e.g., DSA grind vs building real projects, switch at 2 yrs vs stay for 4, ship fast vs clean code first, certifications vs portfolio). End with a clear A or B comment prompt.",
            "career_mistake": "Relatable Mistake + 1-Line Fix - One common coding, AI, or career trap (e.g., tutorial hell, blindly copying AI output, over-engineering college projects, skipping error logs, weak Git habits) paired with a simple practical fix.",
            "simple_tech_tip": "Simple Practical Tech / AI Tip - One genuinely useful tool, workflow, or concept explained in plain English (easy-medium level) that a student or dev can actually apply today.",
            "role_roadmap": "How to Break Into a Trending Role - A simple 30-day beginner roadmap or 2 standout portfolio project ideas for an in-demand role (such as Forward Deployed Engineer, Applied AI Engineer, or Platform Engineer).",
            "community_question": "Interactive Community Question - A relatable, thought-provoking poll-style question about tech careers, learning, AI tools, or interviews that both students and 4-9 yr devs want to answer in the comments.",
            "career_and_learning": "Easy-Medium Career, Interview & Learning Guide - Practical, save-worthy help for students and 0-9 yr software/AI engineers with real free resources and an easy question at the end."
        }

        aud_key = target_audience if target_audience in demographics else "working_pro"
        fmt_key = content_format if content_format in formats else "career_and_learning"

        selected_aud_desc = demographics[aud_key]
        selected_fmt_desc = formats[fmt_key]

        recent_sample = [str(t).strip() for t in (recent_topics or [])[-30:] if str(t).strip()]
        recent_block = "\n".join(f"- {t}" for t in recent_sample) if recent_sample else "None recorded yet."

        extra_fmt_rules = (
            "\n5. Keep difficulty strictly EASY-TO-MEDIUM (never staff-level, principal-level, GPU memory bandwidth, consensus proofs, or dense research-paper jargon). "
            "A final-year college student should read it on their phone in 20 seconds and immediately feel they learned something useful."
            "\n6. Every post MUST provide 1 clear practical takeaway (worth saving/following) AND be framed interactively (easy A vs B choice, quick opinion, or simple question to invite comments)."
            "\n7. Only cite real, well-known free resources (e.g. roadmap.sh, NeetCode, System Design Primer, freeCodeCamp, official docs) — NEVER invent fake URLs or stats."
        )

        prompt = f"""You are a relatable, practical Tech & Career Content Creator on LinkedIn for NeuBench.
Your audience is ~500 followers made up of final-year college students, recent grads (0-2 yrs), and working developers (2-9 yrs max).
They follow pages that are EASY to read, ACTUALLY USEFUL, and worth commenting on — NOT dense staff-level theory.

TARGET AUDIENCE FOR THIS PIECE:
[{aud_key.upper()}] - {selected_aud_desc}

DESIRED CONTENT FORMAT:
[{fmt_key.upper()}] - {selected_fmt_desc}

RECENT TOPICS ALREADY COVERED (CRITICAL: DO NOT REPEAT OR CLOSELY DUPLICATE ANY OF THESE):
{recent_block}

INSTRUCTIONS:
1. Choose ONE fresh, practical, relatable Tech, AI, Interview Prep, or Trending-Role topic tailored to students and 0-9 yr developers.
2. NEVER pick staff-level, principal-level, heavy distributed systems internals, or dense research-paper topics.
3. For 'versus_comparison', pick relatable career/dev trade-offs (A vs B) that both students and 5-yr devs immediately have an opinion on.
4. Do NOT repeat any core role, concept, or question from RECENT TOPICS ALREADY COVERED (even with reworded titles).{extra_fmt_rules}

Return valid JSON matching this schema:
{{
  "title": "Clear, relatable, curiosity-sparking title (plain English, zero heavy jargon)",
  "target_audience": "{aud_key}",
  "content_format": "{fmt_key}",
  "category": "e.g. TRENDING ROLES | INTERVIEW PREP | CAREER TIPS | AI TOOLS | DEV HABITS",
  "concept_a": "Primary concept / role / option A",
  "concept_b": "Secondary option B (if A vs B comparison, else empty)",
  "summary": "2-3 short, plain-English sentences explaining what it is, why it matters right now, and how it helps the reader.",
  "golden_rule": "One simple, memorable, actionable takeaway.",
  "real_world_analogy": "A simple everyday analogy suitable for college students and working devs.",
  "school_analogy": "How you would explain this in one easy sentence to a beginner.",
  "pro_nuance": "One practical tip most people miss (still easy to understand, zero intimidating jargon).",
  "key_takeaways": [
    "First practical takeaway",
    "Second practical takeaway",
    "Third practical takeaway"
  ],
  "flow_steps": [
    {{"label": "Step 1 name", "desc": "Simple action in step 1", "icon": "tokens"}},
    {{"label": "Step 2 name", "desc": "Simple action in step 2", "icon": "embedding"}},
    {{"label": "Step 3 name", "desc": "Simple action in step 3", "icon": "attention"}},
    {{"label": "Step 4 name", "desc": "Simple action in step 4", "icon": "predict"}}
  ]
}}
"""
        system_instruction = (
            "You are a friendly, practical Tech & Career educator on LinkedIn helping final-year students and 0-9 yr developers "
            "understand trending roles, prep for interviews, and build real skills without intimidating jargon. "
            "Return valid JSON only matching the schema exactly."
        )

        try:
            data = self._generate_json(prompt, system_instruction, temperature=0.75)
            if data and data.get("title") and data.get("summary"):
                data["title"] = str(data["title"]).strip()
                data["target_audience"] = aud_key
                data["content_format"] = fmt_key
                return data
        except Exception as e:
            print(f"[AIGenerator] Autonomous topic ideation notice: {e}. Generating dynamic procedural topic...")

        fallback_seeds = {
            "school_kid": [
                ("How the Internet Actually Works", "Like a global highway system for digital packets"),
                ("What Happens When You Press A Key", "From physical membrane switch to OS interrupt and screen buffer"),
                ("Binary: Why Computers Only Speak 0 and 1", "Like millions of microscopic light switches turning on and off"),
                ("How Self-Driving Cars See the Road", "Cameras, LiDAR, and computer vision neural nets working together")
            ],
            "college_student": [
                ("Stack vs. Heap: Where Variables Live", "Fast contiguous execution stack vs dynamic allocated memory heap"),
                ("Recursion vs. Iteration", "Call stack frames and memory limits vs loop pointer arithmetic"),
                ("How Compilers Optimize Code", "From AST parsing to dead code elimination and register allocation"),
                ("HTTP/1.1 vs HTTP/2 vs HTTP/3", "Text pipelines vs binary multiplexing vs UDP QUIC streaming")
            ],
            "working_pro": [
                ("PostgreSQL WAL (Write-Ahead Logging) Deep Dive", "How databases guarantee ACID durability before writing to tables"),
                ("Redis Cache Invalidation Patterns", "Cache-aside vs write-through vs refresh-ahead trade-offs"),
                ("Circuit Breakers in Distributed Microservices", "Failing fast to prevent cascading service downtime"),
                ("Horizontal Pod Autoscaling Mechanics", "Metrics scraping, hysteresis smoothing, and thrashing prevention")
            ],
            "staff_engineer": [
                ("Raft Consensus vs Paxos in High Scale Clusters", "Leader election, log replication quorums, and partition healing"),
                ("Kernel Bypassing with DPDK / io_uring", "Eliminating syscall context-switch overhead for sub-microsecond networking"),
                ("LLM KV Cache Eviction and PagedAttention", "Virtual memory paging applied to transformer attention matrix memory"),
                ("Distributed Deadlock Detection Algorithms", "Wait-for graphs and edge chasing in distributed transactional databases")
            ],
            "ai_curious": [
                ("What Exactly is a Token in Modern LLMs?", "Subword byte-pair encodings and why rare words cost more"),
                ("Temperature vs Top-P: How Sampling Affects Output", "Logit probability scaling vs cumulative nucleus thresholding"),
                ("Vector Embeddings: Mapping Meaning to Geometry", "How high-dimensional cosine similarity measures semantic closeness"),
                ("Speculative Decoding: Accelerating LLM Inference", "Using small draft models to verify tokens in parallel on big models")
            ]
        }
        chosen_pair = random.choice(fallback_seeds.get(aud_key, fallback_seeds["working_pro"]))
        return {
            "title": chosen_pair[0],
            "target_audience": aud_key,
            "content_format": fmt_key,
            "category": "TECH and SYSTEMS ENGINEERING",
            "concept_a": chosen_pair[0].split(" vs ")[0] if " vs " in chosen_pair[0] else chosen_pair[0],
            "concept_b": chosen_pair[0].split(" vs ")[1] if " vs " in chosen_pair[0] else "",
            "summary": chosen_pair[1],
            "golden_rule": "Simplicity and measurable profiling beat premature architectural complexity.",
            "real_world_analogy": chosen_pair[1],
            "school_analogy": chosen_pair[1],
            "pro_nuance": "Always profile production telemetry before committing to architectural restructuring.",
            "key_takeaways": [
                "Fundamental architecture dictates long-term system scaling bounds.",
                "Measure real bottlenecks before applying complex optimizations.",
                "Simplicity in system design reduces operational maintenance burden."
            ]
        }

    def rewrite_for_evidence_gate(
        self,
        text: str,
        issues: List[str],
        *,
        topic: str = "",
        platform: str = "linkedin",
        require_question: bool = True,
        max_chars: int = 2400,
    ) -> str:
        """Rewrite a draft to resolve specific evidence_gate violations."""
        issues_str = "; ".join(issues[:5]) if issues else "quality gate violation"
        question_rule = (
            "End with ONE short, concrete technical question (under 100 chars, ending with '?') — never generic bait like 'Thoughts?'."
            if require_question
            else "Do NOT add filler questions or generic engagement bait."
        )
        system_prompt = (
            "You are a senior systems engineer editing a technical social post so it passes strict factual and voice checks. "
            "Preserve the technical substance while fixing every listed violation."
        )
        prompt = (
            f"Platform: {platform}\n"
            f"Topic: {topic}\n"
            f"Violations to fix: {issues_str}\n\n"
            f"Original draft:\n{text}\n\n"
            "Rules:\n"
            "1. Remove ANY unverified numbers, percentages, timings, or metrics unless they were explicitly in the source.\n"
            "2. Remove ALL absolute claims (never write: eliminates, always, never, guarantees, impossible, 100%, zero latency, completely).\n"
            "3. Start line 1 with a strong, direct engineering or career stance (e.g. 'Most teams...', 'Stop treating...', 'I stopped...') explaining a real causal mechanism ('because', 'when', 'after') and concrete stakes (latency, memory, cost, hiring, failure).\n"
            "4. Include an explicit stance (e.g. 'most teams...', 'the default is...', 'instead of...', 'I stopped...').\n"
            f"5. {question_rule}\n"
            f"6. Keep total length under {max_chars} characters. Output ONLY the rewritten post text."
        )
        try:
            rewritten = self._generate_with_fallback(prompt, system_prompt, temperature=0.4)
            if rewritten and rewritten.strip():
                return _clamp_text(rewritten.strip(), max_chars)
        except Exception as e:
            print(f"[AIGenerator] Evidence-gate rewrite notice: {e}")
        return ""


def build_voice_safe_linkedin_post(
    topic: str,
    summary: str = "",
    concept_a: str = "",
    concept_b: str = "",
) -> str:
    """Deterministic fallback LinkedIn post guaranteed to satisfy evidence_gate."""
    from src.growth import validate_no_absolute_claims, validate_no_number_without_source

    clean_topic = str(topic or "Distributed Systems Architecture").strip()
    clean_summary = str(summary or "").strip()
    if clean_summary:
        abs_ok, _ = validate_no_absolute_claims(clean_summary)
        num_ok, _ = validate_no_number_without_source(clean_summary, "")
        if not abs_ok or not num_ok:
            clean_summary = ""
    if concept_a and concept_b:
        opener = (
            f"I stopped treating {concept_a} and {concept_b} as interchangeable "
            "because latency, memory, and failure modes diverge under load."
        )
        body = (
            f"Most teams pick the default early and pay the operational cost later. "
            f"{clean_summary or f'Comparing {concept_a} against {concept_b} comes down to tail latency, state boundaries, and recovery overhead.'}"
        )
        question = f"Between {concept_a} and {concept_b}, which side are you picking in prod?"
    else:
        opener = (
            f"Most teams hit latency and memory bottlenecks on {clean_topic} "
            "because they optimize the happy path instead of the boundary."
        )
        body = (
            f"{clean_summary or 'In production, backpressure, memory layout, and failure recovery decide whether throughput holds under load.'}"
        )
        question = "Which boundary would you harden first in your own stack?"
    return (
        f"{opener}\n\n"
        f"{body}\n\n"
        f"{question}\n\n"
        "#SystemDesign #SoftwareEngineering #Architecture #Engineering"
    )




def select_linkedin_content_format(topic: str, summary: str = "") -> str:
    """Intelligently determines the ideal content format based on topic properties."""
    combined = f"{topic} {summary}".lower()
    if any(vs in combined for vs in [" vs. ", " vs ", " versus ", " compared to ", " or "]):
        return "comparison_carousel"
    if any(term in combined for term in [
        "architecture", "internals", "protocol", "how it works", "data structure",
        "algorithm", "system design", "memory", "deep dive", "under the hood",
        "guide", "explained", "engine", "pipeline", "database"
    ]):
        return "handwritten_notes"
    if any(term in combined for term in ["benchmark", "outage", "security", "breach", "acquisition", "released", "launches"]):
        return "professional_carousel"
    return "handwritten_notes"


def validate_educational_plan(plan: dict) -> Tuple[bool, str]:
    """Validates that a generated carousel plan meets high information density standards."""
    if not isinstance(plan, dict):
        return False, "Plan is not a dictionary"
    if not plan.get("post_text") or len(str(plan.get("post_text")).strip()) < 80:
        return False, "Post text is missing or too short (< 80 chars)"
    if plan.get("pages") and isinstance(plan["pages"], list):
        if len(plan["pages"]) < 4:
            return False, f"Plan has only {len(plan['pages'])} pages (minimum 4 required)"
        for p in plan["pages"]:
            if not isinstance(p, dict):
                return False, "Page item is not a dictionary"
            ptype = p.get("type", "")
            if ptype == "concept" and len(str(p.get("body", "")).strip()) < 80:
                return False, "Concept page body is too short (< 80 chars)"
        return True, "Valid multi-page educational plan"
    slides = plan.get("slides") or []
    if len(slides) < 2 or not plan.get("cover"):
        return False, "Plan has insufficient slides or lacks a cover"
    return True, "Valid legacy carousel plan"
