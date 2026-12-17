# -*- coding: utf-8 -*-
"""Labeled token crop sheets for adjacent pages (manual visual reading, no old body OCR)."""
import json, sys
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from layout_general import analyze_page, HERE
from tokens_generic import extract_tokens
from toneglyph import ToneGlyph

D = json.load(open(HERE / "debug" / "_probe_ipa_ocr6.json", encoding="utf-8"))
tg = ToneGlyph()
font = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 20)
target = sys.argv[1] if len(sys.argv) > 1 else "pdf53_printed6.png"
pg = analyze_page(target)
toks = extract_tokens(pg, tg)
rawmap = {"%02d.%d" % (r["no"], r["tok"]): r for r in D[target]}
im = pg["im"]
rows = []
for t in toks:
    key = "%02d.%d" % (t["no"], t["tok"])
    rr = rawmap[key]
    a, b = t["a"], t["b"]
    x0 = min(t["base_x0"], t["tx0"])
    x1 = rr["x1"]  # base end from OCR probe (before tone)
    # crop full token, mark base end
    crop = im[a - 1:b + 2, max(0, x0 - 3):min(im.shape[1], t["tx1"] + 4)]
    S = 4
    up = cv2.resize(crop, None, fx=S, fy=S, interpolation=cv2.INTER_LANCZOS4)
    rows.append((key, rr["variants"]["p0_s3"][0], rr["variants"]["p0_s3"][1], t["tone_str"], x0, x1, up, max(0, x0 - 3)))
per = 11
for si in range(0, len(rows), per):
    chunk = rows[si:si + per]
    W = max(u.shape[1] for *_, u, _ in chunk) + 380
    H = sum(u.shape[0] + 10 for *_, u, _ in chunk) + 10
    sheet = np.full((H, W, 3), 255, np.uint8)
    y = 4
    for key, raw, sc, tone, x0, x1, up, cx0 in chunk:
        img = Image.fromarray(sheet); d = ImageDraw.Draw(img)
        d.text((6, y + 32), "%s %s %.2f" % (key, raw, sc), fill=(160, 0, 0), font=font)
        sheet = np.array(img)
        h, w = up.shape
        sheet[y:y + h, 260:260 + w] = up[..., None]
        cut = int((x1 - cx0 + 1) * S)
        if 0 <= cut < w:
            sheet[y:y + h, 260 + cut:260 + cut + 2] = (255, 0, 0)
        y += h + 10
    name = target.replace(".png", "") + ("_tokens_%d.png" % (si // per + 1))
    cv2.imencode(".png", cv2.cvtColor(sheet, cv2.COLOR_RGB2BGR))[1].tofile(str(HERE / "debug" / name))
    print(name, sheet.shape)
