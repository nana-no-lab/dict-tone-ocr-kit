# -*- coding: utf-8 -*-
"""Make enlarged visual-review sheets for prose headword crops (round 6).

Default: ALL entries, sheet shows ONLY entry_id + the bracket-inclusive enlarged crop, so the
viewer reads the printed glyphs without being anchored by the OCR candidate (independent visual
check).  --annotate adds status/candidate text for a review-by-eye sheet of uncertain items.

Usage (from pilot/):
  python prose_headwords_review.py
  python prose_headwords_review.py --annotate --status 待核,拒识 --out-dir ../output/prose_headwords_attention
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE / "output"
DEBUG = HERE / "debug"

CJK_FONT_CANDIDATES = [
    "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/simsun.ttc", "C:/Windows/Fonts/Deng.ttf",
]
LATIN_FONT_CANDIDATES = [
    "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/DejaVuSans.ttf",
]


def load_font(candidates, size):
    for p in candidates:
        try:
            if Path(p).exists():
                return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=str(OUT / "prose_headwords.json"))
    ap.add_argument("--out-dir", default=str(DEBUG / "_prose_headwords_sheets"))
    ap.add_argument("--status", default="", help="comma-separated status filter, e.g. 待核,拒识; default all")
    ap.add_argument("--pages", default="", help="comma-separated printed pages; default all")
    ap.add_argument("--rows", type=int, default=8)
    ap.add_argument("--scale", type=int, default=4)
    ap.add_argument("--name-prefix", default="sheet")
    ap.add_argument("--annotate", action="store_true", help="draw status and OCR candidate next to id (for attention sheets)")
    args = ap.parse_args()

    rs = json.load(open(args.json, encoding="utf-8"))
    if args.status:
        keep = set(x.strip() for x in args.status.split(",") if x.strip())
        rs = [r for r in rs if r["status"] in keep]
    if args.pages:
        keep_p = set(int(x) for x in args.pages.split(",") if x.strip())
        rs = [r for r in rs if int(r["printed_page"]) in keep_p]
    if not rs:
        print("no entries selected")
        return
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    # remove old sheets with same prefix to avoid stale leftovers
    for old in out_dir.glob(args.name_prefix + "_*.png"):
        try:
            old.unlink()
        except Exception:
            pass

    rows = []
    for r in rs:
        crop = Image.open(HERE / r["crop_path"]).convert("L")
        img = crop.resize((crop.width * args.scale, crop.height * args.scale), Image.LANCZOS).convert("RGB")
        rows.append((r, img))
    font = load_font(LATIN_FONT_CANDIDATES + CJK_FONT_CANDIDATES, 22)
    font_ann = load_font(CJK_FONT_CANDIDATES + LATIN_FONT_CANDIDATES, 22)
    max_w = max(im.width for _, im in rows)
    label_w = 420 if args.annotate else 150
    pad = 14
    row_h = max(im.height for _, im in rows) + pad
    per = args.rows
    made = []
    for si in range(0, len(rows), per):
        chunk = rows[si:si + per]
        W = label_w + 20 + max_w + 20
        H = 16 + len(chunk) * row_h + 16
        canvas = Image.new("RGB", (W, H), (255, 255, 255))
        d = ImageDraw.Draw(canvas)
        y = 16
        for r, im in chunk:
            d.text((16, y + (im.height - 24) // 2), r["entry_id"], fill=(0, 0, 0), font=font)
            if args.annotate:
                ann1 = "%s %s" % (r["status"], r["support"])
                ann2 = "候选: %s" % (r["headword_raw_candidate"] or "(空)")
                d.text((160, y + im.height // 2 - 28), ann1, fill=(170, 0, 0), font=font_ann)
                d.text((160, y + im.height // 2 + 2), ann2, fill=(0, 0, 160), font=font_ann)
            canvas.paste(im, (label_w + 10, y))
            y += row_h
            d.line([(8, y - pad // 2), (W - 8, y - pad // 2)], fill=(225, 225, 225), width=1)
        name = "%s_%02d.png" % (args.name_prefix, si // per + 1)
        p = out_dir / name
        canvas.save(p)
        made.append(str(p))
        print("wrote", p, canvas.size, "entries:", [r["entry_id"] for r, _ in chunk])
    print("sheets:", len(made), "entries:", len(rs), "out_dir:", out_dir)


if __name__ == "__main__":
    main()
