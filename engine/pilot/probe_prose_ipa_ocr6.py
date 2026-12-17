# -*- coding: utf-8 -*-
"""Round5: PP-OCRv6 rec-only coarse Latin reading of prose headline IPA BASE tokens (pages 8-11).

Same 5 preprocessing variants as table pages (probe_ipa_ocr6.py). Reads only the base part of each
token (tone atoms excluded when ToneGlyph recognised them); unresolved-tone tokens keep their full
token crop, which is recorded. Output debug/_probe_ipa_ocr6_prose.json.
"""
import json, sys, time
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from prose_lines import load_gray
from rapidocr import RapidOCR

OUT = HERE / "output"; DEBUG = HERE / "debug"
eng = RapidOCR(params={"Global.use_det": False, "Global.use_cls": False, "Global.log_level": "error", "Global.text_score": 0.0})
outj = json.load(open(OUT / "prose_headline_tokens.json", encoding="utf-8"))
allr = json.load(open(OUT / "prose_entries_summary.json", encoding="utf-8"))
rows = []
t0 = time.time()
for i, t in enumerate(outj["tokens"]):
    g = load_gray(allr[str(t["page"])]["source_render"])
    a, b = t["a"], t["b"]; x0, x1 = t["base_x0"], t["base_x1"]
    crop = g[a:b + 1, x0:x1 + 1]
    rec = {"no": t["no"], "page": t["page"], "col": t["col"], "tok": t["tok"], "x0": int(x0), "x1": int(x1),
           "a": int(a), "b": int(b), "tone": t["tone_str"], "tone_conf": round(float(t["tone_conf"]), 4),
           "tone_status": t["tone_status"], "tone_included_in_crop": int(t["tone_status"] == "unresolved"), "variants": {}}
    for tag, (pad, fx) in {"p0_s3": (0, 3), "pad6_s3": (6, 3), "pad10_s3": (10, 3), "pad14_s3": (14, 3), "pad8_s4": (8, 4)}.items():
        c = cv2.copyMakeBorder(crop, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255) if pad else crop
        c = cv2.resize(c, None, fx=fx, fy=fx, interpolation=cv2.INTER_CUBIC)
        out = eng(cv2.cvtColor(c, cv2.COLOR_GRAY2RGB))
        txt = "/".join(out.txts or ())
        sc = max([float(s) for s in (out.scores or [])], default=0.0)
        rec["variants"][tag] = [txt, round(sc, 4)]
    rows.append(rec)
    if (i + 1) % 25 == 0:
        print("probed", i + 1, "/", len(outj["tokens"]), "elapsed %.1fs" % (time.time() - t0), flush=True)
json.dump(rows, open(DEBUG / "_probe_ipa_ocr6_prose.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("wrote", len(rows), "tokens in %.1fs" % (time.time() - t0))
