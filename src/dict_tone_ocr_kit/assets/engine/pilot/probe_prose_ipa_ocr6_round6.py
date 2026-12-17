# -*- coding: utf-8 -*-
"""Round6: PP-OCRv6 rec-only coarse Latin reading of TRIMMED prose IPA base crops.

Same 5 preprocessing variants as probe_prose_ipa_ocr6.py / table pages. Crops are derived
from output/prose_tail_trim.json: for tokens with trim_applied==1 the right boundary is
`base_trim_x1`; all other tokens use their original base_x0..base_x1. The original round5
cache `debug/_probe_ipa_ocr6_prose.json` is never overwritten.

Usage:
  python probe_prose_ipa_ocr6_round6.py                     # full 203-token re-probe (default)
  python probe_prose_ipa_ocr6_round6.py --reuse-unchanged   # re-probe trimmed tokens only; copy others from round5 cache
Output: debug/_probe_ipa_ocr6_prose_round6.json
"""
from __future__ import annotations
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

OUT = HERE / "output"
DEBUG = HERE / "debug"
VARIANTS = {"p0_s3": (0, 3), "pad6_s3": (6, 3), "pad10_s3": (10, 3), "pad14_s3": (14, 3), "pad8_s4": (8, 4)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tokens", default=str(OUT / "prose_headline_tokens.json"))
    ap.add_argument("--trim", default=str(OUT / "prose_tail_trim.json"))
    ap.add_argument("--entries", default=str(OUT / "prose_entries_summary.json"))
    ap.add_argument("--out", default=str(DEBUG / "_probe_ipa_ocr6_prose_round6.json"))
    ap.add_argument("--reuse-unchanged", action="store_true",
                    help="copy round5 cache rows for tokens whose crop did not change; only probe trimmed tokens")
    args = ap.parse_args()
    out_path = Path(args.out).resolve()
    old_path = (DEBUG / "_probe_ipa_ocr6_prose.json").resolve()
    if out_path == old_path:
        raise SystemExit("refusing to overwrite round5 cache; choose a round6 output path")
    tokj = json.load(open(args.tokens, encoding="utf-8"))
    trimj = json.load(open(args.trim, encoding="utf-8"))
    tmap = {(r["entry_id"], r["tok"]): r for r in trimj["tokens"]}
    allr = json.load(open(args.entries, encoding="utf-8"))

    import cv2
    from rapidocr import RapidOCR
    from prose_lines import load_gray

    eng = RapidOCR(params={"Global.use_det": False, "Global.use_cls": False, "Global.log_level": "error", "Global.text_score": 0.0})
    old_cache = {}
    if args.reuse_unchanged:
        old_rows = json.load(open(old_path, encoding="utf-8"))
        old_cache = {(r["no"], r["tok"]): r for r in old_rows}
    pages = {}
    def page_gray(n):
        if n not in pages:
            pages[n] = load_gray(allr[str(n)]["source_render"])
        return pages[n]

    rows = []
    t0 = time.time()
    n_probed = 0
    n_reused = 0
    for i, t in enumerate(tokj["tokens"]):
        tr = tmap[(t["no"], t["tok"])]
        x0, x1 = int(t["base_x0"]), int(tr["base_trim_x1"])
        a, b = int(t["a"]), int(t["b"])
        trim_applied = int(tr["trim_applied"])
        rec = {"no": t["no"], "page": t["page"], "col": t["col"], "tok": t["tok"], "x0": x0, "x1": x1,
               "a": a, "b": b, "tone": t["tone_str"], "tone_conf": round(float(t["tone_conf"]), 4),
               "tone_status": t["tone_status"],
               "tone_included_in_crop": int(t["tone_status"] == "unresolved" and not trim_applied),
               "trim_applied": trim_applied, "trim_rule": tr["trim_rule"],
               "base_x1_original": int(t["base_x1"]), "variants": {}}
        if args.reuse_unchanged and not trim_applied:
            old = old_cache[(t["no"], t["tok"])]
            if old["x0"] != x0 or old["x1"] != x1 or old["a"] != a or old["b"] != b:
                raise RuntimeError("reuse-unchanged cache geometry mismatch for %s.%s" % (t["no"], t["tok"]))
            rec["variants"] = old["variants"]
            n_reused += 1
            rows.append(rec)
            continue
        g = page_gray(int(t["page"]))
        crop = g[a:b + 1, x0:x1 + 1]
        if crop is None or crop.size == 0 or crop.shape[0] == 0 or crop.shape[1] == 0:
            # Degenerate geometry from a malformed token: keep the record explicitly with empty
            # variants so the decoder abstains; do not abort the whole chunk.
            for tag in VARIANTS:
                rec["variants"][tag] = ["", 0.0]
            n_probed += 1
            rows.append(rec)
            if n_probed % 10 == 0 or n_probed <= 7:
                print("probed", n_probed, "reused", n_reused, "elapsed %.1fs (empty-crop)" % (time.time() - t0), flush=True)
            continue
        for tag, (pad, fx) in VARIANTS.items():
            try:
                c = cv2.copyMakeBorder(crop, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255) if pad else crop
                c = cv2.resize(c, None, fx=fx, fy=fx, interpolation=cv2.INTER_CUBIC)
                out = eng(cv2.cvtColor(c, cv2.COLOR_GRAY2RGB))
                txt = "/".join(out.txts or ())
                sc = max([float(s) for s in (out.scores or [])], default=0.0)
            except (cv2.error, ValueError):
                txt, sc = "", 0.0
            rec["variants"][tag] = [txt, round(sc, 4)]
        n_probed += 1
        rows.append(rec)
        if n_probed % 10 == 0 or n_probed <= 7:
            print("probed", n_probed, "reused", n_reused, "elapsed %.1fs" % (time.time() - t0), flush=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    json.dump(rows, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("wrote", len(rows), "tokens (probed %d, reused %d) to %s in %.1fs" % (n_probed, n_reused, out_path, time.time() - t0))


if __name__ == "__main__":
    main()
