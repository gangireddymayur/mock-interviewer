"""Fast checks that need no models: interview settings are always complete and within safe limits.

    python -m unittest discover tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.modes import LIMITS, MODES, QUESTION_TYPES, normalize, public_modes  # noqa: E402


class SettingsTest(unittest.TestCase):
    def test_every_preset_is_complete(self):
        for mode in MODES:
            s = normalize(None, mode)
            for key in ("label", "difficulty", "tone", "topics", "followups", "answer_seconds", "question_types"):
                self.assertIn(key, s, f"{mode} is missing {key}")

    def test_values_are_clamped(self):
        s = normalize({"topics": 999, "followups": -5, "answer_seconds": 1})
        self.assertEqual(s["topics"], LIMITS["topics"][1])
        self.assertEqual(s["followups"], LIMITS["followups"][0])
        self.assertEqual(s["answer_seconds"], LIMITS["answer_seconds"][0])

    def test_bad_values_fall_back(self):
        s = normalize({"topics": "lots", "difficulty": "impossible", "tone": "rude", "question_types": ["nope"]})
        base = normalize(None, "standard")
        self.assertEqual(s["topics"], base["topics"])
        self.assertEqual(s["difficulty"], base["difficulty"])
        self.assertEqual(s["tone"], base["tone"])
        self.assertTrue(s["question_types"])
        self.assertTrue(all(t in QUESTION_TYPES for t in s["question_types"]))

    def test_unknown_mode_uses_standard(self):
        self.assertEqual(normalize(None, "nonsense")["difficulty"], normalize(None, "standard")["difficulty"])

    def test_label_is_capped(self):
        self.assertLessEqual(len(normalize({"label": "x" * 500})["label"]), 40)

    def test_public_modes_lists_all_question_types(self):
        self.assertEqual(len(public_modes()["question_types"]), len(QUESTION_TYPES))


if __name__ == "__main__":
    unittest.main()
