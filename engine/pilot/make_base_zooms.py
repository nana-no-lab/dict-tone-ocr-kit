# -*- coding: utf-8 -*-
"""High-zoom sheets of selected IPA base tokens for exact symbol reading."""
import json
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from layout_lib import load_page, HERE

im = load_page()
recs = json.load(open(HERE / "debug" / "_base_records.json", encoding="utf-8"))
font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 22)
ids = ["05.3", "24.2", "06.3", "27.3", "13.2", "14.2",
       "15.2", "16.2", "25.3", "17.2", "16.3", "18.2",
       "18.3", "26.3", "09.3", "21.3", "28.2", "28.3",
       "03.2", "20.3", "29.2", "06.4", "07.3", "12.2"]
for k in range(0, len(ids), 6):
    chunk = ids[k:k + 6]
    rows = []
    for tid in chunk:
        no, tok = map(int, tid.split("."))
        r = next(x for x in recs if x["no"] == no and x["tok"] == tok)
        a, b = r["a"], r["b"]
        # show full token including tone for context, 6x
        crop = im[a:b + 1, r["tx0"]:r["tx1"] + 1]
        up = cv2.resize(crop, None, fx=6, fy=6, interpolation=cv2.INTER_LANCZOS4)
        rows.append((tid, r["tone_str"] or "??", up))
    W = max(u.shape[1] for _, _, u in rows) + 180
    H = sum(u.shape[0] + 14 for _, _, u in rows) + 12
    sheet = np.full((H, W, 3), 255, np.uint8)
    y = 6
    for tid, tone, up in rows:
        img = Image.fromarray(sheet)
        d = ImageDraw.Draw(img)
        d.text((6, y + 60), tid, fill=(180, 0, 0), font=font)
        d.text((95, y + 60), tone, fill=(0, 110, 0), font=font)
        sheet = np.array(img)
        h, w = up.shape
        sheet[y:y + h, 170:170 + w] = up[..., None]
        y += h + 14
    cv2.imencode(".png", cv2.cvtColor(sheet, cv2.COLOR_RGB2BGR))[1].tofile(str(HERE / "debug" / ("basezoom_%d.png" % (k // 6 + 1))))
    print("basezoom", k // 6 + 1, sheet.shape)
