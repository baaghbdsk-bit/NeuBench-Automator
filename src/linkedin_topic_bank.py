"""
Curated Easy-Medium, High-Save, High-Follow LinkedIn topic queue for NeuBench.
Positioned around: AI + Technology + Career Growth + Future of Work.
Audience: final-year college students, fresh graduates, software developers,
young working professionals, and AI-curious readers (0-9 yrs).

Target content distribution:
  - 30% ai_future     (AI and future of work)
  - 30% career_salary (Career and salary growth)
  - 25% tech_simple   (Technology explained simply)
  - 15% workplace     (Workplace and professional development)
"""

from typing import Dict, List, Optional

CATEGORY_TARGETS: Dict[str, float] = {
    "ai_future": 0.30,
    "career_salary": 0.30,
    "tech_simple": 0.25,
    "workplace": 0.15,
}

HOOK_STYLES: List[str] = [
    "curiosity_question",
    "surprising_observation",
    "practical_problem",
    "comparison",
    "counterintuitive_fact",
    "relatable_experience",
    "useful_list",
]

CURATED_LINKEDIN_TOPICS: List[Dict[str, str]] = [
    # ==================== AI & FUTURE OF WORK (30%) ====================
    {
        "category": "ai_future",
        "format": "trending_role",
        "recommended_format": "notebook_carousel",
        "hook_style": "comparison",
        "title": "What is a Forward Deployed Engineer (FDE) and why are companies hiring them?",
        "summary": "Plain-English breakdown of the last-mile problem: embedding with customers to wire software and AI into real messy systems, plus 4 core skills (Python or TS, APIs, RAG or agents, communication).",
    },
    {
        "category": "ai_future",
        "format": "simple_tech_tip",
        "recommended_format": "notebook_carousel",
        "hook_style": "useful_list",
        "title": "5 AI tools that can change how you work in 2027 (grouped by real job task)",
        "summary": "One practical tool per everyday developer task (coding in a repo, reading docs fast, diagramming, mock interviews, and summarizing meetings) with one honest caveat each.",
    },
    {
        "category": "ai_future",
        "format": "community_question",
        "recommended_format": "text_only",
        "hook_style": "curiosity_question",
        "title": "What if AI becomes better than you at writing code?",
        "summary": "Honest take: AI already writes cleaner boilerplate than most juniors. What stays scarce is knowing what to build, spotting real production bugs, and owning trade-offs. Ask readers where AI surprised or failed them.",
    },
    {
        "category": "ai_future",
        "format": "trending_role",
        "recommended_format": "notebook_carousel",
        "hook_style": "comparison",
        "title": "AI Engineer vs. Applied AI Engineer vs. ML Engineer (no-jargon breakdown)",
        "summary": "Simple side-by-side comparison of what each role actually builds day to day: training model weights vs. adapting foundation models vs. shipping user-facing LLM features.",
    },
    {
        "category": "ai_future",
        "format": "trending_role",
        "recommended_format": "text_only",
        "hook_style": "surprising_observation",
        "title": "The rise of the AI Product Engineer: why full-stack devs have an edge",
        "summary": "How traditional CRUD UI is shifting to streaming outputs, latency UX, and reliable fallbacks — and why web devs who learn LLM APIs fit right in.",
    },
    {
        "category": "ai_future",
        "format": "simple_tech_tip",
        "recommended_format": "text_only",
        "hook_style": "counterintuitive_fact",
        "title": "Prompt engineering is fading: context engineering is the practical new skill",
        "summary": "Why tweaking magic words stopped working, and why giving AI the right docs, schemas, memory, and simple rules matters far more.",
    },
    {
        "category": "ai_future",
        "format": "simple_tech_tip",
        "recommended_format": "notebook_carousel",
        "hook_style": "practical_problem",
        "title": "The CLAUDE.md / .cursorrules trick that stops repetitive AI coding mistakes",
        "summary": "How one short markdown file in your repo root with stack conventions and 'never do X' rules keeps AI coding assistants consistent.",
    },
    {
        "category": "ai_future",
        "format": "simple_tech_tip",
        "recommended_format": "text_only",
        "hook_style": "useful_list",
        "title": "3 simple rules for using AI coding agents without breaking your repo",
        "summary": "Work on a dedicated branch, keep database access read-only during exploration, and review AI diffs like a skeptical pull request reviewer.",
    },
    {
        "category": "ai_future",
        "format": "interview_prep",
        "recommended_format": "notebook_carousel",
        "hook_style": "useful_list",
        "title": "Want to learn AI engineering for free? Follow this 4-course order",
        "summary": "Step-by-step free sequence: Microsoft generative-ai-for-beginners, DeepLearning.AI short courses, Hugging Face Agents Course, and the Anthropic Cookbook.",
    },
    {
        "category": "ai_future",
        "format": "role_roadmap",
        "recommended_format": "notebook_carousel",
        "hook_style": "practical_problem",
        "title": "A simple 30-day starter roadmap for breaking into Applied AI roles",
        "summary": "Week 1: clean Python + API basics. Week 2: prompt + structured outputs. Week 3: build one small RAG or tool-calling app. Week 4: add simple eval checks and write a clear README.",
    },

    # ==================== CAREER & SALARY GROWTH (30%) ====================
    {
        "category": "career_salary",
        "format": "trending_role",
        "recommended_format": "notebook_carousel",
        "hook_style": "counterintuitive_fact",
        "title": "You don't need 10 years to earn 20 LPA: the skills that actually bridge the gap",
        "summary": "Concrete skills that separate entry roles from higher-paying roles earlier in your career: APIs and SQL, debugging from logs, basic system design, practical AI workflows, and clear interview communication. No salary guarantees.",
    },
    {
        "category": "career_salary",
        "format": "interview_prep",
        "recommended_format": "notebook_carousel",
        "hook_style": "useful_list",
        "title": "The zero-cost System Design stack (skip expensive courses)",
        "summary": "Four-step free sequence: roadmap.sh system-design track, System Design Primer on GitHub, NeetCode 10-minute system design videos, and ByteByteGo visual primers.",
    },
    {
        "category": "career_salary",
        "format": "interview_prep",
        "recommended_format": "notebook_carousel",
        "hook_style": "comparison",
        "title": "Stop random LeetCoding: the 3-resource DSA plan for placements and switches",
        "summary": "When to use NeetCode 150 (tight timeline), Striver's A2Z DSA Sheet (structured depth), and VisuAlgo (visualizing trees and graphs).",
    },
    {
        "category": "career_salary",
        "format": "interview_prep",
        "recommended_format": "notebook_carousel",
        "hook_style": "useful_list",
        "title": "5 free GitHub repos that teach more than a 4-year CS degree",
        "summary": "Curated verified repos: ossu/computer-science, codecrafters-io/build-your-own-x, kamranahmedse/developer-roadmap, donnemartin/system-design-primer, and yangshun/tech-interview-handbook.",
    },
    {
        "category": "career_salary",
        "format": "interview_prep",
        "recommended_format": "notebook_carousel",
        "hook_style": "useful_list",
        "title": "The free 'college skipped this' developer toolkit",
        "summary": "Four free essentials for day-1 job readiness: MIT Missing Semester (Git and CLI), SQLBolt (real SQL), Exercism (practice with human reviews), and Refactoring Guru (clean code patterns).",
    },
    {
        "category": "career_salary",
        "format": "career_mistake",
        "recommended_format": "notebook_carousel",
        "hook_style": "counterintuitive_fact",
        "title": "Delete these 4 tutorial-clone projects from your resume (build these instead)",
        "summary": "Why Weather Apps, To-Do Lists, and Netflix clones get ignored — and how adding auth, caching, rate limiting, or a public-apis data source makes a small project stand out.",
    },
    {
        "category": "career_salary",
        "format": "career_mistake",
        "recommended_format": "notebook_carousel",
        "hook_style": "practical_problem",
        "title": "Before vs. After: fixing 5 weak fresher resume bullets",
        "summary": "Simple side-by-side rewrites turning vague descriptions like 'Built a React app' into clear outcomes showing what problem was solved and what tool did the work.",
    },
    {
        "category": "career_salary",
        "format": "career_mistake",
        "recommended_format": "text_only",
        "hook_style": "counterintuitive_fact",
        "title": "Why Kafka + Kubernetes + 12 microservices on a student project hurts in interviews",
        "summary": "Interviewers probe everything on page 1. If you cannot explain why a simple monolith wasn't enough, buzzword stuffing backfires quickly.",
    },
    {
        "category": "career_salary",
        "format": "career_mistake",
        "recommended_format": "text_only",
        "hook_style": "practical_problem",
        "title": "The Easy Apply trap: why hundreds of applications get zero callbacks",
        "summary": "Practical 3-part fix: sharpen the top third of your resume, write a clear GitHub README with an architecture sketch, and reach out with context to smaller teams.",
    },
    {
        "category": "career_salary",
        "format": "interview_prep",
        "recommended_format": "notebook_carousel",
        "hook_style": "useful_list",
        "title": "The 5-part GitHub README template hiring managers actually read",
        "summary": "Problem statement, simple architecture diagram, tech choices and trade-offs, 2-minute local run steps, and a screenshot or demo GIF.",
    },
    {
        "category": "career_salary",
        "format": "versus_comparison",
        "recommended_format": "text_only",
        "hook_style": "curiosity_question",
        "title": "LeetCode grind vs. Take-home projects: which interview is fairer with AI?",
        "summary": "Honest look at both sides: timed coding filters high volume quickly while take-homes mirror real work, yet AI reshaped both.",
        "concept_a": "LeetCode Grind",
        "concept_b": "Take-Home Projects",
    },

    # ==================== TECHNOLOGY EXPLAINED SIMPLY (25%) ====================
    {
        "category": "tech_simple",
        "format": "everyday_tech",
        "recommended_format": "notebook_carousel",
        "hook_style": "curiosity_question",
        "title": "You upload a photo to Instagram: where does it actually go?",
        "summary": "Plain-English journey of a photo from phone compression to CDN edge, object storage, resized feed copies, and AI moderation tags (plus how AI image tools handle uploaded photos).",
    },
    {
        "category": "tech_simple",
        "format": "simple_tech_tip",
        "recommended_format": "notebook_carousel",
        "hook_style": "curiosity_question",
        "title": "MCP (Model Context Protocol) explained in plain English",
        "summary": "Why developers stop copy-pasting database schemas and tickets into chat, and how connecting 2 or 3 focused MCP tools beats loading 15+.",
    },
    {
        "category": "tech_simple",
        "format": "trending_role",
        "recommended_format": "text_only",
        "hook_style": "comparison",
        "title": "Platform Engineer vs. DevOps: what actually changed?",
        "summary": "Plain-English look at shifting from manual ticket-ops to self-service internal developer platforms and golden paths.",
    },
    {
        "category": "tech_simple",
        "format": "versus_comparison",
        "recommended_format": "notebook_carousel",
        "hook_style": "comparison",
        "title": "Monolith vs. Microservices for a new startup: which do you pick?",
        "summary": "Simple trade-off between shipping fast in one codebase and splitting services too early. Ask what team size justifies splitting.",
        "concept_a": "Monolith",
        "concept_b": "Microservices",
    },
    {
        "category": "tech_simple",
        "format": "simple_tech_tip",
        "recommended_format": "text_only",
        "hook_style": "curiosity_question",
        "title": "What actually happens when you type a URL and press Enter?",
        "summary": "Plain-English 5-step walkthrough: DNS lookup, secure connection, server handling, database query, and browser rendering — no textbook jargon.",
    },
    {
        "category": "tech_simple",
        "format": "simple_tech_tip",
        "recommended_format": "text_only",
        "hook_style": "surprising_observation",
        "title": "Why apps feel instant even when servers are far away (caching in plain English)",
        "summary": "Simple explanation of caching using everyday analogies — browser cache, CDN, and Redis — and the one catch when cached data goes stale.",
    },
    {
        "category": "tech_simple",
        "format": "versus_comparison",
        "recommended_format": "text_only",
        "hook_style": "comparison",
        "title": "Boring readable code vs. clever concise code in PR reviews",
        "summary": "Which one would you approve when a teammate has to debug it at 11 PM six months later?",
        "concept_a": "Readable Code",
        "concept_b": "Clever One-Liners",
    },
    {
        "category": "tech_simple",
        "format": "simple_tech_tip",
        "recommended_format": "notebook_carousel",
        "hook_style": "practical_problem",
        "title": "How RAG works in 4 plain-English steps (why chatbots cite your own docs)",
        "summary": "Split documents, turn text into searchable embeddings, fetch matching chunks for a question, and hand them to the LLM to write a grounded answer.",
    },

    # ==================== WORKPLACE & PROFESSIONAL DEV (15%) ====================
    {
        "category": "workplace",
        "format": "community_question",
        "recommended_format": "text_only",
        "hook_style": "relatable_experience",
        "title": "What I thought senior devs do vs. what they actually do",
        "summary": "Myth: memorizing syntax and writing clever one-liners. Reality: checking logs calmly, writing readable code, and asking the right simple questions.",
    },
    {
        "category": "workplace",
        "format": "career_mistake",
        "recommended_format": "text_only",
        "hook_style": "relatable_experience",
        "title": "The hero-complex trap: why hiding blockers hurts new developers",
        "summary": "Trying to look like you know everything in standup wastes days. Asking one clear question early saves everyone time.",
    },
    {
        "category": "workplace",
        "format": "community_question",
        "recommended_format": "text_only",
        "hook_style": "relatable_experience",
        "title": "Breaking production is a rite of passage: the 3-step recovery habit",
        "summary": "Pause and admit it fast, fix or roll back safely, and write down one guardrail so the team never hits it again.",
    },
    {
        "category": "workplace",
        "format": "community_question",
        "recommended_format": "text_only",
        "hook_style": "surprising_observation",
        "title": "AI review fatigue: the new burnout for mid-level developers",
        "summary": "Writing boilerplate got faster, so PR queues grew longer and reviewing verbose AI code for subtle edge cases takes real focus.",
    },
    {
        "category": "workplace",
        "format": "career_mistake",
        "recommended_format": "text_only",
        "hook_style": "practical_problem",
        "title": "The hidden trap for juniors using AI coding tools too early",
        "summary": "Shipping fast feels great until a live interview or bug hits and you can't trace an API call or SQL join. Use AI to explain before you let it write.",
    },
    {
        "category": "workplace",
        "format": "interview_prep",
        "recommended_format": "notebook_carousel",
        "hook_style": "relatable_experience",
        "title": "College code vs. your first real codebase on Day 1",
        "summary": "A 4-step survival guide for reading an unfamiliar production repo in your first week without feeling overwhelmed.",
    },
    {
        "category": "workplace",
        "format": "versus_comparison",
        "recommended_format": "text_only",
        "hook_style": "curiosity_question",
        "title": "Remote vs. Hybrid for 0-2 yr developers: freedom or career trap?",
        "summary": "Zero-commute focus vs. losing shoulder-tap mentorship and whiteboard learning early in your career.",
        "concept_a": "Fully Remote",
        "concept_b": "Hybrid",
    },
]


def choose_target_category(
    recent_categories: Optional[List[str]] = None,
    category_weights: Optional[Dict[str, float]] = None,
) -> str:
    """Pick the most underrepresented category against the 30/30/25/15 target mix."""
    weights = dict(CATEGORY_TARGETS)
    if category_weights:
        for cat, w in category_weights.items():
            if cat in weights and isinstance(w, (int, float)) and w > 0:
                weights[cat] = float(w)
    total_w = sum(weights.values()) or 1.0
    norm_targets = {k: v / total_w for k, v in weights.items()}

    counts = {k: 0 for k in norm_targets}
    for cat in (recent_categories or []):
        c = str(cat or "").strip().lower()
        if c in counts:
            counts[c] += 1
    total_n = sum(counts.values())
    if total_n == 0:
        return "tech_simple"  # Open cleanly with a broad high-curiosity topic

    # Largest deficit (target_share - actual_share) wins
    best = max(
        norm_targets.keys(),
        key=lambda k: norm_targets[k] - (counts[k] / total_n),
    )
    return best


def pick_next_curated_topic(
    recent_titles: List[str],
    preferred_format: Optional[str] = None,
    preferred_category: Optional[str] = None,
    recent_categories: Optional[List[str]] = None,
    category_weights: Optional[Dict[str, float]] = None,
) -> Optional[Dict[str, str]]:
    """Return the next unused curated topic balancing the 30/30/25/15 mix."""
    seen = {
        str(t).strip().lower().removeprefix("li:").strip()
        for t in (recent_titles or [])
        if str(t).strip()
    }

    def _is_used(item: Dict[str, str]) -> bool:
        title_l = item["title"].strip().lower()
        return any(title_l == s or (len(title_l) > 18 and title_l[:24] in s) for s in seen)

    unused = [t for t in CURATED_LINKEDIN_TOPICS if not _is_used(t)]
    if not unused:
        return None

    target_cat = preferred_category or choose_target_category(recent_categories, category_weights)
    if target_cat:
        cat_matches = [t for t in unused if t.get("category") == target_cat]
        if cat_matches:
            if preferred_format:
                for item in cat_matches:
                    if item.get("format") == preferred_format:
                        return dict(item)
            return dict(cat_matches[0])

    if preferred_format:
        for item in unused:
            if item.get("format") == preferred_format:
                return dict(item)
    return dict(unused[0])
