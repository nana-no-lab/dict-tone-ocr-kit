"""Small openpyxl helpers for clean tables and note sheets."""
from __future__ import annotations
from typing import Mapping, Sequence


def _styles():
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    head_fill = PatternFill("solid", fgColor="1F4E78")
    head_font = Font(bold=True, color="FFFFFF", size=11)
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    return head_fill, head_font, border, Alignment


def write_table(ws, headers: Sequence[str], rows: Sequence[Sequence], widths: Mapping[str, float] | None = None,
                freeze_panes: str = "A2", auto_filter: bool = True) -> None:
    """Write a styled table with a bold header, widths, frozen panes and an autofilter."""
    from openpyxl.utils import get_column_letter
    head_fill, head_font, border, Alignment = _styles()
    ws.append(list(headers))
    for row in rows:
        ws.append(list(row))
    for j, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=j)
        c.fill = head_fill
        c.font = head_font
        c.border = border
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(j)].width = (widths or {}).get(h, 14)
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = freeze_panes
    if rows and auto_filter:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"
    for row_idx in range(2, len(rows) + 2):
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=row_idx, column=col_idx)
            c.border = border
            c.alignment = Alignment(vertical="center")


def write_notes(ws, notes: Sequence[tuple[str, str]], widths: tuple[float, float] = (28, 110)) -> None:
    """Write a two-column notes sheet with wrapped descriptions."""
    from openpyxl.styles import Font
    head_fill, head_font, border, Alignment = _styles()
    ws.column_dimensions["A"].width = widths[0]
    ws.column_dimensions["B"].width = widths[1]
    ws.append(["项目", "说明"])
    for a, b in notes:
        ws.append([a, b])
    for j in (1, 2):
        c = ws.cell(row=1, column=j)
        c.fill = head_fill
        c.font = head_font
        c.border = border
    for i in range(2, len(notes) + 2):
        a = ws.cell(row=i, column=1)
        b = ws.cell(row=i, column=2)
        a.font = Font(bold=True)
        for c in (a, b):
            c.alignment = Alignment(vertical="top", wrap_text=True)
            c.border = border
