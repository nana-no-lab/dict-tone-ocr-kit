# -*- coding: utf-8 -*-
"""For each detected head line: list comps after close bracket with geometry."""
from pathlib import Path
import cv2
import numpy as np
import json

HERE = Path(__file__).resolve().parent
PAGE = HERE.parent / "pages" / "body5.png"
im = cv2.imdecode(np.fromfile(PAGE, np.uint8), cv2.IMREAD_GRAYSCALE)
bands = json.load(open(HERE / "debug" / "_bands_clean.json"))
cols = {"L": (55, 568), "R": (590, 1100)}

def comps_of(name, k, thr=170):
    a, b = bands[name][k]
    x0, x1 = cols[name]
    sub = (im[a:b + 1, x0:x1] < thr).astype(np.uint8)
    n, lab, stats, cent = cv2.connectedComponentsWithStats(sub, 8)
    comps = []
    for i in range(1, n):
        x, y, w, h, area = [int(v) for v in stats[i]]
        if area >= 3:
            comps.append((x0 + x, a + y, w, h, area))
    comps.sort()
    return comps

def is_tall_thin(c):
    x, y, w, h, a = c
    return w <= 10 and h >= 25

heads = []
for name, rr in bands.items():
    for k, (a, b) in enumerate(rr):
        cs = comps_of(name, k)
        if not cs:
            continue
        c0 = cs[0]
        if is_tall_thin(c0) and c0[4] >= 120 and 5 <= c0[2] <= 10 and 25 <= c0[3] <= 31:
            # find closing bracket: next tall thin comp within first 10 comps
            close_idx = None
            for j in range(1, min(len(cs), 12)):
                if is_tall_thin(cs[j]) and cs[j][4] >= 90:
                    close_idx = j
                    break
            heads.append((name, k, a, b, close_idx, cs))

print("heads:", len(heads))
for name, k, a, b, ci, cs in heads:
    print("==", name, k, "y=%d..%d" % (a, b), "close_idx", ci, "open", cs[0], "close", cs[ci] if ci is not None else None)
    if ci is None:
        continue
    rest = cs[ci + 1:]
    print("   " + " ".join("(x%d y%d w%d h%d a%d)" % c for c in rest[:34]))
print("head index:", [(n, k) for n, k, *_ in heads])
