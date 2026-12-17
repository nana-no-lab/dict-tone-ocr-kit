"""Geometry rules for parsing headline brackets and locating the IPA/definition boundary.

Glyphs are ``(x, y, w, h, ink_area)`` tuples in image pixels, as produced by merging
connected components of a scanned text line. The helpers are pure and independent of
any OCR engine or book-specific data.
"""
from __future__ import annotations

Glyph = tuple[int, int, int, int, int]


def _is_noise_speck(g: Glyph) -> bool:
    _, _, w, h, area = g
    return w <= 4 and h <= 4 and area < 25


def find_opening_bracket_index(glyphs: list[Glyph]) -> int | None:
    """Return the index of an opening-bracket glyph, skipping tiny leading scan noise.

    An opening bracket is narrow, tall and has enough ink area.
    """
    for i, (x, y, w, h, area) in enumerate(glyphs):
        if _is_noise_speck(glyphs[i]):
            continue
        if 4 <= w <= 11 and h >= 24 and area >= 80:
            return i
        return None
    return None


def _closed_candidates(glyphs: list[Glyph], start: int, max_width: int) -> list[tuple[int, int]]:
    gx, gy, gw, gh, gar = glyphs[start]
    out: list[tuple[int, int]] = []
    for j in range(start + 1, len(glyphs)):
        x, y, w, h, area = glyphs[j]
        if 4 <= w <= max_width and h >= 24 and area >= 80 and abs(y - gy) <= 6:
            right = x + w
            if j + 1 < len(glyphs) and glyphs[j + 1][0] < right:
                continue
            out.append((j, right))
    return out


def find_close_bracket_candidates(glyphs: list[Glyph], allow_wide: bool = False) -> list[tuple[int, int]]:
    """Find closing-bracket candidates after the opening bracket.

    Strict candidates have width 4..11. A wider closing bracket (width up to 12) is
    accepted only when strict candidates are absent and ``allow_wide=True``.
    Returns ``(glyph_index, right_edge_x)`` pairs.
    """
    start = find_opening_bracket_index(glyphs)
    if start is None:
        return []
    cands = _closed_candidates(glyphs, start, 11)
    if not cands and allow_wide:
        cands = _closed_candidates(glyphs, start, 12)
    return cands


def select_close_candidate(cands: list[tuple[int, int]], estimate_x: int | float | None = None) -> tuple[int, int] | None:
    """Pick the closing-bracket candidate nearest to the OCR estimate (or the first one)."""
    if not cands:
        return None
    if estimate_x is None:
        return cands[0]
    return min(cands, key=lambda c: abs(c[1] - estimate_x))


def recover_tiny_ipa_end(glyphs: list[Glyph], close_index: int, line_x1: int) -> tuple[int, Glyph | None, str]:
    """Recover the IPA end when a tall IPA letter/parenthesis was mistaken for the definition.

    Called when the original IPA region is narrower than 12px. A real definition starts at a
    Chinese-sized glyph at least 25px right of the closing bracket: width 18..32, height >= 21,
    ink area >= 150. Within the next three glyphs there must be a large companion glyph
    (width >= 18, height >= 17, area >= 150) no more than 25px to its right. This skips tall
    IPA letters close to the bracket and merged wide IPA clusters.

    Returns ``(definition_x, definition_glyph, mode)``. If no such pair exists, the region is
    extended to the end of the line; the returned glyph is then ``None``.
    """
    cr = int(glyphs[close_index][0] + glyphs[close_index][2])

    def candidate(g: Glyph) -> bool:
        x, _, w, h, area = g
        return x - cr >= 25 and 18 <= w <= 32 and h >= 21 and area >= 150

    def companion(g: Glyph) -> bool:
        _, _, w, h, area = g
        return w >= 18 and h >= 17 and area >= 150

    for k in range(close_index + 1, len(glyphs)):
        if not candidate(glyphs[k]):
            continue
        x, _, w, _, _ = glyphs[k]
        for m in range(k + 1, min(len(glyphs), k + 4)):
            if not companion(glyphs[m]):
                continue
            gap = glyphs[m][0] - (x + w)
            if 0 <= gap <= 25:
                return int(x), glyphs[k], "tiny-cjk-run"
    return int(line_x1) + 1, None, "tiny-line-end"
