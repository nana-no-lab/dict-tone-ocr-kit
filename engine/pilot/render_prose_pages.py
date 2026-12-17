# -*- coding: utf-8 -*-
"""Render ordinary-prose dictionary pages from the original PDF (same formula as check_layout_boundary.py).

  idx = printed_page + 46  (0-based PDF page index)
  get_pixmap(matrix=fitz.Matrix(2.2, 2.2), colorspace=fitz.csGRAY)
  saved as  <pages-dir>/pdf{idx+1}_printed{n}.png

Existing renders are never overwritten unless --force is given, so the protected page 8-11 renders
stay byte-identical under the default invocation.

Usage:
  python render_prose_pages.py --pages 12-15
  python render_prose_pages.py --pages 8-11            # all exist -> all skipped
"""
from __future__ import annotations
import argparse, json, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PDF_DEFAULT = Path(os.environ.get("DICTOCR_PDF") or (HERE.parent.parent / '示例词典' / 'YUE_示例词典.pdf'))


def parse_pages(s):
    """'8,9,10,11' or '12-15' (same syntax as downstream --pages)."""
    out = []
    for part in str(s).split(','):
        part = part.strip()
        if not part:
            continue
        if '-' in part:
            a, b = part.split('-', 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def main():
    ap = argparse.ArgumentParser(description='Render prose dictionary pages (gray, matrix 2.2)')
    ap.add_argument('--pages', default='8-11')
    ap.add_argument('--pdf', default=str(PDF_DEFAULT))
    ap.add_argument('--pages-dir', default=os.environ.get("DICTOCR_PAGES_DIR") or str(HERE.parent / 'pages'))
    ap.add_argument('--force', action='store_true', help='overwrite existing renders (default: skip)')
    ap.add_argument('--manifest', default=None, help='optional JSON manifest path to write render records')
    args = ap.parse_args()

    import fitz
    from PIL import Image
    pages = parse_pages(args.pages)
    outdir = Path(args.pages_dir); outdir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(args.pdf)
    records = []
    for n in pages:
        idx = n + 46
        f = outdir / ('pdf%d_printed%d.png' % (idx + 1, n))
        if f.exists() and not args.force:
            rec = {'printed_page': n, 'pdf_index_0based': idx, 'file': str(f), 'status': 'exists_skipped'}
        else:
            pix = doc[idx].get_pixmap(matrix=fitz.Matrix(2.2, 2.2), colorspace=fitz.csGRAY)
            pix.save(str(f))
            rec = {'printed_page': n, 'pdf_index_0based': idx, 'file': str(f), 'status': 'rendered',
                   'width': pix.width, 'height': pix.height, 'n_channels': pix.n}
        try:
            im = Image.open(f).convert('L')
            rec['on_disk_size'] = list(im.size)
        except Exception as e:  # pragma: no cover
            rec['on_disk_size_error'] = repr(e)
        records.append(rec)
        print(rec)
    if args.manifest:
        Path(args.manifest).parent.mkdir(parents=True, exist_ok=True)
        json.dump(records, open(args.manifest, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
