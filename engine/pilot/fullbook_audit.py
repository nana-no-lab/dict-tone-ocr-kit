# -*- coding: utf-8 -*-
"""Workflow audit for the full-book draft (no gold; not accuracy).
Usage: python fullbook_audit.py --dir batches/fullbook --prefix fullbook_draft
"""
from __future__ import annotations
import argparse, csv, json
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent

def load(p):
    return json.load(open(p, encoding="utf-8"))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(HERE / "batches" / "fullbook"))
    ap.add_argument("--prefix", default="fullbook_draft")
    a = ap.parse_args()
    d = Path(a.dir)
    draft = load(d / (a.prefix + ".json"))
    rows = draft["rows"]; meta = draft.get("meta", {})
    tokj = load(d / "prose_headline_tokens.json")
    ipa = load(d / "prose_ipa_tokens_round6.json")
    trim = load(d / "prose_tail_trim.json")
    hw = load(HERE / "output" / "bh_fullbook.json")
    summary = load(d / "prose_entries_summary.json")
    by_page = defaultdict(list)
    for r in rows: by_page[int(r["页数"])].append(r)
    pages = sorted(by_page)
    sc = Counter(r["整条状态"] for r in rows)
    hws = Counter(r["词目中文状态"] for r in rows)
    ips = Counter(r["音标状态"] for r in rows)
    tone = Counter(t.get("tone_status") for t in tokj["tokens"])
    base = Counter(r.get("基字状态") for r in ipa)
    methods = Counter(r.get("基字方法") for r in ipa if r.get("基字状态") == "自动通过")
    gate = Counter(1 for r in ipa if r.get("通道门控"))
    trim_applied = [t for t in trim["tokens"] if int(t.get("trim_applied", 0) or 0) == 1]
    parse = Counter(b.get("parse_status") for b in tokj["bounds"])
    per_page = []
    zero_tok_entries = []
    for n in pages:
        rs = by_page[n]
        toks = [t for t in tokj["tokens"] if int(t.get("page", -1)) == n]
        auto_base = sum(1 for t in ipa if int(t.get("printed_page", -1)) == n and t.get("基字状态") == "自动通过")
        per_page.append({"page": n, "entries": len(rs), "tokens": len(toks), "token_auto": auto_base,
                         "token_cov": round(auto_base / len(toks), 4) if toks else None,
                         "statuses": dict(Counter(r["整条状态"] for r in rs))})
    for n in pages:
        for r in by_page[n]:
            if r["首字音节"] == "" and r.get("音标状态") != "自动通过":
                det = json.loads(r.get("音标逐音节明细_json", "[]")) if r.get("音标逐音节明细_json") else []
                if not det: zero_tok_entries.append(r["entry_id"])
    out = {
        "scope": "workflow audit only, no gold, NOT accuracy",
        "meta_rows": meta.get("rows"), "pages_with_rows": len(pages), "page_min": pages[0], "page_max": pages[-1],
        "rows": len(rows), "summary_entries": sum(len(v.get("entries", [])) for v in summary.values()),
        "tokens": len(tokj["tokens"]), "bounds": len(tokj["bounds"]), "ipa_rows": len(ipa), "headwords_rows": len(hw),
        "draft_status": dict(sc), "headword_status": dict(hws), "ipa_entry_status": dict(ips),
        "token_tone_status": dict(tone), "base_status_rows": dict(base), "methods_accepted": dict(methods),
        "gate_overrides": gate, "trim_applied": len(trim_applied), "parse_status_bounds": dict(parse),
        "zero_token_entries": zero_tok_entries,
        "low_entry_pages_le3": [(p["page"], p["entries"], p["tokens"]) for p in per_page if p["entries"] <= 3],
        "zero_entry_pages": [n for n in range(pages[0], pages[-1] + 1) if n not in by_page],
        "page_max_entries": max(per_page, key=lambda p: p["entries"]), "page_min_entries": min(per_page, key=lambda p: p["entries"]),
        "entries_with_parse_not_ok": [(b["entry_id"], b.get("parse_status")) for b in tokj["bounds"] if b.get("parse_status") != "ok"][:40],
        "per_page": per_page,
    }
    (d / "fullbook_audit.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = ["# 全书草稿工作流审计（无 gold，不是准确率）", "",
             "- 页数 %d（%d–%d），草稿行 %d，summary条目 %d，token %d，IPA行 %d，中文词目行 %d" % (out["pages_with_rows"], out["page_min"], out["page_max"], out["rows"], out["summary_entries"], out["tokens"], len(ipa), len(hw)),
             "- 整条状态：" + "；".join("%s=%d" % (k, v) for k, v in sc.most_common()),
             "- 中文词目三态：" + str(dict(hws)), "；音标条目状态：" + str(dict(ips)),
             "- token调符状态：" + str(dict(tone)), "；基字自动/拒识：" + str(dict(base)),
             "- 基字方法（自动）：" + str(dict(methods)), "；门控token=%d；trim应用=%d；bounds parse非ok=%d" % (gate[1], len(trim_applied), sum(v for k, v in parse.items() if k != "ok")),
             "- 零条目页：%s" % out["zero_entry_pages"], "- 条目<=3的低条页（页,条数,token）：%s" % out["low_entry_pages_le3"],
             "- 零token/首字空待核条目：%s" % zero_tok_entries,
             "- 单页最多条目：%s；最少：%s" % (out["page_max_entries"], out["page_min_entries"]),
             "- parse非ok样例：%s" % out["entries_with_parse_not_ok"][:20], ""]
    (d / "fullbook_audit.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))

if __name__ == "__main__":
    main()
