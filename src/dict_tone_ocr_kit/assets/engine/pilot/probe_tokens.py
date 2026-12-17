# -*- coding: utf-8 -*-
"""Segment IPA region into space-delimited syllable tokens (x-projection gaps),
list connected comps per token, and run ToneGlyph zero-shot on each atom."""
from pathlib import Path
import sys, json
import cv2
import numpy as np
from PIL import Image
from layout_lib import load_page, detect_heads, INK_T, comps_in, HERE

sys.path.insert(0, str(HERE.parent.parent / "ToneGlyph"))
from toneglyph import ToneGlyph

im = load_page()
heads, _ = detect_heads(im)
tg = ToneGlyph()


def tokenize(im, a, b, x0, x1, gap_split=12):
    ink = (im[a:b + 1, x0:x1] < INK_T)
    col = ink.any(axis=0)
    xs = np.where(col)[0]
    runs = []
    for x in xs:
        if runs and x <= runs[-1][1] + 1:
            runs[-1][1] = x
        else:
            runs.append([int(x), int(x)])
    # merge runs with gap < gap_split into tokens
    toks = []
    for u, v in runs:
        if toks and (u - toks[-1][1] - 1) < gap_split:
            toks[-1][1] = v
        else:
            toks.append([u, v])
    return [(x0 + u, x0 + v) for u, v in toks], runs


allrows = []
for r in heads:
    a, b = r["y0"], r["y1"]
    x0, x1 = r["ipa_region"]
    toks, runs = tokenize(im, a, b, x0, x1)
    cs = [c for c in r["comps"] if c[0] >= x0 - 2 and c[0] < x1]
    print("== %02d %s tokens=%d" % (r["no"], r["col"], len(toks)))
    for ti, (tx0, tx1) in enumerate(toks):
        tcs = [c for c in cs if c[0] + c[2] / 2 >= tx0 - 1 and c[0] + c[2] / 2 <= tx1 + 1]
        atoms = []
        for (cx, cy, cw, ch, ca) in tcs:
            crop = Image.fromarray(im[cy:cy + ch, cx:cx + cw], "L")
            try:
                pred = tg.predict_crops([crop])[0]
                s = "%s:%.2f" % (pred.label, pred.confidence)
            except Exception as e:
                s = "ERR"
            atoms.append("%dx%d@%d=%s" % (cw, ch, cx, s))
        print("   T%d x%d-%d: %s" % (ti + 1, tx0, tx1, " | ".join(atoms)))
