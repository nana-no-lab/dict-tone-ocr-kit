# -*- coding: utf-8 -*-
"""Probe the two hard tone cases: (6,2) low-conf separate atom; (26,3) merged atom."""
import sys
import cv2
import numpy as np
from PIL import Image
from layout_lib import load_page, detect_heads, HERE, INK_T

sys.path.insert(0, str(HERE.parent.parent / "ToneGlyph"))
from toneglyph import ToneGlyph, prepare_glyph

im = load_page()
heads, _ = detect_heads(im)
tg = ToneGlyph()

def show(tag, arr):
    # arr is white-bg dark-ink gray crop (uint8)
    for upd in (False, True):
        if upd:
            a = cv2.resize(arr, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
        else:
            a = arr
        try:
            p = tg.predict_crops([Image.fromarray(a, "L")])[0]
            print("%s upd=%-5s -> %s %.4f second=%s %.3f" % (tag, upd, p.label, p.confidence, p.second_label, p.second_probability))
        except Exception as e:
            print(tag, "ERR", e)

# --- case 06.2: exact token x271-312 y810-841, rightmost atom x302 w11 h10
print("== case 06.2 token ku+tone")
# Try extending crop window rightward/upward around atom because h=10 may be truncated top/bottom
for (x0, y0, x1, y1) in [(302, 810 + 10, 302 + 11, 810 + 27), (300, 810 + 8, 315, 810 + 27), (298, 808, 316, 846)]:
    print(" window", x0, y0, x1, y1)
    show("  win", im[y0:y1, x0:x1])
# Full token crop sliced by rightmost widths
print(" rightmost-k slices of full token:")
for k in (10, 11, 12, 13, 14, 15, 16):
    arr = im[810:842, 313 - k:313]
    show("  k%d" % k, arr)
# check with ink thresholds
print(" threshold sensitivity on full atom region:")
for t in (120, 140, 150, 160, 180, 200):
    arr = im[818:842, 298:316]
    try:
        tile = prepare_glyph(arr, ink_threshold=t)
        p = tg.predict_canonical(tile[None])[0]
        print("  thr%d -> %s %.4f second=%s n_ink=%d" % (t, p.label, p.confidence, p.second_label, int((tile > 40).sum())))
    except Exception as e:
        print("  thr", t, "ERR", e)

# --- case 26.3: token x842-888 y1325-1355, merged comp x851..888 w38
print("== case 26.3 token teŋ+tone merged")
for k in (8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18):
    # take rightmost k cols of token bbox, full band height
    arr = im[1325:1356, 842 + 47 - k:842 + 47]
    show("  rightmost k=%d (x%d..888)" % (k, 889 - k), arr)
# fixed band, also try vertical tight only around comp
print(" merged comp only rightmost-k:")
for k in (10, 11, 12, 13, 14, 15):
    arr = im[1325:1356, 889 - k:889]
    show("  k=%d" % k, arr)
# save zoom
for name, (x0, x1, y0, y1) in {"edge_06_2": (265, 318, 805, 846), "edge_26_3": (838, 892, 1320, 1360)}.items():
    c = im[y0:y1, x0:x1]
    cv2.imencode(".png", cv2.resize(c, None, fx=8, fy=8, interpolation=cv2.INTER_LANCZOS4))[1].tofile(str(HERE / "debug" / (name + ".png")))
