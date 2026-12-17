# -*- coding: utf-8 -*-
"""Round 2: cross-page IPA run on adjacent pages 6-7 using page5-only templates + PP-OCRv6 coarse reader + abstention.
Reads cached raw OCR probe (debug/_probe_ipa_ocr6.json); run probe_ipa_ocr6.py first if absent.
"""
import csv, json, sys
from collections import Counter
from pathlib import Path
import numpy as np
from layout_general import analyze_page, HERE
from template_lib import ink_patch, load_template_bank
from tokens_generic import extract_tokens
from toneglyph import ToneGlyph
from reading_labels import VISUAL_BASE
from reading_labels_cross import P6_GOLD, P6_UNCERTAIN, P7_GOLD, P7_UNCERTAIN
from ipa_crosspage_method import decode_token, load_lexicon, VARIANTS
from grapheme_templates import build_rime_bank, compose_candidate

OUT = HERE / "output"; OUT.mkdir(exist_ok=True)
inv, L, lexidx = load_lexicon()
bank = load_template_bank(OUT / "templates" / "ipa_base_templates.json")
rime_bank = build_rime_bank()
D = json.load(open(HERE / "debug" / "_probe_ipa_ocr6.json", encoding="utf-8"))
tg = ToneGlyph()
summary = {"method_policy": {"template": "page5-only whole-syllable prototypes; sim>=0.82 and margin>=0.06 -> 自动通过", "coarse_ocr": "PP-OCRv6 rec-only, 5 inputs; all normalized strings identical and only safe letters [ifumptkshlyw'] -> 自动通过", "grapheme": "only if T/S rejected: raw onset (need >=4/5 raw variants agree) + page5 rime shape template (24 rimes; split-search +/-2px; cosine sim>=0.77 and margin>=0.04) -> 自动通过; unseen rimes/onsets -> 拒识", "else": "拒识-待核; coarse raw string kept only as unconfirmed candidate", "lexicon": "pages34-44 35-tone inventory (189 unique bases) + page5 38 unique bases = %d unique; used for analysis only, not for high-confidence acceptance because incomplete + confusable classes collide" % len(L)}}

for fn, tag, gold, uncertain in [("pdf53_printed6.png", "p6", P6_GOLD, P6_UNCERTAIN), ("pdf54_printed7.png", "p7", P7_GOLD, P7_UNCERTAIN)]:
    pg = analyze_page(fn)
    toks = extract_tokens(pg, tg)
    rawmap = {(r["no"], r["tok"]): r for r in D[fn]}
    rows = []
    for t in toks:
        key = (t["no"], t["tok"])
        raw = rawmap[key]
        patch = ink_patch(pg["im"], t["base_x0"], t["base_x1"], t["a"], t["b"])
        rec = decode_token(raw, patch, bank, lexidx, set(VISUAL_BASE))
        # Round3 grapheme channel: only for tokens the conservative T/S gates rejected.
        comp = compose_candidate(pg["im"], t, raw, rime_bank)
        if rec["status"] != "自动通过" and comp.get("status") == "自动通过":
            rec.update(candidate=comp["candidate"], method="grapheme-compositional(onset+rime)", status="自动通过", reason=comp["reason"])
        g = gold.get(key)
        is_certain = (g is not None) and (key not in uncertain)
        row = {"page": tag, "source_render": fn, "序号": t["no"], "列": t["col"], "音节序号": t["tok"], "x0": t["base_x0"], "x1": t["base_x1"], "y0": t["a"], "y1": t["b"],
               "基字状态": rec["status"], "基字候选": rec["candidate"], "基字方法": rec["method"],
               "粗读候选_未定音": rec.get("coarse_raw_candidate", ""), "粗读五变体一致": rec.get("raw_unanimous"),
               "调符簇": t["tone_str"], "调符最低置信": round(t["tone_conf"], 4), "调符状态": t["tone_status"], "调符方法": t["tone_method"],
               "模板最近": rec["tmpl_top"], "模板相似度": rec["tmpl_sim"], "模板次优": rec["tmpl_second"], "模板次优相似度": rec["tmpl_sim2"],
               "五粗读原文": " || ".join("%s:%s(%.2f)" % (k, raw["variants"][k][0], raw["variants"][k][1]) for k in VARIANTS),
               "骷髅候选_诊断": "|".join(rec["lex_candidates"]),
               "原图手读基字gold": g if g is not None else "", "gold是否确定": ("是" if is_certain else ("不确定" if g is not None else "未手读")),
               "字素_粗读首": comp.get("onset", ""), "字素_粗读首票数": comp.get("onset_votes", ""),
               "字素_韵母候选": comp.get("rime", ""), "字素_韵母模板相似度": comp.get("rime_sim", ""),
               "字素_韵母次优相似度": comp.get("rime_second_sim", ""), "字素_韵母相似度优势": comp.get("rime_margin", ""),
               "字素_切分偏移": comp.get("rime_shift", ""), "字素_合成候选": comp.get("composed", ""), "字素_门控结果": comp.get("status", ""),
               "基字正确": ("是" if rec["candidate"] == g else ("否" if rec["candidate"] else "")), "说明": rec.get("reason", "")}
        rows.append(row)
    path = OUT / ("crosspage_%s_tokens.csv" % tag)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    # metrics on certain manual gold
    cert = [r for r in rows if r["gold是否确定"] == "是"]
    acc = [r for r in cert if r["基字状态"] == "自动通过"]
    acc_ok = [r for r in acc if r["基字正确"] == "是"]
    rawp0_ok = 0
    for r in cert:
        key = r["序号"], r["音节序号"]
        raw0 = rawmap[key]["variants"]["p0_s3"][0].strip().lower().replace("‘", "'").replace("’", "'").rstrip(" -_+.|`´")
        rawp0_ok += (raw0 == gold[key])
    res = {"source_render": fn, "rules": {"vert": list(pg["rules"]["vert"]), "horiz": list(pg["rules"]["horiz"])}, "cols": {k: list(v) for k, v in pg["cols"].items()},
           "bands": {k: len(v) for k, v in pg["bands"].items()}, "heads_detected": len(pg["heads"]),
           "tokens": len(rows), "tone_status_counts": dict(Counter(r["调符状态"] for r in rows)),
           "ipa_base_status_counts_all_tokens": dict(Counter(r["基字状态"] for r in rows)),
           "manual_gold_tokens_total": len([r for r in rows if r["原图手读基字gold"] != ""]), "manual_gold_certain": len(cert),
           "auto_accepted_on_certain": len(acc), "auto_accepted_correct": len(acc_ok),
           "coverage_on_certain": round(len(acc) / len(cert), 4), "precision_on_certain": round(len(acc_ok) / len(acc), 4) if acc else None,
           "wrong_accepted": [(r["序号"], r["音节序号"], r["原图手读基字gold"], r["基字候选"]) for r in acc if r["基字正确"] != "是"],
           "method_counts_on_certain_accepted": dict(Counter(r["基字方法"] for r in acc)),
           "grapheme_new_on_certain": [(r["序号"], r["音节序号"], r["基字候选"]) for r in acc if r["基字方法"].startswith("grapheme")],
           "rejected_on_certain": [(r["序号"], r["音节序号"], r["原图手读基字gold"], r["粗读候选_未定音"], r["字素_门控结果"], r["字素_韵母候选"], r["字素_韵母模板相似度"]) for r in cert if r["基字状态"] != "自动通过"],
           "raw_p0_exact_on_certain": rawp0_ok,
           "rejected_detail": [{"pos": "%02d.%d" % (r["序号"], r["音节序号"]), "gold": r["原图手读基字gold"], "coarse_raw": r["粗读候选_未定音"], "tmpl_top": r["模板最近"], "tmpl_sim": r["模板相似度"], "reason": r["说明"]} for r in cert if r["基字状态"] != "自动通过"]}
    summary[tag] = res
    print("==", fn, json.dumps({k: res[k] for k in ["heads_detected", "tokens", "tone_status_counts", "ipa_base_status_counts_all_tokens", "manual_gold_certain", "auto_accepted_on_certain", "auto_accepted_correct", "coverage_on_certain", "precision_on_certain", "raw_p0_exact_on_certain"]}, ensure_ascii=False))
json.dump(summary, open(OUT / "crosspage_eval.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("wrote", OUT / "crosspage_eval.json")
