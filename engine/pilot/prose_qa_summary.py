# -*- coding: utf-8 -*-
"""Generic workflow QA summary for a batch of prose dictionary pages (no gold required).

Reads an assembled draft table plus its source files and prints / writes:
  * per-page counts: entries, tokens, headword 自动通过/待核/拒识, tone auto/low/unresolved,
    IPA base auto/reject, whole-entry 中文✓/✗ 音标✓/✗;
  * lists needing attention: gate overrides, trimmed tokens, unresolved without trim,
    low/unresolved tones, suspicious anchor/headword counts.
This reports WORKFLOW status, not accuracy. Accuracy needs a hand-read sample separately.

Usage:
  python prose_qa_summary.py --draft-json batch_p12_15/p12-15_draft.json \
      --tokens batch_p12_15/prose_headline_tokens.json \
      --ipa batch_p12_15/prose_ipa_tokens_round6.json \
      --headwords output/batch_p12_15_headwords.json \
      --trim batch_p12_15/prose_tail_trim.json \
      --out-dir batch_p12_15 --prefix qa_p12-15
"""
from __future__ import annotations
import argparse, csv, json
from collections import Counter, defaultdict
from pathlib import Path


def load(p):
    return json.load(open(p, encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft-json", required=True)
    ap.add_argument("--tokens", required=True)
    ap.add_argument("--ipa", required=True)
    ap.add_argument("--headwords", required=True)
    ap.add_argument("--trim", default=None)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--prefix", default="qa")
    a = ap.parse_args()
    dj = load(a.draft_json); rows = dj["rows"]
    pages = sorted(set(int(r["页数"]) for r in rows))
    tj = load(a.tokens); toks = tj["tokens"]
    ipa = load(a.ipa); imap = {(r["entry_id"], int(r["tok"])): r for r in ipa}
    hw = load(a.headwords)
    if isinstance(hw, dict):
        hw = hw.get("rows") or hw.get("entries") or next(v for v in hw.values() if isinstance(v, list))
    hmap = {h["entry_id"]: h for h in hw}
    trim = load(a.trim) if a.trim else None

    out = {"pages": pages, "scope": "workflow status only; NOT accuracy", "per_page": {}}
    total = {"headword_status": Counter(), "tone_status": Counter(), "ipa_status": Counter(),
             "draft_status": Counter(), "entries": 0, "tokens": 0}
    for p in pages:
        rws = [r for r in rows if int(r["页数"]) == p]
        eids = [r["entry_id"] for r in rws]
        pt = [t for t in toks if int(t["page"]) == p]
        cnt = {
            "entries": len(rws), "tokens": len(pt),
            "headword_status": dict(Counter(hmap[e].get("status", "") for e in eids)),
            "tone_status": dict(Counter(t.get("tone_status", "") for t in pt)),
            "ipa_status": dict(Counter(imap[(r["entry_id"], int(t["tok"]))].get("基字状态", "") for r in rws for t in [t for t in toks if t["no"] == r["entry_id"]])),
            "draft_status": dict(Counter(r["整条状态"] for r in rws)),
        }
        out["per_page"][str(p)] = cnt
        for k in ("headword_status", "tone_status", "ipa_status", "draft_status"):
            total[k].update(cnt[k])
        total["entries"] += cnt["entries"]; total["tokens"] += cnt["tokens"]
    out["total"] = {k: (dict(v) if isinstance(v, Counter) else v) for k, v in total.items()}

    # accepted IPA methods / gate / trim
    acc = [r for r in ipa if r.get("基字状态") == "自动通过"]
    out["ipa_methods_accepted"] = dict(Counter(r.get("基字方法", "") for r in acc))
    out["ipa_trim_applied"] = [(r["entry_id"], r["tok"], r.get("trim_rule", ""), r.get("基字状态"), r.get("基字候选", "")) for r in ipa if int(r.get("trim_applied", 0) or 0)]
    out["gate_overrides"] = [{"entry_id": r["entry_id"], "tok": r["tok"], "overridden": r.get("被覆盖的模板候选", ""), "candidate": r.get("基字候选", ""), "说明": r.get("通道门控说明", "")[:300]} for r in ipa if r.get("通道门控")]
    out["tone_non_auto"] = [{"page": t["page"], "entry_id": t["no"], "tok": t["tok"], "tone_status": t["tone_status"], "tone_str": t.get("tone_str", ""), "tone_conf": t.get("tone_conf"), "tx0": t.get("tx0"), "tx1": t.get("tx1"), "base_x0": t.get("base_x0"), "base_x1": t.get("base_x1")} for t in toks if t.get("tone_status") != "auto"]
    if trim is not None:
        out["trim_summary"] = trim.get("summary", {})
    reject_reasons = Counter()
    for r in ipa:
        if r.get("基字状态") != "自动通过":
            why = r.get("字素_拒识原因") or r.get("说明") or r.get("基字原因") or "未标注"
            reject_reasons[str(why)[:80]] += 1
    out["ipa_reject_reason_top"] = reject_reasons.most_common(12)
    out["headword_non_auto"] = [{"entry_id": h["entry_id"], "page": h.get("printed_page"), "status": h.get("status"), "raw_candidate": h.get("headword_raw_candidate", ""), "reason": (h.get("visual_hold_reason") or (h.get("hold_reasons") or "")) if isinstance(h.get("visual_hold_reason") or (h.get("hold_reasons") or ""), str) else str(h.get("hold_reasons"))[:100]} for h in hw if h.get("status") != "自动通过"]
    out["rows_full_auto"] = [{"序号": r["序号"], "entry_id": r["entry_id"], "词语音标": r["词语音标"], "词语中文": r["词语中文"], "incomplete_chinese?" : False} for r in rows if r["整条状态"].startswith("中文✓ 音标✓")]
    out["headword_auto_low_conf"] = [{"entry_id": h["entry_id"], "cand": h.get("headword_final_candidate", ""), "mean_conf": h.get("mean_conf"), "min_conf": h.get("min_conf"), "support": h.get("support")} for h in hw if h.get("status") == "自动通过" and h.get("min_conf") is not None and float(h["min_conf"]) < 0.95]

    od = Path(a.out_dir); od.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(od / (a.prefix + "_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    L = []
    L.append("# 批次 QA 汇总（工作流状态，不是准确率）\n")
    L.append("页范围：%s\n" % ", ".join(str(x) for x in pages))
    L.append("| 页 | 词条 | token | 词目自动/待核/拒识 | 调符 auto/low/unresolved | 基字自动/拒识 | 整条状态（中文✓音标✓ / 中文✓音标✓含不确定 / 中文✗音标✓ / 中文✓音标✗ / 中文✗音标✗） |")
    L.append("|---|---:|---:|---|---|---|---|")
    for p in pages:
        c = out["per_page"][str(p)]
        h = c["headword_status"]; t = c["tone_status"]; i = c["ipa_status"]; d = c["draft_status"]
        L.append("| %d | %d | %d | %d / %d / %d | %d / %d / %d | %d / %d | %d / %d / %d / %d / %d |" % (
            p, c["entries"], c["tokens"], h.get("自动通过", 0), h.get("待核", 0), h.get("拒识", 0),
            t.get("auto", 0), t.get("low", 0), t.get("unresolved", 0), i.get("自动通过", 0), i.get("拒识-待核", 0),
            d.get("中文✓ 音标✓", 0), d.get("中文✓ 音标✓（含手读不确定）", 0), d.get("中文✗ 音标✓", 0), d.get("中文✓ 音标✗", 0), d.get("中文✗ 音标✗", 0)))
    T = out["total"]
    L.append("| **合计** | **%d** | **%d** | **%d / %d / %d** | **%d / %d / %d** | **%d / %d** | **%d / %d / %d / %d / %d** |" % (
        T["entries"], T["tokens"],
        T["headword_status"].get("自动通过", 0), T["headword_status"].get("待核", 0), T["headword_status"].get("拒识", 0),
        T["tone_status"].get("auto", 0), T["tone_status"].get("low", 0), T["tone_status"].get("unresolved", 0),
        T["ipa_status"].get("自动通过", 0), T["ipa_status"].get("拒识-待核", 0),
        T["draft_status"].get("中文✓ 音标✓", 0), T["draft_status"].get("中文✓ 音标✓（含手读不确定）", 0), T["draft_status"].get("中文✗ 音标✓", 0), T["draft_status"].get("中文✓ 音标✗", 0), T["draft_status"].get("中文✗ 音标✗", 0)))
    L.append("\n## 需复核清单\n")
    L.append("- 调符非 auto（%d）：" % len(out["tone_non_auto"]))
    for x in out["tone_non_auto"]:
        L.append("  - `%s` t%d: %s tone=%r conf=%s" % (x["entry_id"], x["tok"], x["tone_status"], x["tone_str"], x["tone_conf"]))
    L.append("- 通道门控触发（%d）：" % len(out["gate_overrides"]))
    for x in out["gate_overrides"]:
        L.append("  - `%s` t%d: 覆盖模板 `%s` → 采纳 `%s`" % (x["entry_id"], x["tok"], x["overridden"], x["candidate"]))
    L.append("- 尾裁剪生效（%d）：%s" % (len(out["ipa_trim_applied"]), "; ".join("`%s`.%d %s→%s" % (a_, b_, c_, d_) for a_, b_, c_, d_, e_ in out["ipa_trim_applied"])))
    if trim is not None:
        L.append("- 未匹配尾裁剪的 unresolved：%s" % (trim.get("summary", {}).get("unresolved_without_trim") or "无"))
    L.append("- 中文词目自动通过但最低变体置信<0.95（%d）：" % len(out["headword_auto_low_conf"]))
    for x in out["headword_auto_low_conf"]:
        L.append("  - `%s` 候选 `%s` mean=%s min=%s support=%s" % (x["entry_id"], x["cand"], x["mean_conf"], x["min_conf"], x["support"]))
    L.append("- 词目非自动（%d）：" % len(out["headword_non_auto"]))
    for x in out["headword_non_auto"]:
        L.append("  - `%s` [%s] 原候选 `%s`%s" % (x["entry_id"], x["status"], x["raw_candidate"], ("；" + x["reason"]) if x["reason"] else ""))
    L.append("\n- 基字拒识原因 Top：%r" % (out["ipa_reject_reason_top"],))
    L.append("\n> 再次提醒：以上是自动工作流计数；没有手读 gold 的批量页不能给出准确率，须按抽样复核另行评估。")
    open(od / (a.prefix + "_summary.md"), "w", encoding="utf-8").write("\n".join(L))
    print("wrote", od / (a.prefix + "_summary.json"), "and .md")
    print("total entries", T["entries"], "tokens", T["tokens"])
    print("draft", T["draft_status"])
    print("tone", T["tone_status"], "ipa", T["ipa_status"], "hw", T["headword_status"])
    print("gate", [(x["entry_id"], x["tok"], x["overridden"], x["candidate"]) for x in out["gate_overrides"]])
    print("trim", out["ipa_trim_applied"])
    print("tone nonauto", [(x["entry_id"], x["tok"], x["tone_status"], x["tone_str"]) for x in out["tone_non_auto"]])
    return out


if __name__ == "__main__":
    main()
