# -*- coding: utf-8 -*-
"""Exploration: layout of body5.png -> columns, line bands, zoom crops for inspection."""
from pathlib import Path
import json
import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE / "debug"
OUT.mkdir(exist_ok=True)
PAGE = HERE.parent / "pages" / "body5.png"

im = cv2.imdecode(np.fromfile(PAGE, np.uint8), cv2.IMREAD_GRAYSCALE)
print("shape", im.shape, "dtype", im.dtype, "min/max", im.min(), im.max())
H, W = im.shape
for t in (120, 140, 160, 180, 200, 215):
    print("thr", t, "ink frac", float((im < t).mean()))

# Horizontal projection to find columns: use middle body vertical span
ink = (im < 180).astype(np.uint8)
col = ink[180:1780].sum(axis=0)
# smooth
k = np.ones(9) / 9
cs = np.convolve(col, k, mode="same")
# print runs where colsum low
low = cs < 1.0
runs = []
i = 0
while i < W:
    if low[i]:
        j = i
        while j < W and low[j]:
            j += 1
        runs.append((i, j - 1, int(cs[i:j].max())))
        i = j
    else:
        i += 1
print("empty x runs:", [r for r in runs if r[1] - r[0] > 8])

# Row projection per rough column region
for name, (x0, x1) in {"L": (40, 575), "R": (580, 1110)}.items():
    band = (im[:, x0:x1] < 180)
    row = band.sum(axis=1)
    rows = row > 1
    # runs
    rr = []
    i = 0
    while i < H:
        if rows[i]:
            j = i
            while j < H and rows[j]:
                j += 1
            rr.append((i, j - 1, int(row[i:j].sum())))
            i = j
        else:
            i += 1
    print(name, "raw row runs (len>=3):", [(a, b) for a, b, s in rr if b - a >= 3])
    json.dump(rr, open(OUT / f"_runs_{name}.json", "w"))

# Save zoomed strips for reading: split each column into 3 vertical chunks at 2x
rgb = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
for name, (x0, x1) in {"L": (35, 585), "R": (575, 1120)}.items():
    for k, (y0, y1) in enumerate([(90, 650), (630, 1200), (1180, 1760)]):
        crop = im[y0:y1, x0:x1]
        up = cv2.resize(crop, None, fx=2.2, fy=2.2, interpolation=cv2.INTER_CUBIC)
        cv2.imencode(".png", up)[1].tofile(str(OUT / f"zoom_{name}{k+1}.png"))
print("saved zooms to", OUT)
