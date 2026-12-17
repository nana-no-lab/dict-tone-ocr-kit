# -*- coding: utf-8 -*-
"""Probe RapidOCR (PP-OCRv3 rec, local ONNX) on page-5 inner headword crops, several inputs."""
import json, re, time
import cv2
import numpy as np
from rapidocr_onnxruntime import RapidOCR
from layout_lib import load_page, detect_heads, HERE
from reading_labels import VISUAL_WORD

im = load_page()
heads, _ = detect_heads(im)
ocr = RapidOCR(use_text_det=False, use_angle_cls=False, text_score=0.0)
print("use_text_det", ocr.use_text_det)

def parse(out):
    vals = []
    for x in out or []:
        # rec-only output rows: [box, text, score] as in list; tolerate [text, score]
        if len(x) >= 3 and isinstance(x[1], str):
            vals.append((x[1], float(x[2])))
        elif len(x) == 2 and isinstance(x[0], str):
            vals.append((x[0], float(x[1])))
    return vals

def norm(s):
    return re.sub(r"[^\u4e00-\u9fff□]", "", s)

rows = []
for r in heads:
    a, b = r["y0"], r["y1"]
    ix0, iy0, ix1, iy1 = r["inner_box"]
    inner = im[a - 1:b + 2, ix0:ix1]
    row = {"no": r["no"], "gold": VISUAL_WORD[r["no"]]}
    for tag, (pad, fx) in {"p0_s2": (0, 2), "p0_s3": (0, 3), "p0_s4": (0, 4), "pad6_s2": (6, 2), "pad6_s3": (6, 3), "pad10_s2": (10, 2)}.items():
        c = cv2.copyMakeBorder(inner, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255) if pad else inner
        c = cv2.resize(c, None, fx=fx, fy=fx, interpolation=cv2.INTER_CUBIC)
        rgb = cv2.cvtColor(c, cv2.COLOR_GRAY2RGB)
        out, _ = ocr(rgb)
        vals = parse(out)
        txt = "|".join(t for t, s in vals)
        sc = max([s for t, s in vals], default=0.0)
        row[tag] = [norm(txt), round(sc, 4), txt]
    rows.append(row)
    print("%02d gold=%-5s " % (r["no"], row["gold"]) + "  ".join("%s=%s(%.2f)" % (k, row[k][0], row[k][1]) for k in ["p0_s2", "p0_s3", "p0_s4", "pad6_s2", "pad6_s3", "pad10_s2"]), flush=True)
json.dump(rows, open(HERE / "debug" / "_probe_rapidocr.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for k in ["p0_s2", "p0_s3", "p0_s4", "pad6_s2", "pad6_s3", "pad10_s2"]:
    ok = sum(row[k][0] == row["gold"] for row in rows)
    okn = sum(row[k][0] == row["gold"] for row in rows if row["no"] not in {4, 11, 26})
    print("strict", k, ok, "/29 ; non-uncertain", okn, "/26")
