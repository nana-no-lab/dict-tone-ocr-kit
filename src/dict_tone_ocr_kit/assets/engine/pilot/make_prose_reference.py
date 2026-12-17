# -*- coding: utf-8 -*-
"""Debug/reference sheets for Round5 prose headline reading:
1) page-5 confirmed tone glyphs grouped by canonical label (shape -> label reference only; not gold for pages 8-11)
2) large zoom crops of prose tokens that need visual audit (compound tones / odd tails)
"""
import json, sys
from pathlib import Path
import cv2, numpy as np
from PIL import Image
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "ToneGlyph"))
from layout_general import analyze_page
from tokens_generic import extract_tokens
from toneglyph import ToneGlyph

OUT = HERE / "debug"
tg = ToneGlyph()
pg = analyze_page("body5.png")
toks = extract_tokens(pg, tg)
im = pg["im"]
byl = {}
for t in toks:
    for a in t["tone_atoms"]:
        byl.setdefault(a["label"], []).append(a)
labels = ["55", "53", "35", "33", "21", "23", "22"]
cells = []
for lab in labels:
    row = []
    for a in byl.get(lab, [])[:10]:
        pad = 5
        cr = im[a["y"] - pad:a["y"] + a["h"] + pad + 1, a["x"] - pad:a["x"] + a["w"] + pad + 1]
        cr = cv2.resize(cr, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
        cr = cv2.copyMakeBorder(cr, 3, 3, 3, 3, cv2.BORDER_CONSTANT, value=100)
        row.append(cr)
    if row:
        H = max(c.shape[0] for c in row) + 26
        W = sum(c.shape[1] + 16 for c in row) + 40
        canv = np.full((H, W), 255, np.uint8)
        x = 8
        for c in row:
            canv[4:4 + c.shape[0], x:x + c.shape[1]] = c
            x += c.shape[1] + 16
        cv2.putText(canv, "gold label " + lab + "  (page5, %d atoms)" % len(byl.get(lab, [])), (8, H - 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)
        cells.append(canv)
W = max(c.shape[1] for c in cells)
canvas = np.full((sum(c.shape[0] + 8 for c in cells), W), 255, np.uint8)
y = 0
for c in cells:
    canvas[y:y + c.shape[0], :c.shape[1]] = c
    y += c.shape[0] + 8
Image.fromarray(canvas).save(OUT / "_tone_reference_p5.png")
print("tone reference", canvas.shape, {k: len(v) for k, v in byl.items()})

# zoom crops for visual audit
out = json.load(open(HERE / "output" / "prose_headline_tokens.json", encoding="utf-8"))
allr = json.load(open(HERE / "output" / "prose_entries_summary.json", encoding="utf-8"))
wanted = [("p11_R_e07", 2), ("p10_R_e11", 2), ("p10_R_e11", 3), ("p10_L_e05", 2), ("p11_R_e05", 2),
          ("p11_R_e08", 2), ("p9_L_e01", 2), ("p8_L_e05", 2), ("p11_R_e01", 2), ("p8_L_e07", 3)]
tiles = []
for eid, tok in wanted:
    t = next(x for x in out["tokens"] if x["no"] == eid and x["tok"] == tok)
    g = cv2.imread(str(HERE.parent / "pages" / allr[str(t["page"])]["source_render"]), cv2.IMREAD_GRAYSCALE) if False else np.array(Image.open(HERE.parent / "pages" / allr[str(t["page"])]["source_render"]).convert("L"))
    pad = 6
    cr = g[t["a"] - pad:t["b"] + pad + 1, t["tx0"] - pad:t["tx1"] + pad + 1]
    cr = cv2.resize(cr, None, fx=5, fy=5, interpolation=cv2.INTER_CUBIC)
    cr = cv2.copyMakeBorder(cr, 3, 3, 3, 3, cv2.BORDER_CONSTANT, value=100)
    tiles.append((t, cr))
W = max(c.shape[1] for _, c in tiles) + 16
H = sum(c.shape[0] + 30 for _, c in tiles)
canvas = np.full((H, W), 255, np.uint8)
y = 0
for t, c in tiles:
    canvas[y:y + c.shape[0], 8:8 + c.shape[1]] = c
    cv2.putText(canvas, "%s t%d auto=%s %s" % (t["no"], t["tok"], t["tone_str"], t["tone_status"]), (8, y + c.shape[0] + 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)
    y += c.shape[0] + 30
Image.fromarray(canvas).save(OUT / "_prose_token_audit_zoom.png")
print("audit zoom", canvas.shape)
