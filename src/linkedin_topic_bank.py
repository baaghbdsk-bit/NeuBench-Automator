"""
Curated Easy-Medium, High-Save, High-Follow LinkedIn topic queue for NeuBench.
Targeted at final-year college students, freshers (0-2 yrs), and working devs (2-9 yrs max).
No staff-level jargon, no off-topic finance.
"""

from typing import Dict, List, Optional


CURATED_LINKEDIN_TOPICS: List[Dict[str, str]] = [
    # --- ChatGPT winners (4/5 kept; finance trap excluded) ---
    {
        "format": "everyday_tech",
        "title": "You upload a photo to Instagram: where does it actually go?",
        "summary": "Plain-English journey of a photo from phone compression to CDN edge, object storage, resized feed copies, and AI moderation tags (plus how AI image tools handle uploaded photos).",
    },
    {
        "format": "trending_role",
        "title": "You don't need 10 years to earn 20 LPA: the skills that actually bridge the gap",
        "summary": "Concrete skills that separate entry roles from higher-paying roles earlier in your career: APIs and SQL, debugging from logs, basic system design, practical AI workflows, and clear interview communication. No salary guarantees.",
    },
    {
        "format": "community_question",
        "title": "What if AI becomes better than you at writing code?",
        "summary": "Honest take: AI already writes cleaner boilerplate than most juniors. What stays scarce is knowing what to build, spotting real production bugs, and owning trade-offs. Ask readers where AI surprised or failed them.",
    },
    {
        "format": "simple_tech_tip",
        "title": "5 AI tools that can change how you work in 2027 (grouped by real job task)",
        "summary": "One practical tool per everyday developer task (coding in a repo, reading docs fast, diagramming, mock interviews, and summarizing meetings) with one honest caveat each.",
    },
    # --- Pillar 1: Trending Roles ---
    {
        "format": "trending_role",
        "title": "What is a Forward Deployed Engineer (FDE) and why are companies hiring them?",
        "summary": "Plain-English breakdown of the last-mile problem: embedding with customers to wire software and AI into real messy systems, plus the 4 core skills (Python or TS, APIs, RAG or agents, communication).",
    },
    {
        "format": "trending_role",
        "title": "AI Engineer vs. Applied AI Engineer vs. ML Engineer (no-jargon breakdown)",
        "summary": "Simple side-by-side comparison of what each role actually builds day to day: training model weights vs. adapting foundation models vs. shipping user-facing LLM features.",
    },
    {
        "format": "trending_role",
        "title": "The rise of the AI Product Engineer: why full-stack devs have an edge",
        "summary": "How traditional CRUD UI is shifting to streaming outputs, latency UX, and reliable fallbacks — and why web devs who learn LLM APIs fit right in.",
    },
    {
        "format": "simple_tech_tip",
        "title": "Prompt engineering is fading: context engineering is the practical new skill",
        "summary": "Why tweaking magic words stopped working, and why giving AI the right docs, schemas, memory, and simple rules matters far more.",
    },
    {
        "format": "trending_role",
        "title": "Platform Engineer vs. DevOps: what actually changed?",
        "summary": "Plain-English look at shifting from manual ticket-ops to self-service internal developer platforms and golden paths.",
    },
    # --- Pillar 2: Interview Prep & Verified Free Resources ---
    {
        "format": "interview_prep",
        "title": "The zero-cost System Design stack (skip expensive courses)",
        "summary": "Four-step free sequence: roadmap.sh system-design track, System Design Primer on GitHub, NeetCode 10-minute system design videos, and ByteByteGo visual primers.",
    },
    {
        "format": "interview_prep",
        "title": "Stop random LeetCoding: the 3-resource DSA plan for placements and switches",
        "summary": "When to use NeetCode 150 (tight timeline), Striver's A2Z DSA Sheet (structured depth), and VisuAlgo (visualizing trees and graphs).",
    },
    {
        "format": "interview_prep",
        "title": "5 free GitHub repos that teach more than a 4-year CS degree",
        "summary": "Curated verified repos: ossu/computer-science, codecrafters-io/build-your-own-x, kamranahmedse/developer-roadmap, donnemartin/system-design-primer, and yangshun/tech-interview-handbook.",
    },
    {
        "format": "interview_prep",
        "title": "The free 'college skipped this' developer toolkit",
        "summary": "Four free essentials for day-1 job readiness: MIT Missing Semester (Git and CLI), SQLBolt (real SQL), Exercism (practice with human reviews), and Refactoring Guru (clean code patterns).",
    },
    {
        "format": "interview_prep",
        "title": "Want to learn AI engineering for free? Follow this 4-course order",
        "summary": "Step-by-step free sequence: Microsoft generative-ai-for-beginners, DeepLearning.AI short courses, Hugging Face Agents Course, and the Anthropic Cookbook.",
    },
    # --- Pillar 3: Resume & Project Mistakes ---
    {
        "format": "career_mistake",
        "title": "Delete these 4 tutorial-clone projects from your resume (build these instead)",
        "summary": "Why Weather Apps, To-Do Lists, and Netflix clones get ignored — and how adding auth, caching, rate limiting, or a public-apis data source makes a small project stand out.",
    },
    {
        "format": "career_mistake",
        "title": "Before vs. After: fixing 5 weak fresher resume bullets",
        "summary": "Simple side-by-side rewrites turning vague descriptions like 'Built a React app' into clear outcomes showing what problem was solved and what tool did the work.",
    },
    {
        "format": "career_mistake",
        "title": "Why Kafka + Kubernetes + 12 microservices on a student project hurts in interviews",
        "summary": "Interviewers probe everything on page 1. If you cannot explain why a simple monolith wasn't enough, buzzword stuffing backfires quickly.",
    },
    {
        "format": "career_mistake",
        "title": "The Easy Apply trap: why hundreds of applications get zero callbacks",
        "summary": "Practical 3-part fix: sharpen the top third of your resume, write a clear GitHub README with an architecture sketch, and reach out with context to smaller teams.",
    },
    {
        "format": "interview_prep",
        "title": "The 5-part GitHub README template hiring managers actually read",
        "summary": "Problem statement, simple architecture diagram, tech choices and trade-offs, 2-minute local run steps, and a screenshot or demo GIF.",
    },
    # --- Pillar 4: Practical AI Workflows ---
    {
        "format": "simple_tech_tip",
        "title": "The CLAUDE.md / .cursorrules trick that stops repetitive AI coding mistakes",
        "summary": "How one short markdown file in your repo root with stack conventions and 'never do X' rules keeps AI coding assistants consistent.",
    },
    {
        "format": "simple_tech_tip",
        "title": "MCP (Model Context Protocol) explained in plain English",
        "summary": "Why developers stop copy-pasting database schemas and tickets into chat, and how connecting 2 or 3 focused MCP tools beats loading 15+.",
    },
    {
        "format": "simple_tech_tip",
        "title": "3 simple rules for using AI coding agents without breaking your repo",
        "summary": "Work on a dedicated branch, keep database access read-only during exploration, and review AI diffs like a skeptical pull request reviewer.",
    },
    {
        "format": "career_mistake",
        "title": "The hidden trap for juniors using AI coding tools too early",
        "summary": "Shipping fast feels great until a live interview or bug hits and you can't trace an API call or SQL join. Use AI to explain before you let it write.",
    },
    # --- Pillar 5: Relatable Stories & Interactive A/B Debates ---
    {
        "format": "community_question",
        "title": "What I thought senior devs do vs. what they actually do",
        "summary": "Myth: memorizing syntax and writing clever one-liners. Reality: checking logs calmly, writing readable code, and asking the right simple questions.",
    },
    {
        "format": "career_mistake",
        "title": "The hero-complex trap: why hiding blockers hurts new developers",
        "summary": "Trying to look like you know everything in standup wastes days. Asking one clear question early saves everyone time.",
    },
    {
        "format": "community_question",
        "title": "Breaking production is a rite of passage: the 3-step recovery habit",
        "summary": "Pause and admit it fast, fix or roll back safely, and write down one guardrail so the team never hits it again.",
    },
    {
        "format": "community_question",
        "title": "AI review fatigue: the new burnout for mid-level developers",
        "summary": "Writing boilerplate got faster, so PR queues grew longer and reviewing verbose AI code for subtle edge cases takes real focus.",
    },
    {
        "format": "interview_prep",
        "title": "College code vs. your first real codebase on Day 1",
        "summary": "A 4-step survival guide for reading an unfamiliar production repo in your first week without feeling overwhelmed.",
    },
    {
        "format": "versus_comparison",
        "title": "Monolith vs. Microservices for a new startup: which do you pick?",
        "summary": "Simple trade-off between shipping fast in one codebase and splitting services too early. Ask what team size justifies splitting.",
        "concept_a": "Monolith",
        "concept_b": "Microservices",
    },
    {
        "format": "versus_comparison",
        "title": "LeetCode grind vs. Take-home projects: which interview is fairer with AI?",
        "summary": "Honest look at both sides: timed coding filters high volume quickly while take-homes mirror real work, yet AI reshaped both.",
        "concept_a": "LeetCode Grind",
        "concept_b": "Take-Home Projects",
    },
    {
        "format": "versus_comparison",
        "title": "Remote vs. Hybrid for 0-2 yr developers: freedom or career trap?",
        "summary": "Zero-commute focus vs. losing shoulder-tap mentorship and whiteboard learning early in your career.",
        "concept_a": "Fully Remote",
        "concept_b": "Hybrid",
    },
    {
        "format": "versus_comparison",
        "title": "Boring readable code vs. clever concise code in PR reviews",
        "summary": "Which one would you approve when a teammate has to debug it at 11 PM six months later?",
        "concept_a": "Readable Code",
        "concept_b": "Clever One-Liners",
    },
]


def pick_next_curated_topic(
    recent_titles: List[str],
    preferred_format: Optional[str] = None,
) -> Optional[Dict[str, str]]:
    """Return the first unused curated topic (preferring preferred_format if available)."""
    seen = {str(t).strip().lower() for t in (recent_titles or []) if str(t).strip()}

    def _is_used(item: Dict[str, str]) -> bool:
        title_l = item["title"].strip().lower()
        return any(title_l == s or (len(title_l) > 18 and title_l[:24] in s) for s in seen)

    unused = [t for t in CURATED_LINKEDIN_TOPICS if not _is_used(t)]
    if not unused:
        return None
    if preferred_format:
        for item in unused:
            if item.get("format") == preferred_format:
                return dict(item)
    return dict(unused[0])
