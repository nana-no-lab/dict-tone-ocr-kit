# -*- coding: utf-8 -*-
"""Dump first components of every band; check bracket signature."""
from pathlib import Path
import cv2
import numpy as np
import json

HERE = Path(__file__).resolve().parent
PAGE = HERE.parent / "pages" / "body5.png"
im = cv2.imdecode(np.fromfile(PAGE, np.uint8), cv2.IMREAD_GRAYSCALE)
bands = json.load(open(HERE / "debug" / "_bands_clean.json"))
cols = {"L": (55, 568), "R": (590, 1100)}
for name, rr in bands.items():
    x0, x1 = cols[name]
    print("==", name)
    for k, (a, b) in enumerate(rr):
        sub = (im[a:b + 1, x0:x1] < 170).astype(np.uint8)
        n, lab, stats, cent = cv2.connectedComponentsWithStats(sub, 8)
        comps = []
        for i in range(1, n):
            x, y, w, h, area = [int(v) for v in stats[i]]
            if area >= 3:
                comps.append((x0 + x, a + y, w, h, area))
        comps.sort()
        print("%02d [%d..%d] n=%2d first:" % (k, a, b, len(comps)), " ".join("(%d,%d,%d,%d,a%d)" % c[:5] for c in comps[:4]))
        if k in (1,) or (name == "R" and k == 1):
            print("   all:", " ".join("(%d,%d,%d,%d,a%d)" % c[:5] for c in comps))
