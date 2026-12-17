# -*- coding: utf-8 -*-
"""Visual reading sheets for Round5 prose headline IPA tokens (pages 8-11).

Purely pixel crops from the original page renders: each entry's IPA region (between closing bracket
and the first definition glyph, from prose_headline_tokens.json) is cropped, upscaled 2x and
labelled with entry_id. Used for independent hand transcription of IPA base/tone gold.
"""
import json, sys
from pathlib import Path
import cv2, numpy as np
from PIL import Image
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from prose_lines import load_gray

OUT = HERE / "output"; DEBUG = HERE / "debug"
outj = json.load(open(OUT / "prose_headline_tokens.json", encoding="utf-8"))
allr = json.load(open(OUT / "prose_entries_summary.json", encoding="utf-8"))
SCALE = 2
per_chunk_px = 1250
for n in (8, 9, 10, 11):
    g = load_gray(allr[str(n)]["source_render"])
    rows = []
    for b in outj["bounds"]:
        if b["page"] != n:
            continue
        x0, x1 = b["ipa_region"]
        pad = 4
        crop = g[b["y0"] - pad:b["y1"] + pad + 1, max(0, x0 - pad):x1 + pad + 1]
        crop = cv2.resize(crop, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_CUBIC)
        crop = cv2.copyMakeBorder(crop, 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=100)
        rows.append((b["entry_id"], crop))
    chunks = []; cur = []; h = 0
    for eid, c in rows:
        if h > per_chunk_px and cur:
            chunks.append(cur); cur = []; h = 0
        cur.append((eid, c)); h += c.shape[0] + 30
    if cur:
        chunks.append(cur)
    for i, ch in enumerate(chunks):
        W = max(c.shape[1] for _, c in ch) + 16
        H = sum(c.shape[0] + 30 for _, c in ch)
        canvas = np.full((H, W), 255, np.uint8); y = 0
        for eid, c in ch:
            canvas[y + 2:y + 2 + c.shape[0], 8:8 + c.shape[1]] = c
            cv2.putText(canvas, eid, (8, y + c.shape[0] + 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1, cv2.LINE_AA)
            y += c.shape[0] + 30
        Image.fromarray(canvas).save(DEBUG / ("_prose_ipa_strip_p%d_%d.png" % (n, i + 1)))
        print("page", n, "chunk", i + 1, canvas.shape, [e for e, _ in ch])
