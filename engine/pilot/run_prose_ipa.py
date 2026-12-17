# -*- coding: utf-8 -*-
"""Round5: prose pages 8-11 headline IPA base decoding with the UNCHANGED table-page channels.

For every prose headline token (prose_headline_tokens.json) the existing recognizer is applied:
  1. page-5 whole-syllable template bank (T: sim>=0.82 and margin>=0.06)
  2. PP-OCRv6 coarse reading unanimous across 5 inputs & shape-safe letters only (S)
  3. grapheme compositional onset(PP-OCRv6 raw prefix)+rime(shape template bank 30 rimes) with
     original gates (sim>=0.77, margin>=0.04, >=4/5 onset agreement, vowel-class coherence >=3/5)
  4. otherwise 拒识-待核
Thresholds, templates and gates are identical to run_crosspage.py; no page 8-11 label is read
by this script (gold comparison is done in a separate evaluation step).
"""
from __future__ import annotations
import csv, json, sys
from collections import Counter
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "ToneGlyph"))
from prose_lines import load_gray
from template_lib import ink_patch, load_template_bank
from ipa_crosspage_method import decode_token, load_lexicon, VARIANTS
from grapheme_templates import build_rime_bank, compose_candidate
from reading_labels import VISUAL_BASE

OUT = HERE / "output"; DEBUG = HERE / "debug"
inv, L, lexidx = load_lexicon()
bank = load_template_bank(OUT / "templates" / "ipa_base_templates.json")
rime_bank = build_rime_bank()
outj = json.load(open(OUT / "prose_headline_tokens.json", encoding="utf-8"))
raws = {(r["no"], r["tok"]): r for r in json.load(open(DEBUG / "_probe_ipa_ocr6_prose.json", encoding="utf-8"))}
allr = json.load(open(OUT / "prose_entries_summary.json", encoding="utf-8"))
pages = {int(n): load_gray(allr[str(n)]["source_render"]) for n in (8, 9, 10, 11)}
rows = []
for t in outj["tokens"]:
    gray = pages[t["page"]]
    raw = raws[(t["no"], t["tok"])]
    patch = ink_patch(gray, t["base_x0"], t["base_x1"], t["a"], t["b"])
    rec = decode_token(raw, patch, bank, lexidx, set(VISUAL_BASE))
    comp = compose_candidate(gray, t, raw, rime_bank)
    if rec["status"] != "自动通过" and comp.get("status") == "自动通过":
        rec.update(candidate=comp["candidate"], method="grapheme-compositional(onset+rime)", status="自动通过", reason=comp["reason"])
    rows.append({
        "entry_id": t["no"], "printed_page": t["page"], "col": t["col"], "tok": t["tok"],
        "a_y0": t["a"], "b_y1": t["b"], "tok_x0": t["tx0"], "tok_x1": t["tx1"],
        "base_x0": t["base_x0"], "base_x1": t["base_x1"],
        "调符簇": t["tone_str"], "调符状态": t["tone_status"], "调符最低置信": round(float(t["tone_conf"]), 4),
        "调符裁进基字crop": int(t["tone_status"] == "unresolved"),
        "基字状态": rec["status"], "基字候选": rec["candidate"], "基字方法": rec["method"],
        "粗读候选_未定音": rec.get("coarse_raw_candidate", ""), "粗读五变体一致": rec.get("raw_unanimous"),
        "模板最近": rec["tmpl_top"], "模板相似度": rec["tmpl_sim"], "模板次优": rec["tmpl_second"], "模板次优相似度": rec["tmpl_sim2"],
        "五粗读原文": " || ".join("%s:%s(%.2f)" % (k, raw["variants"][k][0], raw["variants"][k][1]) for k in VARIANTS),
        "字素_粗读首": comp.get("onset", ""), "字素_粗读首票数": comp.get("onset_votes", ""),
        "字素_韵母候选": comp.get("rime", ""), "字素_韵母模板相似度": comp.get("rime_sim", ""),
        "字素_韵母次优相似度": comp.get("rime_second_sim", ""), "字素_韵母相似度优势": comp.get("rime_margin", ""),
        "字素_切分偏移": comp.get("rime_shift", ""), "字素_合成候选": comp.get("composed", ""), "字素_门控结果": comp.get("status", ""),
        "说明": rec.get("reason", "") if rec["method"] != "grapheme-compositional(onset+rime)" else comp.get("reason", ""),
    })
with open(OUT / "prose_ipa_tokens.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
json.dump(rows, open(OUT / "prose_ipa_tokens.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
summary = {}
for n in (8, 9, 10, 11):
    rs = [r for r in rows if r["printed_page"] == n]
    acc = [r for r in rs if r["基字状态"] == "自动通过"]
    summary[str(n)] = {"tokens": len(rs), "accepted": len(acc), "coverage": round(len(acc) / len(rs), 4) if rs else None,
                       "status_counts": dict(Counter(r["基字状态"] for r in rs)),
                       "method_counts_accepted": dict(Counter(r["基字方法"] for r in acc)),
                       "accepted_list": [(r["entry_id"], r["tok"], r["基字候选"], r["基字方法"]) for r in acc]}
    print("page", n, "tokens", len(rs), "accepted", len(acc), "coverage", summary[str(n)]["coverage"],
          "methods", summary[str(n)]["method_counts_accepted"], "tone_in_crop", sum(r["调符裁进基字crop"] for r in rs))
json.dump(summary, open(OUT / "prose_ipa_eval.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("wrote", OUT / "prose_ipa_tokens.csv")
