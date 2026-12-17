import unittest

from dict_tone_ocr_kit.status import (
    STATUS_CN_NO_IPA,
    STATUS_FULL,
    STATUS_FULL_UNCERTAIN,
    STATUS_NO_CN_IPA,
    STATUS_NONE,
    build_syllable_index,
    classify_review_priority,
    first_tone,
    is_full_auto,
    status_from_sides,
    summarize_statuses,
    token_display,
    tone_sort_key,
)


class StatusTests(unittest.TestCase):
    def test_token_display(self):
        self.assertEqual(token_display(True, "tsa", True, "35"), ("tsa35", True))
        self.assertEqual(token_display(True, "tsa", False, "35"), ("tsa?", False))
        self.assertEqual(token_display(False, "tsa", True, "35"), ("?", False))
        self.assertEqual(token_display(True, "", True, "35"), ("?", False))
        self.assertEqual(token_display(True, "tsa", True, ""), ("tsa?", False))

    def test_first_tone_requires_auto_and_value(self):
        self.assertEqual(first_tone({"tone_status": "auto", "tone_str": "35"}), "35")
        self.assertEqual(first_tone({"tone_status": "low", "tone_str": "35"}), "待核")
        self.assertEqual(first_tone({"tone_status": "auto", "tone_str": ""}), "待核")
        self.assertEqual(first_tone(None), "待核")

    def test_status_from_sides_and_summary(self):
        self.assertEqual(status_from_sides(True, True), STATUS_FULL)
        self.assertEqual(status_from_sides(True, True, has_uncertain=True), STATUS_FULL_UNCERTAIN)
        self.assertEqual(status_from_sides(True, False), STATUS_CN_NO_IPA)
        self.assertEqual(status_from_sides(False, True), STATUS_NO_CN_IPA)
        self.assertEqual(status_from_sides(False, False), STATUS_NONE)
        self.assertTrue(is_full_auto(STATUS_FULL))
        self.assertTrue(is_full_auto(STATUS_FULL_UNCERTAIN))
        self.assertFalse(is_full_auto(STATUS_NONE))
        self.assertEqual(summarize_statuses([STATUS_FULL, STATUS_FULL, STATUS_NONE]), {STATUS_FULL: 2, STATUS_NONE: 1})

    def test_tone_sort_key_numeric_then_pending_last(self):
        tones = ["待核", "55", "21-35", "21", "35", "23"]
        self.assertEqual(sorted(tones, key=tone_sort_key), ["21", "21-35", "23", "35", "55", "待核"])

    def test_syllable_index_groups_and_filters(self):
        rows = [
            {"entry_id": "a", "页数": 12, "首字音节": "fan"},
            {"entry_id": "b", "页数": 8, "首字音节": "fan"},
            {"entry_id": "c", "页数": 9, "首字音节": "fei"},
            {"entry_id": "d", "页数": 10, "首字音节": ""},
            {"entry_id": "e", "页数": 11, "首字音节": "tsi"},
        ]
        tones = {"a": "21", "b": "21", "c": "21", "d": "22", "e": "待核"}
        result = build_syllable_index(rows, tones)
        self.assertEqual(result, [("fan", "21", [8, 12]), ("fei", "21", [9])])

    def test_review_priority(self):
        self.assertEqual(classify_review_priority(True, "35", STATUS_FULL)[0], "P3")
        self.assertEqual(classify_review_priority(True, "35", STATUS_FULL_UNCERTAIN)[0], "P3")
        self.assertEqual(classify_review_priority(False, "待核", STATUS_CN_NO_IPA)[0], "P1")
        self.assertEqual(classify_review_priority(True, "待核", STATUS_CN_NO_IPA)[0], "P1")
        self.assertEqual(classify_review_priority(True, "35", STATUS_CN_NO_IPA)[0], "P2")
        code, focus = classify_review_priority(False, "待核", STATUS_NONE)
        self.assertEqual(code, "P1")
        self.assertIn("首字音节缺", focus)
        self.assertIn("首调待核", focus)


if __name__ == "__main__":
    unittest.main()
