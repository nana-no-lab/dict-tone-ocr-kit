# -*- coding: utf-8 -*-
"""Probe RapidOCR 3.x (PP-OCRv6 small rec) in rec-only mode on page-5 inner word crops."""
import json, re, time
import cv2
import numpy as np
from rapidocr import RapidOCR
from layout_lib import load_page, detect_heads, HERE
from reading_labels import VISUAL_WORD

im = load_page()
heads, _ = detect_heads(im)
eng = RapidOCR(params={"Global.use_det": False, "Global.use_cls": False, "Global.log_level": "error", "Global.text_score": 0.0})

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
        out = eng(rgb)
        txts = out.txts or ()
        scores = out.scores or ()
        txt = "|".join(txts)
        sc = max([float(s) for s in scores], default=0.0)
        row[tag] = [norm(txt), round(sc, 4), txt]
    rows.append(row)
    print("%02d gold=%-5s " % (r["no"], row["gold"]) + "  ".join("%s=%s(%.2f)" % (k, row[k][0], row[k][1]) for k in ["p0_s2", "p0_s3", "p0_s4", "pad6_s2", "pad6_s3", "pad10_s2"]), flush=True)
json.dump(rows, open(HERE / "debug" / "_probe_rapidocr6.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for k in ["p0_s2", "p0_s3", "p0_s4", "pad6_s2", "pad6_s3", "pad10_s2"]:
    ok = sum(row[k][0] == row["gold"] for row in rows)
    okn = sum(row[k][0] == row["gold"] for row in rows if row["no"] not in {4, 11, 26})
    print("strict", k, ok, "/29 ; non-uncertain", okn, "/26")
