# -*- coding: utf-8 -*-
"""Inspect vertical rules, connected components, and clean line bands of body5."""
from pathlib import Path
import cv2
import numpy as np
import json

HERE = Path(__file__).resolve().parent
PAGE = HERE.parent / "pages" / "body5.png"
im = cv2.imdecode(np.fromfile(PAGE, np.uint8), cv2.IMREAD_GRAYSCALE)
H, W = im.shape
ink = (im < 170).astype(np.uint8)

# long vertical structures
vert = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((60, 1), np.uint8))
n, lab, stats, cent = cv2.connectedComponentsWithStats(vert, 8)
print("vertical structures:")
for i in range(1, n):
    x, y, w, h, a = stats[i]
    if h >= 40:
        print("  x=%d..%d y=%d..%d h=%d w=%d area=%d" % (x, x + w - 1, y, y + h - 1, h, w, a))
horiz = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, 80), np.uint8))
n, lab, stats, cent = cv2.connectedComponentsWithStats(horiz, 8)
print("horizontal structures:")
for i in range(1, n):
    x, y, w, h, a = stats[i]
    if w >= 60:
        print("  x=%d..%d y=%d..%d w=%d h=%d" % (x, x + w - 1, y, y + h - 1, w, h))

# ink column profile inside body rows
prof = ink[190:1720].sum(axis=0)
print("column profile ranges (x: count), nonzero near center:")
for x in range(540, 620):
    if prof[x] > 0:
        print(x, int(prof[x]), end="; ")
print()
for x in range(1050, 1130):
    if prof[x] > 0:
        print(x, int(prof[x]), end="; ")
print()
