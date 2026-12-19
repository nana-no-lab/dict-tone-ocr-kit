# -*- coding: utf-8 -*-
"""Generic IPA token extraction + ToneGlyph tone-atom classification (layout-adaptive, multi-page)."""
from __future__ import annotations
import os
import sys
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from types import SimpleNamespace
from layout_general import HERE, INK_T

sys.path.insert(0, str(HERE.parent.parent / "ToneGlyph"))
from toneglyph import ToneGlyph

NEWSCAN_PROFILE_NAME = os.environ.get("DICTOCR_NEWSCAN_PROFILE", "")
# A4: split an 11 px ink-column gap (p1_R_e02 ka|tsa was merged at the legacy 12 px threshold)
# and drop <=5 px no-tone specks (p402_L_e02.2). A1-A3 keep the original 12 px behavior.
GAP_SPLIT = 11 if NEWSCAN_PROFILE_NAME in ("A4", "A5") else 12
# Opt-in new-scan calibration profile A1 (legacy default stays 0.90 / k=9..14):
# high-resolution glyphs are slightly sharper, so the compound-tone atoms can lose a few
# confidence points; 0.89 recovers them while the only dev atom at 0.884 stays low.
NEWSCAN_PROFILE = NEWSCAN_PROFILE_NAME in ("A1", "A2", "A3", "A4", "A5")
NEWSCAN_A4 = NEWSCAN_PROFILE_NAME in ("A4", "A5")
TONE_MIN_CONF = 0.89 if NEWSCAN_PROFILE else 0.90
TONE_AREA_RANGE = (40, 90)
TONE_DENSITY_MAX = 0.55


def tokenize(im, a, b, x0, x1, gap_split=GAP_SPLIT):
    ink = (im[a:b + 1, x0:x1] < INK_T)
    col = ink.any(axis=0)
    xs = np.where(col)[0]
    runs = []
    for x in xs:
        if runs and x <= runs[-1][1] + 1:
            runs[-1][1] = x
        else:
            runs.append([int(x), int(x)])
    toks = []
    for u, v in runs:
        if toks and (u - toks[-1][1] - 1) < gap_split:
            toks[-1][1] = v
        else:
            toks.append([u, v])
    return [(int(x0 + u), int(x0 + v)) for u, v in toks]


def is_tone_atom(c, pr):
    x, y, w, h, a = c
    dens = a / float(w * h)
    return (pr.label != "噪声" and pr.confidence >= TONE_MIN_CONF
            and TONE_AREA_RANGE[0] <= a <= TONE_AREA_RANGE[1]
            and 10 <= w <= 14 and 12 <= h <= 16 and dens <= TONE_DENSITY_MAX)


def _safe_predict(tg, arr):
    """Full-book robustness: a malformed/blank/tiny component crop may raise inside prepare_glyph
    ('no ink after threshold'). Treat only that failed crop as noise (confidence 0) instead of
    aborting the whole chunk; normal crops take the unchanged path."""
    try:
        return tg.predict_crops([Image.fromarray(arr, "L")])[0]
    except (ValueError, IndexError):
        return SimpleNamespace(label="噪声", confidence=0.0)


def extract_tokens(pg, tg):
    im = pg["im"]
    all_tokens = []
    for r in pg["heads"]:
        a, b = r["y0"], r["y1"]
        x0, x1 = r["ipa_region"]
        toks = tokenize(im, a, b, x0, x1)
        cs = [c for c in r["comps"] if x0 - 2 <= c[0] < x1]
        rtoks = []
        for ti, (tx0, tx1) in enumerate(toks):
            tcs = [c for c in cs if tx0 - 1 <= c[0] + c[2] / 2 <= tx1 + 1]
            preds = []
            for c in tcs:
                cx, cy, cw, ch, ca = c
                pr = _safe_predict(tg, im[cy:cy + ch, cx:cx + cw])
                preds.append(pr)
            tone_atoms = []
            for c, pr in zip(reversed(tcs), reversed(preds)):
                if is_tone_atom(c, pr):
                    tone_atoms.append((c, pr))
                else:
                    break
            tone_atoms = list(reversed(tone_atoms))
            method = "single-component"
            tone_status = "unresolved"
            slice_info = None
            if tone_atoms:
                tone_status = "auto" if min(p.confidence for _, p in tone_atoms) >= TONE_MIN_CONF else "low"
                base_x1 = tone_atoms[0][0][0] - 1
            else:
                base_x1 = tx1
                if tcs:
                    c = tcs[-1]; pr = preds[-1]
                    dens = c[4] / float(c[2] * c[3])
                    if (pr.label != "噪声" and 0.45 <= pr.confidence < 0.90 and 40 <= c[4] <= 90
                            and 9 <= c[2] <= 13 and 9 <= c[3] <= 16 and dens <= 0.6):
                        tone_atoms = [(c, pr)]
                        method = "low-conf single atom"
                        tone_status = "low"
                        base_x1 = c[0] - 1
                    elif c[2] >= 20 and c[4] >= 100:
                        votes = []
                        for k in (range(10, 15) if NEWSCAN_PROFILE else range(9, 15)):
                            arr = im[a:b + 1, tx1 - k + 1:tx1 + 1]
                            p = _safe_predict(tg, arr)
                            votes.append({"k": k, "label": p.label, "conf": round(float(p.confidence), 4)})
                        labels = [v["label"] for v in votes]
                        if all(l != "噪声" for l in labels) and len(set(labels)) == 1 and min(v["conf"] for v in votes) >= 0.90:
                            slice_info = {"votes": votes, "label": labels[0], "conf_median": float(np.median([v["conf"] for v in votes])), "base_cut_k": 12}
                            method = "merged-slice-consensus(k=9..14)"
                            tone_status = "auto"
                            base_x1 = tx1 - 12
            tlist = []
            if slice_info:
                tlist = [{"x": int(tx1 - 11), "y": int(tcs[-1][1]), "w": 12, "h": int(tcs[-1][3]), "label": slice_info["label"], "conf": slice_info["conf_median"], "votes": slice_info["votes"]}]
                tone_str = slice_info["label"]; tone_conf = float(min(v["conf"] for v in slice_info["votes"]))
            else:
                for c, pr in tone_atoms:
                    tlist.append({"x": int(c[0]), "y": int(c[1]), "w": int(c[2]), "h": int(c[3]), "label": pr.label, "conf": round(float(pr.confidence), 4),
                                  "probs": {k: round(float(v), 4) for k, v in pr.probabilities.items()}})
                tone_str = "-".join(t["label"] for t in tlist)
                tone_conf = float(min(t["conf"] for t in tlist)) if tlist else 0.0
            # A4 only: a <=5 px token with no tone evidence is an isolated scan speck, not a syllable.
            if NEWSCAN_A4 and tx1 - tx0 + 1 <= 5 and not tone_atoms and not slice_info:
                continue
            tok = {"no": r["no"], "col": r["col"], "band": r["band"], "tok": len(rtoks) + 1, "a": int(a), "b": int(b), "tx0": int(tx0), "tx1": int(tx1),
                   "base_x0": int(tx0), "base_x1": int(base_x1), "tone_atoms": tlist, "tone_str": tone_str, "tone_conf": tone_conf,
                   "tone_status": tone_status, "tone_method": method}
            rtoks.append(tok); all_tokens.append(tok)
        r["tokens"] = rtoks
    return all_tokens


if __name__ == "__main__":
    from layout_general import analyze_page
    tg = ToneGlyph()
    for fn in ["body5.png", "pdf53_printed6.png", "pdf54_printed7.png"]:
        pg = analyze_page(fn)
        toks = extract_tokens(pg, tg)
        from collections import Counter
        print("==", fn, "heads", len(pg["heads"]), "tokens", len(toks), "tones", Counter(t["tone_status"] for t in toks), "methods", Counter(t["tone_method"] for t in toks), "compound", sum("-" in t["tone_str"] for t in toks))
        for t in toks:
            if t["tone_status"] != "auto":
                print("   non-auto", t["no"], t["tok"], t["tone_str"], t["tone_conf"], t["tone_status"], t["tone_method"], "bbox", t["tx0"], t["tx1"])
