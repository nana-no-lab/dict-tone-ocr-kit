# -*- coding: utf-8 -*-
"""Preliminary check of page-local base template matching using existing token dumps."""
from pathlib import Path
import json, sys
import numpy as np
from layout_lib import load_page, HERE
from reading_labels import VISUAL_BASE
from template_lib import ink_patch, match

im = load_page()
recs = json.load(open(HERE / "debug" / "_base_records.json", encoding="utf-8"))
assert len(recs) == len(VISUAL_BASE)
# patch the two edge-token cut positions for this probe (final pipeline computes natively)
for r in recs:
    if (r["no"], r["tok"]) == (6, 2):
        r["base_x1"] = 301
    if (r["no"], r["tok"]) == (26, 3):
        r["base_x1"] = r["tx1"] - 12
templates = {}
for r, lab in zip(recs, VISUAL_BASE):
    r["lab"] = lab
    if lab not in templates:
        p = ink_patch(im, r["base_x0"], r["base_x1"], r["a"], r["b"])
        templates[lab] = {"patch": p, "prototype": "%02d.%d" % (r["no"], r["tok"]), "bbox": [r["base_x0"], r["a"], r["base_x1"], r["b"]]}
print("unique base templates:", len(templates))
ok = 0
bad = []
for r in recs:
    p = ink_patch(im, r["base_x0"], r["base_x1"], r["a"], r["b"])
    sc = match(p, templates)
    top, s1 = sc[0]; sec, s2 = sc[1]
    good = top == r["lab"]
    ok += good
    if (not good) or s1 < 0.80 or (s1 - s2) < 0.06:
        print("%02d.%d gold=%-6s top=%-6s sim=%.3f second=%-6s %.3f margin=%.3f %s" % (r["no"], r["tok"], r["lab"], top, s1, sec, s2, s1 - s2, "" if good else "WRONG"))
print("match %d/%d" % (ok, len(recs)))
sims = []
for r in recs:
    p = ink_patch(im, r["base_x0"], r["base_x1"], r["a"], r["b"])
    sc = match(p, templates); sims.append(sc[0][1])
print("min sim %.3f median %.3f; min margin %.3f" % (min(sims), float(np.median(sims)), min(match(ink_patch(im, r["base_x0"], r["base_x1"], r["a"], r["b"]), templates)[0][1] - match(ink_patch(im, r["base_x0"], r["base_x1"], r["a"], r["b"]), templates)[1][1] for r in recs)))
