# -*- coding: utf-8 -*-
"""Stack labeled IPA regions into sheets for visual inspection."""
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from layout_lib import load_page, detect_heads, HERE

im = load_page()
heads, _ = detect_heads(im)
OUT = HERE / "debug"
font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 24)
groups = [(1, 8), (9, 15), (15, 22), (22, 29)]
for gi, (lo, hi) in enumerate(groups):
    rows = []
    for r in heads:
        if not (lo <= r["no"] <= hi):
            continue
        a, b = r["y0"], r["y1"]
        x0, x1 = r["ipa_region"]
        crop = im[a:b + 1, x0:x1]
        up = cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
        rows.append((r["no"], r["col"], x0, x1, up))
    W = max(u.shape[1] for *_, u in rows) + 160
    sheet = np.full((sum(u.shape[0] + 14 for *_, u in rows) + 14, W, 3), 255, np.uint8)
    y = 10
    for no, col, x0, x1, up in rows:
        img = Image.fromarray(sheet)
        d = ImageDraw.Draw(img)
        d.text((10, y + 30), "%02d %s" % (no, col), fill=(180, 0, 0), font=font)
        sheet = np.array(img)
        h, w = up.shape
        sheet[y:y + h, 150:150 + w] = up[..., None]
        y += h + 14
    cv2.imencode(".png", cv2.cvtColor(sheet, cv2.COLOR_RGB2BGR))[1].tofile(str(OUT / ("ipa_sheet_%d.png" % (gi + 1))))
    print("sheet", gi + 1, sheet.shape)
