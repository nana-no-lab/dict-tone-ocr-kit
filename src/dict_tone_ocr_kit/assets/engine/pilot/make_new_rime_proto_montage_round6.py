# -*- coding: utf-8 -*-
"""Round6: montage of the 8 clean rime prototypes enabled in grapheme_templates.TABLE_RIME_SRC.

Sources are printed syllable-table pages 34-44 only (no body/test-page crop is used as a prototype).
Output: debug/new_rime_proto_montage_round6.png
"""
from __future__ import annotations
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from grapheme_templates import TABLE_RIME_SRC, ONSET_WIDTH
from PIL import Image, ImageDraw, ImageFont

OUT_PATH = HERE / "debug" / "new_rime_proto_montage_round6.png"
TABLE_DIR = HERE.parent.parent / "音节表识别" / "pdf_34_44"
ROUND6_KEYS = ["oŋ", "ok", "ɔk", "ap", "ɐp", "iep", "uɐt", "ua"]
NOTES = {
    "oŋ": "闭口 o（moŋ 行；调符在 x≥116 不入框）",
    "ok": "闭口 o（fok 行）",
    "ɔk": "开口 ɔ（pɔk 行）",
    "ap": "独立 ap 行",
    "ɐp": "kɐp 行",
    "iep": "iep 行",
    "uɐt": "独立 uɐt 行",
    "ua": "独立 ua 行",
}


def font(size):
    for p in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/arial.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return ImageFont.load_default()


def font_ipa(size):
    # Microsoft YaHei lacks ɔ/ɐ; Arial covers the IPA Extensions used in the labels.
    for p in ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return font(size)


def draw_mixed(d, x, y, text, cn_font, ipa_font, fill):
    """Draw Chinese/Latin text with Arial fallback for IPA letters missing in YaHei (ɔ, ɐ)."""
    cx = x
    for ch in text:
        f = ipa_font if ch in "ɔɐ" else cn_font
        d.text((cx, y), ch, fill=fill, font=f)
        cx += d.textlength(ch, font=f)
    return cx


def main():
    f_title = font(30); f_sub = font(17); f_label = font_ipa(54); f_note = font(18); f_src = font(16)
    f_note_ipa = font_ipa(18); f_sub_ipa = font_ipa(17)
    card_w, card_h = 360, 340
    gap = 20
    cols = 4
    rows = 2
    header_h = 96
    footer_h = 46
    W = cols * card_w + (cols + 1) * gap
    H = header_h + rows * card_h + (rows + 1) * gap + footer_h
    canvas = Image.new("RGB", (W, H), (246, 248, 251))
    d = ImageDraw.Draw(canvas)
    d.text((gap, 16), "Round6 启用的 8 个干净韵母原型（印刷音节表 pdf_34_44；非正文测试页）", fill=(20, 40, 80), font=f_title)
    d.text((gap, 58), "来源文件、页与盒坐标 (x0,y0,x1,y1) 逐项列于卡片；来自 grapheme_templates.TABLE_RIME_SRC 的实际启用项", fill=(70, 80, 95), font=f_sub)
    for i, rime in enumerate(ROUND6_KEYS):
        assert rime in TABLE_RIME_SRC, rime
        pdfpage, (x0, y0, x1, y1) = TABLE_RIME_SRC[rime]
        assert isinstance(pdfpage, int) and 34 <= pdfpage <= 44, (rime, pdfpage)
        src_path = TABLE_DIR / ("page_%03d.png" % pdfpage)
        g = Image.open(src_path).convert("L")
        crop = g.crop((x0, y0, x1 + 1, y1 + 1))
        fx = 6
        big = crop.resize((crop.width * fx, crop.height * fx), Image.Resampling.LANCZOS).convert("RGB")
        cx = gap + (i % cols) * (card_w + gap)
        cy = header_h + gap + (i // cols) * (card_h + gap)
        d.rounded_rectangle([cx, cy, cx + card_w - 1, cy + card_h - 1], radius=14, fill=(255, 255, 255), outline=(180, 195, 215), width=2)
        # big IPA label (left) + ordinal badge (right)
        d.text((cx + 20, cy + 12), rime, fill=(10, 50, 130), font=f_label)
        badge = "启用 #%d" % (i + 1)
        tw = d.textlength(badge, font=f_src)
        d.rounded_rectangle([cx + card_w - 20 - tw - 18, cy + 24, cx + card_w - 20, cy + 54], radius=10, fill=(225, 238, 255))
        d.text((cx + card_w - 20 - tw - 9, cy + 29), badge, fill=(20, 70, 140), font=f_src)
        # actual prototype crop enlarged
        box_y0 = cy + 86
        px = cx + (card_w - big.width) // 2
        py = box_y0 + (140 - big.height) // 2
        d.rectangle([cx + 18, box_y0, cx + card_w - 19, box_y0 + 139], fill=(248, 250, 252), outline=(220, 228, 238), width=1)
        canvas.paste(big, (px, py))
        # notes + source coordinates
        draw_mixed(d, cx + 18, cy + 234, NOTES.get(rime, ""), f_note, f_note_ipa, (40, 50, 65))
        d.text((cx + 18, cy + 264), "来源 pdf p%d  %s" % (pdfpage, src_path.name), fill=(80, 90, 105), font=f_src)
        d.text((cx + 18, cy + 286), "盒 (x0,y0,x1,y1)=(%d,%d,%d,%d)" % (x0, y0, x1, y1), fill=(80, 90, 105), font=f_src)
        d.text((cx + 18, cy + 308), "TABLE_RIME_SRC[%r]  原型 %dx%d px" % (rime, x1 - x0 + 1, y1 - y0 + 1), fill=(110, 120, 135), font=font(14))
    fy = H - footer_h + 4
    d.line([(gap, fy - 8), (W - gap, fy - 8)], fill=(190, 200, 215), width=2)
    draw_mixed(d, gap, fy, "同时新增 ONSET_WIDTH：m=%d、n=%d（页5干净原词 mou/niu 墨迹列量得）；uɐi/uai 试后与 ai/ɐi/ek 冲突、导致确定样本退化，未启用。所有原阈值未改。" % (ONSET_WIDTH["m"], ONSET_WIDTH["n"]), f_sub, f_sub_ipa, (60, 70, 85))
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(OUT_PATH)
    print("wrote", OUT_PATH, canvas.size)


if __name__ == "__main__":
    main()
