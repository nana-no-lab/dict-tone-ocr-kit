# -*- coding: utf-8 -*-
"""Build a readable Excel copy of any five-field draft CSV (default: root pages8-11 copy).

Usage:
  python make_draft_xlsx.py
  python make_draft_xlsx.py --csv ../../prose_draft_p12-15.csv --xlsx ../../prose_draft_p12-15.xlsx \
      --title "页12–15" --source-note "batch_p12_15/p12-15_draft.csv（round7冒烟）"
"""
import argparse, csv
from collections import Counter
from pathlib import Path
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def build(src, dst, sheet_title="五字段草稿", scope_title="页8–11", source_note=""):
    rows = list(csv.reader(open(src, encoding="utf-8-sig", newline="")))
    header, data = rows[0], rows[1:]
    st_idx = header.index("整条状态") if "整条状态" in header else None
    status_counts = Counter(r[st_idx] for r in data) if st_idx is not None else Counter()
    wb = Workbook(); ws = wb.active; ws.title = sheet_title
    head_fill = PatternFill("solid", fgColor="1F4E78"); head_font = Font(bold=True, color="FFFFFF", size=11)
    thin = Side(style="thin", color="BFBFBF"); border = Border(left=thin, right=thin, top=thin, bottom=thin)
    status_fill = {
        "中文✓ 音标✓": PatternFill("solid", fgColor="E2EFDA"),
        "中文✓ 音标✓（含手读不确定）": PatternFill("solid", fgColor="FFF2CC"),
        "中文✗ 音标✓": PatternFill("solid", fgColor="DDEBF7"),
        "中文✓ 音标✗": PatternFill("solid", fgColor="FCE4D6"),
        "中文✗ 音标✗": PatternFill("solid", fgColor="F2F2F2"),
    }
    widths = {
        "序号": 6, "页数": 6, "首字音节": 10, "词语音标": 34, "词语中文": 18,
        "词目中文状态": 11, "词目中文置信均值": 10, "词目中文最低置信": 10, "词目中文支持": 9,
        "词目中文原候选": 18, "词目中文置信档": 8, "音标状态": 10, "基字缺口": 10, "调符缺口": 14,
        "最低调符置信": 9, "最低整词模板相似度": 10, "整条状态": 26, "复核参考音标_gold": 34,
        "复核参考_不确定音节": 10, "用户确认值": 16, "备注": 46, "entry_id": 12, "列": 4,
        "栏内序号": 6, "页内序号": 6, "行ID": 6, "头行y0": 7, "头行y1": 7, "头行x0": 7, "头行x1": 7,
        "IPA区x0": 7, "IPA区x1": 7, "词目框x0": 7, "词目框y0": 7, "词目框x1": 7, "词目框y1": 7,
        "词目内框x0": 7, "词目内框y0": 7, "词目内框x1": 7, "词目内框y1": 7, "词目块图": 36,
        "词目内图": 36, "头行图": 32, "音标逐音节明细_json": 30,
    }
    ws.append(header)
    for r in data:
        ws.append(r)
    for j, h in enumerate(header, 1):
        c = ws.cell(row=1, column=j); c.fill = head_fill; c.font = head_font
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True); c.border = border
        ws.column_dimensions[get_column_letter(j)].width = widths.get(h, 12)
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "F2"
    ws.auto_filter.ref = "A1:%s%d" % (get_column_letter(len(header)), len(data) + 1)
    key_fill = PatternFill("solid", fgColor="F7FBFF")
    for i in range(2, len(data) + 2):
        for j in range(1, 6):
            ws.cell(row=i, column=j).fill = key_fill
            ws.cell(row=i, column=j).font = Font(bold=(j == 1))
        ws.cell(row=i, column=1).alignment = Alignment(horizontal="center", vertical="center")
        ws.cell(row=i, column=2).alignment = Alignment(horizontal="center", vertical="center")
        for j in range(1, len(header) + 1):
            c = ws.cell(row=i, column=j); c.border = border
            if j not in (1, 2):
                c.alignment = Alignment(vertical="center", wrap_text=(header[j - 1] in ("备注", "音标逐音节明细_json")))
        if st_idx is not None:
            sc = ws.cell(row=i, column=st_idx + 1); sc.fill = status_fill.get(sc.value, PatternFill()); sc.font = Font(bold=True)

    info = wb.create_sheet("怎么看这张表")
    info.column_dimensions["A"].width = 26; info.column_dimensions["B"].width = 110
    def cnt(k): return status_counts.get(k, 0)
    lines = [
        ("读法", "只需要先看 A–E 五列：序号 / 页数 / 首字音节 / 词语音标 / 词语中文。F列起是状态、置信、缺口、复核参考与坐标，供核查用。本表范围：" + scope_title + "，共 %d 条。" % len(data)),
        ("? 占位", "自动流程没有通过的字形写 ?，没有拿手读参考或人工确认值去补全。"),
        ("整条状态怎么读", "整条状态 = 中文✓/✗ + 音标✓/✗。✓ = 该侧自动门通过（不等于人工确认）；✗ = 该侧还有待核项（不等于错）。"),
        ("中文✓ 音标✓", "中文词目自动通过 + 音标每个音节基字与调符全自动。本表共%d条。" % cnt("中文✓ 音标✓")),
        ("中文✓ 音标✓（含手读不确定）", "中文、音标都全自动，但其中有手读 gold 不确定的音节（复核参考列标 *），不计入严格精确率分母。本表共%d条。" % cnt("中文✓ 音标✓（含手读不确定）")),
        ("中文✗ 音标✓", "音标全自动通过，但中文词目未自动通过（待核/拒识，见词目中文状态与原候选）。本表共%d条。" % cnt("中文✗ 音标✓")),
        ("中文✓ 音标✗", "中文词目自动通过，但音标还有缺口（基字拒识或调符未决，音标串里用 ? 占位）。本表共%d条。" % cnt("中文✓ 音标✗")),
        ("中文✗ 音标✗", "中文词目和音标两边都还没全过，都要再看。本表共%d条。" % cnt("中文✗ 音标✗")),
        ("复核参考音标_gold", "主代理手读/复核的参考读法（*为手读不确定音节），只供对照，不是自动识别输出。批量无手读gold的页该列为空。"),
        ("用户确认值", "用户此前确认过的值：33-35 / tsoŋ / pan / tɛ / k'ɐp（仅页8–11相关条目）。"),
        ("数据来源", source_note or "assemble_prose_fields.py 汇总自动输出；同一 CSV 的 Excel 副本，仅做显示排版，未改数据。"),
    ]
    info.append(["项目", "说明"])
    for j in (1, 2):
        c = info.cell(row=1, column=j); c.fill = head_fill; c.font = head_font; c.border = border
    for a_, b_ in lines:
        info.append([a_, b_])
    for i in range(2, len(lines) + 2):
        info.cell(row=i, column=1).font = Font(bold=True)
        info.cell(row=i, column=1).alignment = Alignment(vertical="top")
        info.cell(row=i, column=2).alignment = Alignment(wrap_text=True, vertical="top")
        info.row_dimensions[i].height = 34
    wb.save(dst)
    wb2 = load_workbook(dst, read_only=True); ws2 = wb2[sheet_title]
    print("saved", dst, "bytes", Path(dst).stat().st_size, "sheets", wb2.sheetnames, "rows", ws2.max_row, "cols", ws2.max_column)
    wb2.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(ROOT / "prose_draft_p8-11.csv"))
    ap.add_argument("--xlsx", default=None)
    ap.add_argument("--sheet-title", default="五字段草稿")
    ap.add_argument("--title", default="页8–11")
    ap.add_argument("--source-note", default="")
    a = ap.parse_args()
    src = Path(a.csv); dst = Path(a.xlsx) if a.xlsx else src.with_suffix(".xlsx")
    build(src, dst, a.sheet_title, a.title, a.source_note)


if __name__ == "__main__":
    main()
