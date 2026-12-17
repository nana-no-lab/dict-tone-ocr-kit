import unittest

from dict_tone_ocr_kit.geometry import (
    find_close_bracket_candidates,
    find_opening_bracket_index,
    recover_tiny_ipa_end,
    select_close_candidate,
)


class GeometryTests(unittest.TestCase):
    def test_opening_bracket_after_noise(self):
        glyphs = [(0, 0, 1, 3, 3), (3, 0, 8, 28, 139), (16, 2, 23, 25, 301)]
        self.assertEqual(find_opening_bracket_index(glyphs), 1)

    def test_close_candidates_strict_and_wide(self):
        glyphs = [
            (0, 0, 8, 28, 140),      # opening bracket
            (10, 2, 22, 25, 300),    # headword glyph
            (40, 0, 8, 28, 150),     # strict closing bracket
            (60, 2, 24, 24, 300),
        ]
        strict = find_close_bracket_candidates(glyphs)
        self.assertEqual(strict, [(2, 48)])
        self.assertEqual(select_close_candidate(strict, 46), (2, 48))

        wide = [
            (0, 0, 8, 28, 140),
            (40, 0, 12, 27, 153),    # widened closing bracket
            (65, 2, 24, 24, 300),
        ]
        self.assertEqual(find_close_bracket_candidates(wide), [])
        self.assertEqual(find_close_bracket_candidates(wide, allow_wide=True), [(1, 52)])

    def test_recover_tiny_ipa_skips_tall_ipa_and_small_tone(self):
        cr = 100
        glyphs = [
            (92, 10, 8, 28, 150),    # closing bracket index 0, right edge 100
            (105, 12, 21, 22, 191),  # tall IPA letter, rel 5 -> skip
            (129, 20, 12, 14, 75),   # small tone mark
            (158, 12, 25, 26, 506),  # first CJK glyph, rel 58
            (188, 15, 24, 23, 189),  # companion CJK glyph
        ]
        x, glyph, mode = recover_tiny_ipa_end(glyphs, 0, 500)
        self.assertEqual(x, 158)
        self.assertEqual(glyph, (158, 12, 25, 26, 506))
        self.assertEqual(mode, "tiny-cjk-run")
        self.assertEqual(cr, 100)

    def test_recover_line_end_without_cjk_pair(self):
        glyphs = [
            (92, 10, 8, 28, 150),
            (105, 12, 12, 23, 107),  # tall IPA h, rel 5
            (129, 20, 23, 22, 271),  # another IPA glyph, no CJK companion
        ]
        x, glyph, mode = recover_tiny_ipa_end(glyphs, 0, 400)
        self.assertEqual(x, 401)
        self.assertIsNone(glyph)
        self.assertEqual(mode, "tiny-line-end")


if __name__ == "__main__":
    unittest.main()
