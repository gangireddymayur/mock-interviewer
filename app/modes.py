"""Interview modes: how many topics, how many follow-ups, how long per answer, and the interviewer's style."""

MODES = {
    "easy": {
        "label": "Easy",
        "topics": 3,
        "followups": 1,
        "answer_seconds": 240,
        "minutes": "about 10 minutes",
        "style": "Warm and encouraging. Ask about fundamentals and the candidate's own experience. "
        "No trick questions; if an answer is weak, help with a simpler follow-up.",
        "bank_levels": ["easy", "standard"],
    },
    "standard": {
        "label": "Standard",
        "topics": 4,
        "followups": 1,
        "answer_seconds": 180,
        "minutes": "about 15 minutes",
        "style": "Like a real first-round technical screen: practical and specific. Expect concrete "
        "examples and ask for them when they are missing.",
        "bank_levels": ["standard", "easy", "hard"],
    },
    "hard": {
        "label": "Hard",
        "topics": 5,
        "followups": 2,
        "answer_seconds": 120,
        "minutes": "about 20 minutes",
        "style": "A demanding senior interviewer. Probe how and why, trade-offs, edge cases, failure modes "
        "and numbers. Politely challenge vague or unsupported claims.",
        "bank_levels": ["hard", "standard"],
    },
}


def get_mode(name: str) -> dict:
    return MODES.get(name, MODES["standard"])


def public_modes() -> dict:
    return {k: {f: v[f] for f in ("label", "topics", "followups", "answer_seconds", "minutes")} for k, v in MODES.items()}
