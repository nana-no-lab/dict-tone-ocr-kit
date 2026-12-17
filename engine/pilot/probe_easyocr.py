# -*- coding: utf-8 -*-
"""Probe EasyOCR on head lines (Chinese word, IPA). No old outputs used."""
from pathlib import Path
import sys, time, json
import cv2
import numpy as np
from PIL import Image
import easyocr

HERE = Path(__file__).resolve().parent
PAGE = HERE.parent / "pages" / "body5.png"
im = cv2.imdecode(np.fromfile(PAGE, np.uint8), cv2.IMREAD_GRAYSCALE)
rgb = cv2.cvtColor(im, cv2.COLOR_GRAY2RGB)

t0 = time.time()
reader = easyocr.Reader(["ch_sim", "en"], gpu=False, verbose=False)
print("reader loaded %.1fs" % (time.time() - t0), flush=True)

# Line 1: left head 打河 at y=244..275, x=71..280 (IPA to ~262)
# right head 打鸡 y=238..268 x=594..797
samples = {"L_dahe": (65, 240, 300, 282), "R_daji": (590, 234, 800, 276)}
for name, (x0, y0, x1, y1) in samples.items():
    crop = rgb[y0:y1, x0:x1]
    for scale in (1, 2, 3, 4):
        c = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        t = time.time()
        out = reader.readtext(c, detail=1, paragraph=False, mag_ratio=1.0)
        print(name, "scale", scale, "%.2fs" % (time.time() - t), out, flush=True)
