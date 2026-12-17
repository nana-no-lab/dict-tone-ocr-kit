# -*- coding: utf-8 -*-
"""Layout-adaptive variant of layout_lib for adjacent body pages (rules/columns detected, not hard-coded).

Only page renders are used. Headword/bracket signature and IPA/definition boundary rules are the same as pilot round 1.
"""
from __future__ import annotations
from pathlib import Path
import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
import os as _os
PAGES = Path(_os.environ.get("DICTOCR_PAGES_DIR") or (HERE.parent / "pages"))
INK_T = 170


def load_image(path_or_name):
    p = PAGES / path_or_name if not Path(path_or_name).is_absolute() else Path(path_or_name)
    im = cv2.imdecode(np.fromfile(str(p), np.uint8), cv2.IMREAD_GRAYSCALE)
    if im is None:
        raise FileNotFoundError(str(p))
    return im


def detect_rules(im, thr=INK_T):
    ink = (im < thr).astype(np.uint8)
    H, W = im.shape
    vert = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((60, 1), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(vert, 8)
    vcands = []
    for i in range(1, n):
        x, y, w, h, a = [int(v) for v in stats[i]]
        # central vertical column rule: tall and located in middle 35-65% page width
        if h >= 700 and W * 0.35 <= x <= W * 0.65:
            vcands.append((a, x, y, w, h))
    if not vcands:
        raise RuntimeError("vertical column rule not found")
    vcands.sort(reverse=True)
    _, vx, vy, vw, vh = vcands[0]
    horiz = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, 80), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(horiz, 8)
    hcands = []
    for i in range(1, n):
        x, y, w, h, a = [int(v) for v in stats[i]]
        if w >= 600 and 80 <= y <= 260:
            hcands.append((w, x, y, w, h))
    hcands.sort(reverse=True)
    _, hx, hy, hw, hh = hcands[0]
    return {"vert": (vx, vy, vw, vh), "horiz": (hx, hy, hw, hh)}


def clean_body_auto(im, rules, thr=INK_T):
    H, W = im.shape
    body = (im < thr).astype(np.uint8)
    vx, vy, vw, vh = rules["vert"]
    hx, hy, hw, hh = rules["horiz"]
    body[max(0, vy - 3):min(H, vy + vh + 3), max(0, vx - 3):min(W, vx + vw + 3)] = 0
    body[max(0, hy - 3):min(H, hy + hh + 3), :] = 0
    # blank outside text body: above rule, footer
    body[:hy + hh + 12, :] = 0
    body[min(H, max(vy + vh, hy + hh) + 20):, :] = 0
    return body


def column_ranges(im, rules, body, thr=INK_T):
    """Return ({'L':(x0,x1),'R':(x0,x1)}, (y0,y1)) from ink extents after rules are removed."""
    H, W = im.shape
    ys = np.where(body.any(axis=1))[0]
    y0, y1 = int(ys[0]), int(ys[-1])
    prof = body[y0:y1 + 1, :].sum(axis=0)
    xs = np.where(prof > 0)[0]
    runs = []
    for x in xs:
        if runs and x <= runs[-1][1] + 20:
            runs[-1][1] = int(x)
        else:
            runs.append([int(x), int(x)])
    runs = [r for r in runs if r[1] - r[0] > 50]
    if len(runs) != 2:
        raise RuntimeError("expected two ink column runs, found %r" % (runs,))
    return {"L": (max(0, runs[0][0] - 3), runs[0][1] + 3), "R": (runs[1][0] - 3, min(W - 1, runs[1][1] + 3))}, (y0, y1)


def find_bands(body, cols, min_rows=2, gap=4, min_h=8, y_lo=None, y_hi=None):
    H = body.shape[0]
    if y_lo is None: y_lo = 0
    if y_hi is None: y_hi = H
    out = {}
    for name, (x0, x1) in cols.items():
        row = body[:, x0:x1 + 1].sum(axis=1)
        on = row >= min_rows
        on[:y_lo] = False; on[y_hi:] = False
        runs, i = [], 0
        while i < H:
            if on[i]:
                j = i
                while j < H and on[j]:
                    j += 1
                runs.append([i, j - 1]); i = j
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
    sub = (im[a:b + 1, x0:x1 + 1] < thr).astype(np.uint8)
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


def parse_line(im, name, k, a, b, cols, cs=None):
    if cs is None:
        cs = comps_in(im, a, b, cols[name][0], cols[name][1])
    rec = {"col": name, "band": k, "y0": a, "y1": b, "comps": cs, "is_head": False}
    if cs and is_open_bracket(cs[0]):
        ci = None
        for j in range(1, min(len(cs), 12)):
            if is_close_bracket(cs[j]):
                ci = j; break
        if ci is not None:
            op, cl = cs[0], cs[ci]
            rec.update(is_head=True, open=op, close=cl, close_idx=ci,
                       word_box=(op[0], op[1], cl[0] + cl[2], op[1] + op[3] + 1),
                       inner_box=(op[0] + op[2] + 1, op[1], cl[0], op[1] + op[3] + 1))
            rest = cs[ci + 1:]
            j0 = None
            for j, c in enumerate(rest):
                x, y, w, h, ar = c
                if (y - a) <= 7 and h >= 22 and w >= 12:
                    j0 = j; break
            if j0 is None:
                br = (rest[-1][0] + rest[-1][2] + 1) if rest else cl[0] + cl[2]
            else:
                first_x = rest[j0][0]
                j = j0 - 1
                while j >= 0:
                    prev = rest[j]
                    if first_x - (prev[0] + prev[2]) <= 13:
                        first_x = prev[0]; j -= 1
                    else:
                        break
                br = first_x
            rec["def_x"] = int(br)
            rec["ipa_region"] = (int(cl[0] + cl[2]), int(br))
            rec["first_def_comp"] = j0
    return rec


def analyze_page(path_or_name, verbose=False):
    im = load_image(path_or_name)
    rules = detect_rules(im)
    body = clean_body_auto(im, rules)
    cols, (y0, y1) = column_ranges(im, rules, body)
    bands = find_bands(body, cols, y_lo=y0 - 2, y_hi=y1 + 2)
    heads = []
    n = 0
    for name in ("L", "R"):
        for k, (a, b) in enumerate(bands[name]):
            r = parse_line(im, name, k, a, b, cols)
            if r["is_head"]:
                n += 1; r["no"] = n; heads.append(r)
    if verbose:
        print(Path(str(path_or_name)).name, "rules", rules, "cols", cols, "body_y", (y0, y1), "bands", {k: len(v) for k, v in bands.items()}, "heads", len(heads))
    return {"im": im, "rules": rules, "cols": cols, "body_y": (y0, y1), "bands": bands, "heads": heads}


if __name__ == "__main__":
    for fn in ["body5.png", "pdf53_printed6.png", "pdf54_printed7.png"]:
        pg = analyze_page(fn, verbose=True)
        for r in pg["heads"]:
            print("  %02d %s band%02d y%d..%d word%s ipa%s defx%d" % (r["no"], r["col"], r["band"], r["y0"], r["y1"], r["word_box"], r["ipa_region"], r["def_x"]))
