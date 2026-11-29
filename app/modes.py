"""Interview settings: three built-in presets (Easy, Standard, Hard) plus fully custom settings.

A full settings object says how many topics to cover, how many follow-ups per topic, how long each answer
may take, the interviewer's difficulty and tone, which kinds of questions to ask (20 types in 3 groups),
coding options (language, number of tasks, minutes per task), extra focus areas, a warm-up, hints when the
candidate is stuck, and practice mode (a short coaching tip after each answer). Custom settings start from a
preset and override what the user changed; every value is checked and clamped in normalize().
"""

STYLES = {
    "easy": "Ask about fundamentals and the candidate's own experience. No trick questions; if an answer is weak, "
    "help with a simpler follow-up.",
    "standard": "Like a real first-round technical screen: practical and specific. Expect concrete examples and ask "
    "for them when they are missing.",
    "hard": "Senior-level depth: probe how and why, trade-offs, edge cases, failure modes and numbers. Challenge "
    "vague or unsupported claims.",
}
TONES = {
    "friendly": "Your manner is warm and encouraging.",
    "neutral": "Your manner is calm, professional and neutral.",
    "tough": "Your manner is brisk and direct, like a demanding interviewer, but always respectful.",
}
BANK_LEVELS = {"easy": ["easy", "standard"], "standard": ["standard", "easy", "hard"], "hard": ["hard", "standard"]}

# key -> (group, label shown in the app, description given to the model)
QUESTION_TYPES = {
    "technical": ("Technical", "Technical concepts", "technical concepts and how things work"),
    "coding": ("Technical", "Coding exercise", "a short coding exercise solved in an editor"),
    "sql": ("Technical", "SQL & databases", "SQL, schemas, indexes, transactions and query performance"),
    "dsa": ("Technical", "Data structures & algorithms", "data structures, algorithms and complexity, discussed out loud"),
    "system_design": ("Technical", "System design", "designing a system: components, trade-offs, scaling"),
    "api_design": ("Technical", "API design", "designing APIs: endpoints, errors, versioning, pagination, auth"),
    "debugging": ("Technical", "Debugging & troubleshooting", "finding and fixing problems in code or production"),
    "testing": ("Technical", "Testing & code quality", "tests, code review, maintainability"),
    "ml": ("Technical", "Machine learning", "machine learning concepts, evaluation, overfitting, features"),
    "llm": ("Technical", "LLMs, RAG & agents", "LLM applications, RAG, agents, prompts and their evaluation"),
    "cloud": ("Technical", "Cloud & DevOps", "cloud services, containers, CI/CD, monitoring and deployment"),
    "security": ("Technical", "Security & privacy", "security and handling personal data safely"),
    "frontend_mobile": ("Technical", "Frontend & mobile", "web front ends and mobile apps: state, performance, releases"),
    "projects": ("Experience", "Your projects & experience", "the candidate's own projects and experience on the resume"),
    "behavioral": ("Behavioural & fit", "Teamwork & conflict", "behavioural: teamwork, disagreement, mistakes"),
    "leadership": ("Behavioural & fit", "Ownership & leadership", "behavioural: taking ownership, leading, mentoring"),
    "customer": ("Behavioural & fit", "Customers & stakeholders", "working with customers, stakeholders and deadlines"),
    "situational": ("Behavioural & fit", "Situational", "hypothetical situations: 'what would you do if...'"),
    "motivation": ("Behavioural & fit", "Motivation & fit", "why this role and company, career goals"),
    "product": ("Behavioural & fit", "Product sense", "product thinking: users, priorities, trade-offs"),
}
BEHAVIOURAL = {"behavioral", "leadership", "customer", "situational", "motivation", "product"}
LANGUAGES = ["Python", "JavaScript", "TypeScript", "Java", "Go", "SQL", "Kotlin", "C++"]

MODES = {
    "easy": {"label": "Easy", "difficulty": "easy", "tone": "friendly", "topics": 3, "followups": 1,
             "answer_seconds": 240, "types": ["technical", "projects"]},
    "standard": {"label": "Standard", "difficulty": "standard", "tone": "neutral", "topics": 4, "followups": 1,
                 "answer_seconds": 180, "types": ["technical", "projects", "coding"]},
    "hard": {"label": "Hard", "difficulty": "hard", "tone": "tough", "topics": 5, "followups": 2,
             "answer_seconds": 120, "types": ["technical", "projects", "system_design", "coding"]},
}
LIMITS = {"topics": (1, 12), "followups": (0, 3), "answer_seconds": (30, 600), "coding_tasks": (1, 3), "coding_minutes": (3, 15)}


def _clamp(v, key, default):
    lo, hi = LIMITS[key]
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def normalize(custom: dict | None = None, mode: str = "standard") -> dict:
    """Preset (by mode) + the user's overrides -> a complete, safe settings object."""
    base = MODES.get(mode, MODES["standard"])
    c = custom or {}
    difficulty = c.get("difficulty") if c.get("difficulty") in STYLES else base["difficulty"]
    tone = c.get("tone") if c.get("tone") in TONES else base["tone"]
    types = [t for t in c.get("question_types", base["types"]) if t in QUESTION_TYPES] or base["types"]
    s = {
        "label": str(c.get("label") or base["label"])[:40],
        "difficulty": difficulty,
        "tone": tone,
        "topics": _clamp(c.get("topics", base["topics"]), "topics", base["topics"]),
        "followups": _clamp(c.get("followups", base["followups"]), "followups", base["followups"]),
        "answer_seconds": _clamp(c.get("answer_seconds", base["answer_seconds"]), "answer_seconds", base["answer_seconds"]),
        "question_types": types,
        "coding_language": c.get("coding_language") if c.get("coding_language") in LANGUAGES else "Python",
        "coding_tasks": _clamp(c.get("coding_tasks", 1), "coding_tasks", 1),
        "coding_minutes": _clamp(c.get("coding_minutes", 5), "coding_minutes", 5),
        "focus": str(c.get("focus", "")).strip()[:300],
        "warm_up": bool(c.get("warm_up", True)),
        "hints": bool(c.get("hints", True)),
        "practice_feedback": bool(c.get("practice_feedback", False)),
    }
    s["style"] = f"{STYLES[difficulty]} {TONES[tone]}"
    s["bank_levels"] = BANK_LEVELS[difficulty]
    coding = min(s["coding_tasks"], s["topics"]) if "coding" in types else 0
    talk = (s["topics"] - coding) * (1 + s["followups"] * 0.6) + (1 if s["warm_up"] else 0)
    minutes = talk * 2.2 + coding * (s["coding_minutes"] + 1.5)
    s["minutes"] = f"about {max(5, round(minutes / 5) * 5)} minutes"
    return s


def get_mode(name: str) -> dict:
    return normalize(None, name)


PUBLIC_KEYS = ("label", "difficulty", "tone", "topics", "followups", "answer_seconds", "question_types", "coding_language",
               "coding_tasks", "coding_minutes", "focus", "warm_up", "hints", "practice_feedback", "minutes")


def public_modes() -> dict:
    return {
        "presets": {k: {f: normalize(None, k)[f] for f in PUBLIC_KEYS} for k in MODES},
        "question_types": {k: {"group": g, "label": lab} for k, (g, lab, _) in QUESTION_TYPES.items()},
        "languages": LANGUAGES,
        "tones": list(TONES),
        "limits": LIMITS,
    }
