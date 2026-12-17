# -*- coding: utf-8 -*-
"""Build a human review worklist workbook from the current full-book draft.

Categories (mutually exclusive):
  P1 首字待核: first-syllable base missing OR first-syllable tone not auto; these affect the
     by-tone subtables / syllable table most directly.
  P2 后续或中文待核: first syllable base+tone auto, but the entry is not fully automatic.
  P3 可抽查_全自动: both sides fully automatic (optional human spot-check).

The workbook only regroups existing statuses and links to existing crops; no recognition.
"""
from __future__ import annotations
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DRAFT = HERE / "batches/fullbook/fullbook_draft.csv"
TOKENS = HERE / "batches/fullbook/prose_headline_tokens.json"
OUT = ROOT / "prose_fullbook_人工复核清单.xlsx"

HEAD_FILL = PatternFill("solid", fgColor="1F4E78")
HEAD_FONT = Font(bold=True, color="FFFFFF", size=11)
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
FILLS = {"P1": PatternFill("solid", fgColor="FCE4D6"), "P2": PatternFill("solid", fgColor="FFF2CC"), "P3": PatternFill("solid", fgColor="E2EFDA")}
LINK_FONT = Font(color="0563C1", underline="single", size=10)


def make_sheet(wb, title, header, rows, widths, link_cols=()):
    ws = wb.create_sheet(title)
    ws.append(header)
    for row in rows:
        ws.append(row)
    for j, h in enumerate(header, 1):
        c = ws.cell(row=1, column=j)
        c.fill = HEAD_FILL; c.font = HEAD_FONT; c.border = BORDER
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(j)].width = widths.get(h, 12)
    ws.row_dimensions[1].height = 28
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = "A1:%s%d" % (get_column_letter(len(header)), len(rows) + 1)
    for i in range(2, len(rows) + 2):
        for j in range(1, len(header) + 1):
            c = ws.cell(row=i, column=j)
            c.border = BORDER
            h = header[j - 1]
            c.alignment = Alignment(vertical="center", wrap_text=(h in ("备注", "复核重点")))
            if h == "优先级":
                c.fill = FILLS.get(str(c.value), PatternFill()); c.font = Font(bold=True)
                c.alignment = Alignment(horizontal="center", vertical="center")
            if j <= 5:
                if h in ("序号", "页数", "首字调值"):
                    c.alignment = Alignment(horizontal="center", vertical="center")
            if h in link_cols and c.value:
                c.hyperlink = str(c.value)
                c.value = "打开" + h
                c.font = LINK_FONT
                c.alignment = Alignment(horizontal="center", vertical="center")
    return ws


def main():
    draft = list(csv.DictReader(open(DRAFT, encoding="utf-8-sig", newline="")))
    tokj = json.load(open(TOKENS, encoding="utf-8"))
    first = {}
    for t in tokj["tokens"]:
        eid = t["no"]
        if eid not in first or int(t["tok"]) < int(first[eid]["tok"]):
            first[eid] = t
    buckets = defaultdict(list)
    counts = Counter()
    for r in draft:
        eid = r["entry_id"]; ft = first.get(eid)
        tone_auto = bool(ft and ft.get("tone_status") == "auto" and ft.get("tone_str", "") != "")
        tone = str(ft["tone_str"]) if tone_auto else "待核"
        base_ok = bool(r["首字音节"])
        full_auto = r["整条状态"] in ("中文✓ 音标✓", "中文✓ 音标✓（含手读不确定）")
        if full_auto:
            pri = "P3"; focus = "可选抽查：两侧全自动（✓只是自动门通过，不是人工确认）"
        elif not (base_ok and tone_auto):
            pri = "P1"
            bits = []
            if not base_ok:
                bits.append("首字音节缺")
            if not tone_auto:
                bits.append("首调待核")
            focus = "；".join(bits) + "（影响首调分类/音节表）"
        else:
            pri = "P2"; focus = "首字已自动；后续音标或中文词目待核"
        counts[pri] += 1
        if pri == "P1":
            counts["P1_首字缺"] += (not base_ok)
            counts["P1_首调待核"] += (not tone_auto)
        for k in ("词目块图", "头行图"):
            p = r.get(k, "")
            if p and not Path(p).is_absolute():
                p = HERE / p
            # link text uses relative-to-pilot path
            r[k + "_link"] = str(p)
        clean = [r[h] for h in ("序号", "页数", "首字音节")]
        row = [pri, focus, int(r["序号"]), int(r["页数"]), r["首字音节"], tone,
               r["词语音标"], r["词语中文"], r["整条状态"], r["备注"], r["词目块图_link"], r["头行图_link"]]
        buckets[pri].append(row)
    header = ["优先级", "复核重点", "序号", "页数", "首字音节", "首字调值", "词语音标", "词语中文", "整条状态", "备注", "词目块图", "头行图"]
    widths = {"优先级": 7, "复核重点": 34, "序号": 7, "页数": 7, "首字音节": 11, "首字调值": 10,
              "词语音标": 30, "词语中文": 18, "整条状态": 24, "备注": 42, "词目块图": 9, "头行图": 9}
    wb = Workbook()
    wb.remove(wb.active)
    stats = [("合计", len(draft)), ("P1 首字待核（优先人工）", counts["P1"]), ("  其中首字音节缺", counts["P1_首字缺"]),
             ("  其中首调待核", counts["P1_首调待核"]), ("P2 后续或中文待核", counts["P2"]), ("P3 两侧全自动（可选抽查）", counts["P3"])]
    ws = wb.create_sheet("复核说明")
    ws.column_dimensions["A"].width = 34; ws.column_dimensions["B"].width = 112
    notes = [
        ("这是什么", "全书页8–506草稿的人工复核工作清单，按优先级把同一批条目分组；只重新分组/加原图链接，没有改识别结果。"),
        ("怎么用", "优先看 P1 首字待核（影响按首调分类小表和音节表）；再看 P2 后续音节/中文待核；P3 是所有自动字段都通过的，可选抽查，不用先看。每行右侧“词目块图/头行图”列点开可看原页裁片（或按路径在 独立词条试核/pilot/ 下打开）。"),
        ("优先级口径", "P1 = 首字音节缺失 或 首调值未自动通过；P2 = 首字音节+首调都自动，但整条不是两侧全自动（后续基字/调符缺口或中文词目待核/拒识）；P3 = 整条状态 中文✓ 音标✓（含手读不确定6条也在P3，状态列注明）。"),
        ("状态提醒", "✓=自动门通过，不等于人工确认；✗=仍有待核项，不等于一定错。词语音标里的 ? 是自动流程没有通过的位置；词语中文空白表示中文词目未自动通过（可看详细底稿的 词目中文原候选）。"),
        ("已知数字", "P1=%d条（首字音节缺%d、首调待核%d，可重叠）；P2=%d条；P3=%d条；合计%d条。" % (counts["P1"], counts["P1_首字缺"], counts["P1_首调待核"], counts["P2"], counts["P3"], len(draft))),
        ("图像与依据", "头行图/词目块图来自原页独立渲染的裁片；详细置信、缺口原因、坐标与逐音节明细见 prose_draft_fullbook.xlsx 或 batches/fullbook/fullbook_draft.csv。全书除页8–11小样本外无人工金标准；本清单不替代确认，只减少盲查。"),
        ("当前版本", "v3结构补漏后：零token词条0（30+2条原零token均已恢复出token，p242末尾多出一个定义标记噪声?已标待核）；两侧全自动2,940/11,653。"),
    ]
    ws.append(["项目", "说明"])
    for j in (1, 2):
        c = ws.cell(row=1, column=j); c.fill = HEAD_FILL; c.font = HEAD_FONT; c.border = BORDER
    for k, v in notes:
        ws.append([k, v])
    for i in range(2, len(notes) + 2):
        ws.cell(row=i, column=1).font = Font(bold=True)
        for j in (1, 2):
            ws.cell(row=i, column=j).alignment = Alignment(vertical="top", wrap_text=True)
            ws.cell(row=i, column=j).border = BORDER
        ws.row_dimensions[i].height = 44
    for pri, title in (("P1", "P1_首字待核"), ("P2", "P2_后续或中文待核"), ("P3", "P3_可抽查_全自动")):
        make_sheet(wb, title, header, buckets[pri], widths, link_cols=("词目块图", "头行图"))
    wb.save(OUT)
    print("saved", OUT, "counts", dict(counts), "links exist:", all(Path(r[10]).exists() and Path(r[11]).exists() for rows in buckets.values() for r in rows[:200]))
    for pri in ("P1", "P2", "P3"):
        print(title if False else pri, len(buckets[pri]))


if __name__ == "__main__":
    main()
