# -*- coding: utf-8 -*-
"""Clean line bands after removing rules; dump comps of sample lines."""
from pathlib import Path
import cv2
import numpy as np
import json

HERE = Path(__file__).resolve().parent
PAGE = HERE.parent / "pages" / "body5.png"
im = cv2.imdecode(np.fromfile(PAGE, np.uint8), cv2.IMREAD_GRAYSCALE)
H, W = im.shape
ink = (im < 170).astype(np.uint8)

# mask out rules
rules = np.zeros_like(ink)
rules[150:170, :] = 1
rules[195:1712, 568:590] = 1
body = ink.copy()
body[rules > 0] = 0
body[:190] = 0
body[1720:] = 0

cols = {"L": (55, 568), "R": (590, 1100)}
bands = {}
for name, (x0, x1) in cols.items():
    row = body[:, x0:x1].sum(axis=1)
    on = (row >= 2)
    # close small gaps <= 4
    runs = []
    i = 0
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
        if merged and r[0] - merged[-1][1] <= 4:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    rr = [(a, b) for a, b in merged if b - a >= 8]
    bands[name] = rr
    print(name, len(rr), "bands")
    for k, (a, b) in enumerate(rr):
        xs = np.where(body[a:b + 1, x0:x1].sum(axis=0) > 0)[0]
        print("  %02d y=%4d..%4d h=%2d x=%4d..%4d" % (k, a, b, b - a + 1, x0 + xs[0], x0 + xs[-1]))
json.dump(bands, open(HERE / "debug" / "_bands_clean.json", "w"))

# components in first left band
def dump_comps(name, a, b, x0, x1, thr=170):
    sub = (im[a:b + 1, x0:x1] < thr).astype(np.uint8)
    n, lab, stats, cent = cv2.connectedComponentsWithStats(sub, 8)
    comps = []
    for i in range(1, n):
        x, y, w, h, area = [int(v) for v in stats[i]]
        if area < 3:
            continue
        comps.append((x0 + x, a + y, w, h, area))
    comps.sort()
    print(name, "band", a, b, "comps", len(comps))
    for c in comps:
        print("   x=%4d y=%4d w=%3d h=%2d area=%4d" % c)
    return comps

for name in ("L", "R"):
    a, b = bands[name][0]
    dump_comps(name + " first", a, b, *cols[name])
