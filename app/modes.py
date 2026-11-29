"""Interview settings: three built-in presets (Easy, Standard, Hard) plus custom settings.

A full settings object says how many topics to cover, how many follow-ups per topic, how long each answer
may take, the interviewer's difficulty style, which kinds of questions to ask, extra focus areas, and
whether to start with a warm-up. Custom settings start from a difficulty and override what the user changed;
every value is clamped to a safe range in normalize().
"""

STYLES = {
    "easy": "Warm and encouraging. Ask about fundamentals and the candidate's own experience. "
    "No trick questions; if an answer is weak, help with a simpler follow-up.",
    "standard": "Like a real first-round technical screen: practical and specific. Expect concrete "
    "examples and ask for them when they are missing.",
    "hard": "A demanding senior interviewer. Probe how and why, trade-offs, edge cases, failure modes "
    "and numbers. Politely challenge vague or unsupported claims.",
}
BANK_LEVELS = {"easy": ["easy", "standard"], "standard": ["standard", "easy", "hard"], "hard": ["hard", "standard"]}

QUESTION_TYPES = {
    "technical": "technical concepts and how things work",
    "projects": "the candidate's own projects and experience on the resume",
    "system_design": "system design and architecture: designing a system, trade-offs, scaling",
    "behavioral": "behavioural questions: teamwork, ownership, conflict, mistakes, working with customers",
    "coding": "a short coding exercise: a small Python function of about 10 to 15 lines",
}

MODES = {
    "easy": {"label": "Easy", "difficulty": "easy", "topics": 3, "followups": 1, "answer_seconds": 240,
             "types": ["technical", "projects"]},
    "standard": {"label": "Standard", "difficulty": "standard", "topics": 4, "followups": 1, "answer_seconds": 180,
                 "types": ["technical", "projects", "coding"]},
    "hard": {"label": "Hard", "difficulty": "hard", "topics": 5, "followups": 2, "answer_seconds": 120,
             "types": ["technical", "projects", "system_design", "coding"]},
}
LIMITS = {"topics": (1, 8), "followups": (0, 3), "answer_seconds": (30, 600)}


def _clamp(v, lo, hi, default):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def normalize(custom: dict | None = None, mode: str = "standard") -> dict:
    """Preset (by mode) + the user's overrides -> a complete, safe settings object."""
    base = MODES.get(mode, MODES["standard"])
    c = custom or {}
    difficulty = c.get("difficulty") if c.get("difficulty") in STYLES else base["difficulty"]
    types = [t for t in c.get("question_types", base["types"]) if t in QUESTION_TYPES] or base["types"]
    s = {
        "label": str(c.get("label") or base["label"])[:40],
        "difficulty": difficulty,
        "topics": _clamp(c.get("topics", base["topics"]), *LIMITS["topics"], base["topics"]),
        "followups": _clamp(c.get("followups", base["followups"]), *LIMITS["followups"], base["followups"]),
        "answer_seconds": _clamp(c.get("answer_seconds", base["answer_seconds"]), *LIMITS["answer_seconds"], base["answer_seconds"]),
        "question_types": types,
        "focus": str(c.get("focus", "")).strip()[:300],
        "warm_up": bool(c.get("warm_up", True)),
    }
    s["style"] = STYLES[difficulty]
    s["bank_levels"] = BANK_LEVELS[difficulty]
    turns = s["topics"] * (1 + s["followups"] * 0.6) + (1 if s["warm_up"] else 0)  # follow-ups don't always happen
    s["minutes"] = f"about {max(5, round(turns * 2.2 / 5) * 5)} minutes"
    return s


def get_mode(name: str) -> dict:
    return normalize(None, name)


def public_modes() -> dict:
    keys = ("label", "difficulty", "topics", "followups", "answer_seconds", "minutes", "question_types", "focus", "warm_up")
    return {
        "presets": {k: {f: normalize(None, k)[f] for f in keys} for k in MODES},
        "question_types": QUESTION_TYPES,
        "limits": LIMITS,
    }
