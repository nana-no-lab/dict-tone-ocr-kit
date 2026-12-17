# -*- coding: utf-8 -*-
"""Layout primitives for body5: rules removal, columns, line bands, bracket heads,
word/IPA/definition boundary. Input is only the rendered page."""
from pathlib import Path
import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
PAGE = HERE.parent / "pages" / "body5.png"
COLS = {"L": (55, 568), "R": (590, 1100)}
INK_T = 170


def load_page():
    return cv2.imdecode(np.fromfile(PAGE, np.uint8), cv2.IMREAD_GRAYSCALE)


def clean_body(im, thr=INK_T):
    ink = (im < thr).astype(np.uint8)
    rules = np.zeros_like(ink)
    rules[150:170, :] = 1
    rules[195:1712, 568:590] = 1
    body = ink.copy()
    body[rules > 0] = 0
    body[:190] = 0
    body[1720:] = 0
    return body


def find_bands(body, min_rows=2, gap=4, min_h=8):
    H = body.shape[0]
    out = {}
    for name, (x0, x1) in COLS.items():
        row = body[:, x0:x1].sum(axis=1)
        on = row >= min_rows
        runs, i = [], 0
        while i < H:
            if on[i]:
                j = i
                while j < H and on[j]:
                    j += 1
                runs.append([i, j - 1])
                i = j
            else:
                i += 1
        merged = []
        for r in runs:
            if merged and r[0] - merged[-1][1] <= gap:
                merged[-1][1] = r[1]
            else:
                merged.append(r)
        out[name] = [(int(a), int(b)) for a, b in merged if b - a >= min_h]
    return out


def comps_in(im, a, b, x0, x1, thr=INK_T, min_area=3):
    sub = (im[a:b + 1, x0:x1] < thr).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(sub, 8)
    cs = []
    for i in range(1, n):
        x, y, w, h, area = [int(v) for v in stats[i]]
        if area >= min_area:
            cs.append((x0 + x, a + y, w, h, area))
    cs.sort()
    return cs


def is_open_bracket(c):
    x, y, w, h, a = c
    return 5 <= w <= 8 and 26 <= h <= 31 and a >= 120


def is_close_bracket(c):
    x, y, w, h, a = c
    return 5 <= w <= 8 and 26 <= h <= 31 and a >= 130


def parse_line(im, name, k, a, b, cs=None):
    """Returns dict for a line: is_head, bracket boxes, comps."""
    if cs is None:
        cs = comps_in(im, a, b, *COLS[name])
    rec = {"col": name, "band": k, "y0": a, "y1": b, "comps": cs, "is_head": False}
    if cs and is_open_bracket(cs[0]):
        ci = None
        for j in range(1, min(len(cs), 12)):
            if is_close_bracket(cs[j]):
                ci = j
                break
        if ci is not None:
            op, cl = cs[0], cs[ci]
            rec.update(is_head=True, open=op, close=cl, close_idx=ci,
                       word_box=(op[0], op[1], cl[0] + cl[2], op[1] + op[3] + 1),
                       inner_box=(op[0] + op[2] + 1, op[1], cl[0], op[1] + op[3] + 1))
            # boundary IPA/definition
            rest = cs[ci + 1:]
            br = None
            j0 = None
            for j, c in enumerate(rest):
                x, y, w, h, ar = c
                if (y - a) <= 7 and h >= 22 and w >= 12:
                    j0 = j
                    break
            if j0 is None:
                br = (rest[-1][0] + rest[-1][2] + 1) if rest else cl[0] + cl[2]
            else:
                # leftmost x of contiguous pieces belonging to the first def glyph(s)
                first_x = rest[j0][0]
                j = j0 - 1
                while j >= 0:
                    prev = rest[j]
                    if first_x - (prev[0] + prev[2]) <= 13:
                        first_x = prev[0]
                        j -= 1
                    else:
                        break
                br = first_x
            rec["def_x"] = int(br)
            rec["ipa_region"] = (int(cl[0] + cl[2]), int(br))
            rec["first_def_comp"] = j0
    return rec


def detect_heads(im):
    body = clean_body(im)
    bands = find_bands(body)
    heads = []
    n = 0
    for name in ("L", "R"):
        for k, (a, b) in enumerate(bands[name]):
            r = parse_line(im, name, k, a, b)
            if r["is_head"]:
                n += 1
                r["no"] = n
                heads.append(r)
    return heads, bands


if __name__ == "__main__":
    import json
    im = load_page()
    heads, bands = detect_heads(im)
    print("heads", len(heads))
    for r in heads:
        print(r["no"], r["col"], r["band"], "y%d..%d" % (r["y0"], r["y1"]), "word", r["word_box"], "ipa", r["ipa_region"], "def_x", r["def_x"])
