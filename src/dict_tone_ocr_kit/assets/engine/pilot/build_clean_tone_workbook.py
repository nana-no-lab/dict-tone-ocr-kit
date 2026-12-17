# -*- coding: utf-8 -*-
"""Build the user-facing clean workbook from the full-book draft.

Sheets:
  - 纯净全表: exactly 序号/页数/首字音节/词语音标/词语中文/整条状态
  - 首调值统计: counts by first-syllable tone
  - 首调_<tone>: entries with an automatically accepted first-syllable tone
  - 首调_待核: entries whose first-syllable tone is low/unresolved or has no token
  - 音节表: exactly 首字音节/首字调值/页数 (distinct syllable+tone; pages joined by 、)
  - 说明: reading notes and limitations

No recognition is done here; this only regroups existing draft/tokens. 调值 uses the first
token's automatic tone_str verbatim (including compound strings such as 21-35).
"""
from __future__ import annotations
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

CLEAN = ["序号", "页数", "首字音节", "词语音标", "词语中文", "整条状态"]
TONE_COLS = ["首字调值"] + CLEAN
HEAD_FILL = PatternFill("solid", fgColor="1F4E78")
HEAD_FONT = Font(bold=True, color="FFFFFF", size=11)
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
KEY_FILL = PatternFill("solid", fgColor="F7FBFF")


def tone_sort_key(t):
    if t == "待核":
        return (1, [])
    return (0, [int(x) for x in str(t).split("-") if x.isdigit()] or [999] + [str(t)])


def make_sheet(wb, title, header, rows, widths):
    ws = wb.create_sheet(title)
    ws.append(header)
    for r in rows:
        ws.append(r)
    for j, h in enumerate(header, 1):
        c = ws.cell(row=1, column=j)
        c.fill = HEAD_FILL; c.font = HEAD_FONT; c.border = BORDER
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(j)].width = widths.get(h, 14)
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = "A1:%s%d" % (get_column_letter(len(header)), len(rows) + 1)
    for i in range(2, len(rows) + 2):
        for j in range(1, len(header) + 1):
            c = ws.cell(row=i, column=j)
            c.border = BORDER
            h = header[j - 1]
            c.alignment = Alignment(vertical="center", wrap_text=(h in ("备注", "说明", "词语中文")))
            if j <= 3:
                c.fill = KEY_FILL
                if h in ("序号", "页数", "首字调值", "首字音节"):
                    c.alignment = Alignment(horizontal="center", vertical="center")
            if h in ("首字调值", "首字音节"):
                c.font = Font(bold=(h == "首字调值"))
    return ws


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", default=str(HERE / "batches/fullbook/fullbook_draft.csv"))
    ap.add_argument("--tokens", default=str(HERE / "batches/fullbook/prose_headline_tokens.json"))
    ap.add_argument("--out", default=str(ROOT / "prose_fullbook_纯净版_首调分类.xlsx"))
    a = ap.parse_args()

    draft = list(csv.DictReader(open(a.draft, encoding="utf-8-sig", newline="")))
    tokj = json.load(open(a.tokens, encoding="utf-8"))
    first = {}
    for t in tokj["tokens"]:
        eid = t["no"]
        if eid not in first or int(t["tok"]) < int(first[eid]["tok"]):
            first[eid] = t

    by_tone = defaultdict(list)
    stat = defaultdict(lambda: {"n": 0, "base_auto": 0, "pair_auto": 0, "all_auto": 0})
    syl_pages = defaultdict(set)
    clean_rows = []
    n_pending_none = 0
    for r in draft:
        clean = [int(r["序号"]), int(r["页数"]), r["首字音节"], r["词语音标"], r["词语中文"], r["整条状态"]]
        clean_rows.append(clean)
        eid = r["entry_id"]
        ft = first.get(eid)
        if ft is not None and ft.get("tone_status") == "auto" and ft.get("tone_str", "") != "":
            tone = str(ft["tone_str"])
        else:
            tone = "待核"
            if ft is None:
                n_pending_none += 1
        by_tone[tone].append(clean)
        st = stat[tone]
        st["n"] += 1
        base_ok = bool(r["首字音节"])
        if base_ok:
            st["base_auto"] += 1
        if base_ok and tone != "待核":
            st["pair_auto"] += 1
            syl_pages[(r["首字音节"], tone)].add(int(r["页数"]))
        if r["整条状态"] in ("中文✓ 音标✓", "中文✓ 音标✓（含手读不确定）"):
            st["all_auto"] += 1

    wb = Workbook()
    wb.remove(wb.active)
    W6 = {"序号": 7, "页数": 7, "首字音节": 11, "词语音标": 34, "词语中文": 19, "整条状态": 26}
    W7 = {"首字调值": 12, **W6}
    # 1 clean full table: exactly the six requested columns
    make_sheet(wb, "纯净全表", CLEAN, clean_rows, W6)

    # 2 statistics
    tones = sorted([t for t in by_tone if t != "待核"], key=tone_sort_key) + (["待核"] if "待核" in by_tone else [])
    total = len(draft)
    stats_rows = []
    for t in tones:
        s = stat[t]
        stats_rows.append([t, s["n"], s["base_auto"], s["pair_auto"], s["all_auto"], round(s["n"] / total, 4)])
    totals = {k: sum(stat[t][k] for t in tones) for k in ("n", "base_auto", "pair_auto", "all_auto")}
    stats_rows.append(["合计", totals["n"], totals["base_auto"], totals["pair_auto"], totals["all_auto"], 1.0])
    ws = make_sheet(wb, "首调值统计",
                    ["首字调值", "条目数", "首字音节自动通过", "音节表可用(音节+调值均自动)", "两侧全自动条目", "占全部条目"],
                    stats_rows, {"首字调值": 14, "条目数": 11, "首字音节自动通过": 18, "音节表可用(音节+调值均自动)": 28, "两侧全自动条目": 15, "占全部条目": 12})
    for i in range(2, len(stats_rows) + 2):
        c = ws.cell(row=i, column=6)
        if isinstance(c.value, (int, float)):
            c.number_format = "0.00%"
    # 3 tone sheets
    for t in tones:
        if t == "待核":
            continue
        rows = [[t] + clean for clean in by_tone[t]]
        make_sheet(wb, "首调_" + t, TONE_COLS, rows, W7)
    # 4 pending sheet
    if "待核" in by_tone:
        rows = [["待核"] + clean for clean in by_tone["待核"]]
        make_sheet(wb, "首调_待核", TONE_COLS, rows, W7)

    # 5 syllable table: exactly three columns, distinct (syllable, tone), pages joined
    s_rows = []
    for (syl, tone), pages in sorted(syl_pages.items(), key=lambda kv: (tone_sort_key(kv[0][1]), kv[0][0])):
        s_rows.append([syl, tone, "、".join(str(p) for p in sorted(pages))])
    make_sheet(wb, "音节表", ["首字音节", "首字调值", "页数"], s_rows,
               {"首字音节": 13, "首字调值": 12, "页数": 72})
    for i in range(2, len(s_rows) + 2):
        wb["音节表"].cell(row=i, column=3).alignment = Alignment(vertical="center", wrap_text=True)

    # 6 notes
    ws = wb.create_sheet("说明")
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 118
    notes = [
        ("这个文件是什么", "全书页8–506正文的五字段草稿读表版：纯净全表 + 按首字调值分类的小表 + 音节表 + 统计/说明。只重排/筛选已有结果，没有重新识别，也没有改原详细底稿 prose_draft_fullbook.xlsx。"),
        ("范围与页数", "本表覆盖原书印刷页8–506的正文普通词典词条，共499页、11,653条。表中的“页数”是书上印刷页码，不是Excel行号/序号；正文词条从第8页开始，原书前面的第1–7页是正文前内容/表式参考页，不是这种普通词典词条，所以页数最小为8。若要连续页序，可另算“页数-7”，但不要改原页码，否则翻原书核对会对不上。"),
        ("序号与页数", "序号：本表内按原书页序/栏序/条目顺序的连续编号1–11653；页数：原书印刷页码。"),
        ("纯净全表", "只保留六列：序号 / 页数 / 首字音节 / 词语音标 / 词语中文 / 整条状态。首字音节只在首音节的基字自动通过时填写；词语音标里 ? 表示该处自动流程未通过（基字缺失或调符待核）；词语中文只在中文词目自动通过时填写，否则留空。"),
        ("整条状态怎么读", "✓=该侧自动门通过（不等于人工确认）；✗=该侧仍有待核项（不等于错）。中文✓ 音标✓=两侧全自动；中文✗ 音标✓=音标全自动、中文待核/拒识；中文✓ 音标✗=中文自动、音标仍有?/缺口；中文✗ 音标✗=两边都还要核对。"),
        ("状态统计", "中文✓ 音标✓ 2,934条；中文✓ 音标✓（含手读不确定）6条；中文✗ 音标✓ 1,132条；中文✓ 音标✗ 5,337条；中文✗ 音标✗ 2,244条；合计11,653条。两侧全自动共2,940条（25.23%），其中6条含手读不确定音节，仅页8–11。"),
        ("首字调值口径", "取每条第一个音节token的调符自动结果（tone_status=auto）的调值串，原样分类，共21种自动调值串：单值21/22/23/33/35/53/55，以及连写/变调串（如21-35、21-55、22-35、22-55、23-35、23-55、33-35、33-55、53-55、55-22、55-23、55-33、55-35、55-53）。若首音节调符为low/unresolved或整条未切出token，则归入“首调_待核”，不猜调值。"),
        ("首调分类小表", "每个“首调_XX”工作表只收首字调值为XX的条目，比纯净全表多第一列“首字调值”方便核对，其余六列相同。即使该条后面音节/中文还有待核，只要首字调值自动通过就归入对应调值表；所以小表不是“全条已确认”的含义，请看整条状态。"),
        ("首调_待核", "首音节调值未自动通过的577条（首调low/unresolved或整条无token；本轮结构补漏后零token条目为0），全部在这里；不硬分到任何调值表。"),
        ("音节表口径", "三列：首字音节 / 首字调值 / 页数。只收首音节“基字自动通过 + 首调值自动通过”的条目（共%d条）；相同（首字音节、首字调值）合并一行，页数为该书出现过的印刷页码升序去重，用“、”分隔。首字或调值待核的条目不进音节表，可在全表/待核小表查。" % totals["pair_auto"]),
        ("数据限制（重要）", "这是自动流程生成的可筛选草稿，不是人工校订成品。v3结构补漏已让全部32条原零token条目恢复出token（30条v2通用回退+2条候选括号重试），总token 27,020；其中p242_L_e02末尾多切出一个定义标记噪声token，已标?且待核，不影响其自动音节。页8–11手读回归154/154确定全对（含不确定共165/203自动）。独立抽样QA（seed=20261217，抽页73/320/200/234/58/180，6页146条）核对364个自动通过字段：中文词目109/109可判一致+1不清、首字音节110/110、首字调值144/144，wrong=0；但这是小样本、非严格盲测，仅代表本样本，不代表全书无错。"),
        ("原始详细底稿", "需要看置信、缺口、逐音节明细、坐标、复核参考等去用旧的 prose_draft_fullbook.xlsx（工作表：全书草稿/怎么看这张表）。本读表版只做分类展示，没有改识别结果。"),
    ]
    ws.append(["项目", "说明"])
    for j in (1, 2):
        c = ws.cell(row=1, column=j); c.fill = HEAD_FILL; c.font = HEAD_FONT; c.border = BORDER
    for k, v in notes:
        ws.append([k, v])
    for i in range(2, len(notes) + 2):
        ws.cell(row=i, column=1).font = Font(bold=True)
        ws.cell(row=i, column=1).alignment = Alignment(vertical="top", wrap_text=True)
        ws.cell(row=i, column=2).alignment = Alignment(vertical="top", wrap_text=True)
        ws.cell(row=i, column=1).border = BORDER; ws.cell(row=i, column=2).border = BORDER
        ws.row_dimensions[i].height = 46
    wb.save(a.out)
    print("saved", a.out)
    print("draft rows", len(draft), "tone categories", len(tones), "tone sheets", len([t for t in tones if t != "待核"]),
          "pending", len(by_tone.get("待核", [])), "pending no-token", n_pending_none,
          "syllable rows", len(s_rows), "syllable entries", totals["pair_auto"])
    for t in tones:
        s = stat[t]
        print(t, s["n"], "base_auto", s["base_auto"], "pair_auto", s["pair_auto"], "all_auto", s["all_auto"])


if __name__ == "__main__":
    main()
