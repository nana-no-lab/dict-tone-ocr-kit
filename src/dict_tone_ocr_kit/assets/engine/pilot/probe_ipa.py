# -*- coding: utf-8 -*-
"""Probe EasyOCR on isolated IPA regions; save IPA strips for inspection."""
from pathlib import Path
import cv2
import numpy as np
import easyocr
from layout_lib import load_page, detect_heads, HERE

im = load_page()
heads, bands = detect_heads(im)
OUT = HERE / "debug"
reader = easyocr.Reader(["en"], gpu=False, verbose=False)
ALLOW = "abcdefghijklmnopqrstuvwxyzɔɐɛœŋɵɤɪʊʌəɜɑɒɨʉɯæɚɝɹʔθðʃʒχʁ'ː"
for r in heads:
    a, b = r["y0"], r["y1"]
    x0, x1 = r["ipa_region"]
    crop = im[a:b + 1, x0:x1]
    # tighten vertical
    updir = cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
    cv2.imencode(".png", updir)[1].tofile(str(OUT / ("ipa_%02d.png" % r["no"])))
    outputs = []
    for scale in (2, 3):
        up = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        up = cv2.copyMakeBorder(up, 16, 16, 16, 16, cv2.BORDER_CONSTANT, value=255)
        rgb = cv2.cvtColor(up, cv2.COLOR_GRAY2RGB)
        for tag, kw in (("plain", {}), ("allow", {"allowlist": ALLOW.replace(" ", "")})):
            out = reader.readtext(rgb, detail=1, paragraph=False, mag_ratio=1.0, **kw)
            txt = "|".join(str(o[1]) for o in out)
            cf = max([float(o[2]) for o in out], default=0.0)
            outputs.append("%s_s%d=%r(%.2f)" % (tag, scale, txt, cf))
    print("%02d %s[%d..%d] %s" % (r["no"], r["col"], x0, x1, " ".join(outputs)), flush=True)
