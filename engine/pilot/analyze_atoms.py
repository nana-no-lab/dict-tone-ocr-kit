# -*- coding: utf-8 -*-
"""Print detailed comp tables (y offset, dims, ToneGlyph) for selected head tokens."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from layout_lib import load_page, detect_heads, HERE

sys.path.insert(0, str(HERE.parent.parent / "ToneGlyph"))
from toneglyph import ToneGlyph

im = load_page()
heads, _ = detect_heads(im)
tg = ToneGlyph()
for r in heads:
    a, b = r["y0"], r["y1"]
    x0, x1 = r["ipa_region"]
    cs = [c for c in r["comps"] if x0 - 2 <= c[0] < x1]
    print("== %02d band a=%d" % (r["no"], a))
    for c in cs:
        cx, cy, cw, ch, ca = c
        pred = tg.predict_crops([Image.fromarray(im[cy:cy + ch, cx:cx + cw], "L")])[0]
        print("   x%-4d y%+3d w%-2d h%-2d a%-3d  %s %.3f" % (cx, cy - a, cw, ch, ca, pred.label, pred.confidence))
