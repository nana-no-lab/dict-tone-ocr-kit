# -*- coding: utf-8 -*-
"""Probe PP-OCRv6 rec-only as a coarse Latin reader of IPA base tokens on pages 5, 6, 7."""
import json, sys, time
import cv2
import numpy as np
from layout_general import analyze_page, HERE
from tokens_generic import extract_tokens
from toneglyph import ToneGlyph
from rapidocr import RapidOCR
from reading_labels import VISUAL_BASE

eng = RapidOCR(params={"Global.use_det": False, "Global.use_cls": False, "Global.log_level": "error", "Global.text_score": 0.0})
tg = ToneGlyph()
allout = {}
for fn in ["body5.png", "pdf53_printed6.png", "pdf54_printed7.png"]:
    pg = analyze_page(fn)
    toks = extract_tokens(pg, tg)
    im = pg["im"]
    rows = []
    for t in toks:
        a, b = t["a"], t["b"]
        x0, x1 = t["base_x0"], t["base_x1"]
        crop = im[a:b + 1, x0:x1 + 1]
        rec = {"no": t["no"], "col": t["col"], "tok": t["tok"], "x0": x0, "x1": x1, "a": a, "b": b, "tone": t["tone_str"], "tone_conf": t["tone_conf"], "tone_status": t["tone_status"], "variants": {}}
        for tag, (pad, fx) in {"p0_s3": (0, 3), "pad6_s3": (6, 3), "pad10_s3": (10, 3), "pad14_s3": (14, 3), "pad8_s4": (8, 4)}.items():
            c = cv2.copyMakeBorder(crop, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255) if pad else crop
            c = cv2.resize(c, None, fx=fx, fy=fx, interpolation=cv2.INTER_CUBIC)
            out = eng(cv2.cvtColor(c, cv2.COLOR_GRAY2RGB))
            txt = "/".join(out.txts or ())
            sc = max([float(s) for s in (out.scores or [])], default=0.0)
            rec["variants"][tag] = [txt, round(sc, 4)]
        rows.append(rec)
    allout[fn] = rows
    print("==", fn, len(rows))
    if fn == "body5.png":
        for rec, gold in zip(rows, VISUAL_BASE):
            print("%02d.%d gold=%-6s" % (rec["no"], rec["tok"], gold), " | ".join("%s=%r(%.2f)" % (k, v[0], v[1]) for k, v in rec["variants"].items()))
json.dump(allout, open(HERE / "debug" / "_probe_ipa_ocr6.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
