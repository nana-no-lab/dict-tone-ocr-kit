# -*- coding: utf-8 -*-
"""Visual audit sheet: all prose-page tone atoms grouped by ToneGlyph predicted label.
Shapes within one group should be consistent and match page-5 reference shape of that label.
"""
import json, sys
from pathlib import Path
import cv2, numpy as np
from PIL import Image
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from prose_lines import load_gray
DEBUG = HERE / "debug"
out = json.load(open(HERE / "output" / "prose_headline_tokens.json", encoding="utf-8"))
allr = json.load(open(HERE / "output" / "prose_entries_summary.json", encoding="utf-8"))
groups = {}
for t in out["tokens"]:
    for a in t["tone_atoms"]:
        groups.setdefault(a["label"], []).append((t, a))
labels = ["55", "53", "35", "33", "21", "23", "22"]
for lab in labels:
    items = groups.get(lab, [])
    if not items:
        continue
    pages = {}
    for t, a in items:
        if t["page"] not in pages:
            pages[t["page"]] = load_gray(allr[str(t["page"])]["source_render"])
    tiles = []
    for t, a in items:
        g = pages[t["page"]]
        pad = 4
        cr = g[a["y"] - pad:a["y"] + a["h"] + pad + 1, a["x"] - pad:a["x"] + a["w"] + pad + 1]
        cr = cv2.resize(cr, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
        cr = cv2.copyMakeBorder(cr, 3, 3, 3, 3, cv2.BORDER_CONSTANT, value=100)
        tiles.append((t, a, cr))
    # rows of 8, each tile W variable ~ 90-110 px
    rows = [tiles[i:i + 8] for i in range(0, len(tiles), 8)]
    rowimgs = []
    for row in rows:
        W = sum(c.shape[1] + 14 for _, _, c in row) + 16
        H = max(c.shape[0] for _, _, c in row) + 30
        canv = np.full((H, W), 255, np.uint8)
        x = 8
        for t, a, c in row:
            canv[2:2 + c.shape[0], x:x + c.shape[1]] = c
            cv2.putText(canv, "%s.%d" % (t["no"].replace("p", "").replace("_", ""), t["tok"]), (x, H - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 0, 0), 1, cv2.LINE_AA)
            x += c.shape[1] + 14
        rowimgs.append(canv)
    W = max(c.shape[1] for c in rowimgs)
    H = sum(c.shape[0] + 4 for c in rowimgs)
    canvas = np.full((H, W), 255, np.uint8)
    y = 0
    for c in rowimgs:
        canvas[y:y + c.shape[0], :c.shape[1]] = c
        y += c.shape[0] + 4
    Image.fromarray(canvas).save(DEBUG / ("_prose_tone_group_%s.png" % lab))
    print(lab, len(items), canvas.shape, [(t["no"], t["tok"], round(a["conf"], 2)) for t, a in items][:6])
