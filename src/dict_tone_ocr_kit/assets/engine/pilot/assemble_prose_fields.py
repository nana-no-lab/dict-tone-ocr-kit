# -*- coding: utf-8 -*-
"""Assemble the five-field draft table for prose dictionary pages (any page range present in summary).

Five user-facing fields first: 序号 / 页数 / 首字音节 / 词语音标 / 词语中文.
Internal audit columns follow: per-field status, confidence, gaps, optional gold reference, crop coords.
Automatic pipeline outputs are reported as-is (no silent gold or user-confirmed substitution).
Gold reference (reading_labels_prose.py, pages 8-11 only) is shown separately for review only and is
blank on batch pages with no hand-read gold registry yet.

Usage:
  python assemble_prose_fields.py                         # default: all pages in output/prose_entries_summary.json
  python assemble_prose_fields.py --pages 12-15 \
      --summary batch_p12_15/prose_entries_summary.json \
      --tokens batch_p12_15/prose_headline_tokens.json \
      --ipa batch_p12_15/prose_ipa_tokens_round6.json \
      --headwords output/batch_p12_15_headwords.json --prefix p12-15_draft
"""
from __future__ import annotations
import argparse, csv, json, sys
from collections import Counter, OrderedDict
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from reading_labels_prose import PROSE_BASE, PROSE_UNCERTAIN, PROSE_TONE_GOLD_UNRESOLVED

OUT = HERE / "output"
USER_CONFIRMED = {
    ("p11_R_e07", 2): "调符=33-35",
    ("p11_R_e11", 2): "基字=tsoŋ",
    ("p11_L_e09", 3): "基字=pan",
    ("p11_L_e04", 4): "基字=tɛ",
    ("p8_L_e04", 3): "基字=k'ɐp",
}


def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def parse_pages(spec, available):
    available = sorted(available)
    if not spec:
        return available
    chosen = []
    for part in str(spec).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            chosen.extend(range(int(a), int(b) + 1))
        else:
            chosen.append(int(part))
    bad = [x for x in chosen if x not in available]
    if bad:
        raise SystemExit("requested pages not present in summary: %r (available: %r)" % (bad, available))
    return sorted(set(chosen))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", default=str(OUT / "prose_entries_summary.json"))
    ap.add_argument("--tokens", default=str(OUT / "prose_headline_tokens.json"))
    ap.add_argument("--trim", default=None, help="optional prose_tail_trim.json (not required for assembly)")
    ap.add_argument("--ipa", default=None, help="IPA tokens json; default output/prose_ipa_tokens_round6.json else round5")
    ap.add_argument("--headwords", default=str(OUT / "prose_headwords.json"))
    ap.add_argument("--pages", default=None, help="comma list or range e.g. 12-15; default all numeric pages in summary")
    ap.add_argument("--prefix", default=None, help="output filename prefix; default prose_5fields_draft_p<first>-<last>")
    ap.add_argument("--out-dir", default=None, help="output directory; default output/")
    args = ap.parse_args()

    summary = load_json(args.summary)
    tokj = load_json(args.tokens)
    tokens = tokj["tokens"]
    bounds = {b["entry_id"]: b for b in tokj["bounds"]}
    ipa_path = Path(args.ipa) if args.ipa else (OUT / "prose_ipa_tokens_round6.json")
    if not args.ipa and not ipa_path.exists():
        ipa_path = OUT / "prose_ipa_tokens.json"
    ipa_round6 = "round6" in ipa_path.name
    ipa_rows = load_json(ipa_path)
    head = load_json(args.headwords)
    if isinstance(head, dict):
        head = head.get("rows") or head.get("entries") or next(v for v in head.values() if isinstance(v, list))
    hmap = {h["entry_id"]: h for h in head}
    tmap = {(t["no"], t["tok"]): t for t in tokens}
    imap = {(r["entry_id"], int(r["tok"])): r for r in ipa_rows}

    avail = [int(k) for k in summary.keys() if str(k).isdigit()]
    PAGES = parse_pages(args.pages, avail)
    # Number only the pages being assembled (1..N over the requested range, in reading order).
    out_dir = Path(args.out_dir) if args.out_dir else OUT
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = args.prefix or ("prose_5fields_draft_p%d-%d" % (PAGES[0], PAGES[-1]))
    rows = []; seq = 0
    status_counts = Counter(); status_by_page = {n: Counter() for n in PAGES}
    gold_rows = 0
    for n in PAGES:
        for e in summary[str(n)]["entries"]:
            eid = e["entry_id"]; seq += 1
            if eid not in hmap:
                raise SystemExit("entry %s missing from headwords file %s" % (eid, args.headwords))
            hw = hmap[eid]; b = bounds[eid]
            tls = sorted([t for t in tokens if t["no"] == eid], key=lambda t: t["tok"])
            base_missing = []; tone_missing = []; mismatch = []; min_tone_conf = []; sims = []
            gold_parts = []; uncertain_pos = []; confirmed_notes = []; detail = []
            row_has_gold = bool(tls) and all((eid, int(t["tok"])) in PROSE_BASE for t in tls)
            if row_has_gold:
                gold_rows += 1
            tokens_auto = []
            for t in tls:
                k = (eid, int(t["tok"]))
                r = imap[k]
                base_ok = r.get("基字状态") == "自动通过"
                base = r.get("基字候选", "") if base_ok else ""
                tone_ok = t.get("tone_status") == "auto"
                tone = t.get("tone_str", "") if tone_ok else ""
                if base_ok and tone_ok:
                    disp = base + tone; tokens_auto.append(True)
                elif base_ok and not tone_ok:
                    disp = base + "?"; tokens_auto.append(False)
                else:
                    disp = "?"; tokens_auto.append(False)
                if not base_ok:
                    base_missing.append(int(t["tok"]))
                if not tone_ok:
                    tone_missing.append("%d(%s)" % (int(t["tok"]), t.get("tone_status", "")))
                if tone_ok and t.get("tone_conf") not in (None, ""):
                    try:
                        min_tone_conf.append(float(t["tone_conf"]))
                    except Exception:
                        pass
                try:
                    if base_ok and r.get("模板相似度") not in (None, ""):
                        sims.append(float(r["模板相似度"]))
                except Exception:
                    pass
                gbase = PROSE_BASE.get(k, "")
                gtone = PROSE_TONE_GOLD_UNRESOLVED.get(k, t.get("tone_str", "")) if gbase else ""
                gpart = (gbase + gtone) if gbase else ""
                if gpart and k in PROSE_UNCERTAIN:
                    gpart += "*"; uncertain_pos.append(str(int(t["tok"])))
                gold_parts.append(gpart)
                if gbase and base_ok and k not in PROSE_UNCERTAIN and base != gbase:
                    mismatch.append("t%d自动%s/手读%s" % (int(t["tok"]), base, gbase))
                if k in USER_CONFIRMED:
                    confirmed_notes.append("t%d:%s" % (int(t["tok"]), USER_CONFIRMED[k]))
                detail.append({
                    "tok": int(t["tok"]), "auto_display": disp,
                    "base_status": r.get("基字状态", ""), "base_candidate": base, "base_method": r.get("基字方法", ""),
                    "base_primary_gold": gbase, "base_uncertain": k in PROSE_UNCERTAIN,
                    "tone_status": t.get("tone_status", ""), "tone": t.get("tone_str", ""),
                    "tone_conf": round(float(t.get("tone_conf", 0.0)), 4), "tone_gold": gtone,
                    "user_confirmed": USER_CONFIRMED.get(k, ""),
                    "x0": t.get("tx0"), "x1": t.get("tx1"), "y0": t.get("a"), "y1": t.get("b"),
                    "trim_applied": r.get("trim_applied", 0),
                })
            ipa_disp = (" ".join(d["auto_display"] for d in detail)) if detail else "?"
            gold_ipa = " ".join(gold_parts) if row_has_gold else ""
            ipa_complete = bool(tls) and all(tokens_auto)
            hw_auto = hw.get("status") == "自动通过"
            first_tok = detail[0] if detail else None
            first_base = (first_tok["base_candidate"] if first_tok["base_status"] == "自动通过" else "") if first_tok else ""
            # Plain ✓/✗ wording: ✓ = that side passed the automatic gate; ✗ = still needs review (not "wrong").
            if mismatch:
                whole = "基字与手读不符-需复核"
            elif ipa_complete and hw_auto and uncertain_pos:
                whole = "中文✓ 音标✓（含手读不确定）"
            elif ipa_complete and hw_auto:
                whole = "中文✓ 音标✓"
            elif ipa_complete and not hw_auto:
                whole = "中文✗ 音标✓"
            elif hw_auto and not ipa_complete:
                whole = "中文✓ 音标✗"
            else:
                whole = "中文✗ 音标✗"
            notes = []
            if mismatch:
                notes.append("基字自动与手读gold不一致: " + "; ".join(mismatch))
            if not tls:
                notes.append("全书批处理：该条未切出任何音节token（无可用音标，待人工复核）")
            if tone_missing:
                notes.append("调符待核: " + ",".join(tone_missing))
            if base_missing:
                notes.append("基字拒识: t" + ",t".join(str(x) for x in base_missing))
            if not hw_auto:
                extra = hw.get("visual_hold_reason") or hw.get("hold_reasons") or ""
                notes.append("词目%s%s" % (hw.get("status", ""), ("（" + str(extra)[:60] + "）") if extra else ""))
            if uncertain_pos:
                notes.append("自动/复核音标涉及手读不确定音节 t" + ",t".join(uncertain_pos) + "（标*，不计严格分母）")
            if row_has_gold and gold_ipa != ipa_disp:
                notes.append("复核参考音标见 gold 列")
            wbox = hw.get("block_box") or [None, None, None, None]
            ibox = hw.get("input_box_inner") or [None, None, None, None]
            hcrop = str(e.get("headline_crop_path", ""))
            if hcrop.startswith("pilot/"):
                hcrop = hcrop[len("pilot/"):]
            rows.append({
                "序号": seq, "页数": n, "首字音节": first_base, "词语音标": ipa_disp,
                "词语中文": hw.get("headword_final_candidate", "") if hw_auto else "",
                "词目中文状态": hw.get("status", ""),
                "词目中文置信均值": hw.get("mean_conf", ""), "词目中文最低置信": hw.get("min_conf", ""),
                "词目中文支持": hw.get("support", ""), "词目中文原候选": hw.get("headword_raw_candidate", ""),
                "词目中文置信档": hw.get("conf_tier", ""),
                "音标状态": "自动通过" if ipa_complete else "待核",
                "基字缺口": ",".join("t%d" % x for x in base_missing),
                "调符缺口": ",".join(tone_missing),
                "最低调符置信": ("%.4f" % min(min_tone_conf)) if min_tone_conf else "",
                "最低整词模板相似度": ("%.4f" % min(sims)) if sims else "",
                "整条状态": whole,
                "复核参考音标_gold": gold_ipa,
                "复核参考_不确定音节": ",".join(uncertain_pos),
                "用户确认值": "; ".join(confirmed_notes),
                "备注": "；".join(notes),
                "entry_id": eid, "列": e.get("col", ""), "栏内序号": e.get("entry_in_col", ""),
                "页内序号": e.get("global_index", ""), "行ID": b.get("line_id", ""),
                "头行y0": b.get("y0", ""), "头行y1": b.get("y1", ""),
                "头行x0": b.get("line_x0", ""), "头行x1": b.get("line_x1", ""),
                "IPA区x0": (b.get("ipa_region") or [None, None])[0] if b.get("ipa_region") else "",
                "IPA区x1": (b.get("ipa_region") or [None, None])[1] if b.get("ipa_region") else "",
                "词目框x0": wbox[0] if wbox[0] is not None else "", "词目框y0": wbox[1] if wbox[1] is not None else "",
                "词目框x1": wbox[2] if wbox[2] is not None else "", "词目框y1": wbox[3] if wbox[3] is not None else "",
                "词目内框x0": ibox[0] if ibox[0] is not None else "", "词目内框y0": ibox[1] if ibox[1] is not None else "",
                "词目内框x1": ibox[2] if ibox[2] is not None else "", "词目内框y1": ibox[3] if ibox[3] is not None else "",
                "词目块图": hw.get("crop_path", ""), "词目内图": hw.get("inner_crop_path", ""),
                "头行图": hcrop,
                "音标逐音节明细_json": json.dumps(detail, ensure_ascii=False),
            })
            status_counts[whole] += 1; status_by_page[n][whole] += 1

    csvp = out_dir / (prefix + ".csv"); jsonp = out_dir / (prefix + ".json")
    with open(csvp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    meta = {
        "title": "示例词典正文 页%d–%d 五字段草稿表" % (PAGES[0], PAGES[-1]),
        "summary_source": str(args.summary), "tokens_source": str(args.tokens),
        "trim_source": str(args.trim) if args.trim else "",
        "ipa_source_used": str(ipa_path), "ipa_round6": bool(ipa_round6),
        "headwords_source": str(args.headwords),
        "rows": len(rows), "status_counts": dict(status_counts),
        "status_by_page": {str(n): dict(v) for n, v in status_by_page.items()},
        "gold_registry_rows": gold_rows,
        "notes": [
            "五字段列在前：序号/页数/首字音节/词语音标/词语中文；其余为内部审计列。序号只在本输出内 1..N 连续编号（按页、原页阅读顺序）。",
            "整条状态=中文✓/✗ 音标✓/✗：✓=该侧自动门通过（不等于人工确认），✗=该侧仍有待核项（不等于错）；括号标注手读音节不确定。",
            "自动流程没有通过的字形以 ? 表示缺口，不用手读gold或用户确认值偷偷补全。",
            "复核参考音标_gold 仅为复核对照（来自 reading_labels_prose.py，* 为手读不确定音节），不是自动输出；批量页无手读gold时该列为空。",
            "词语中文仅自动通过条目填写最终候选；待核/拒识条目只保留词目中文原候选供复核，不等于最终值。",
            "序号用本表内编号回查；页内序号/栏内序号/entry_id/坐标/裁图路径用于回查原页。",
        ],
    }
    json.dump({"meta": meta, "rows": rows}, open(jsonp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("summary:", args.summary)
    print("ipa source:", ipa_path, "(round6)" if ipa_round6 else "(round5)")
    print("pages:", PAGES, "rows:", len(rows), "gold_rows:", gold_rows, "status:", dict(status_counts))
    for n in PAGES:
        print(" page", n, dict(status_by_page[n]))
    print("wrote", csvp, jsonp)
    return rows, meta


if __name__ == "__main__":
    main()
