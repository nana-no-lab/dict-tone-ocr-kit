# -*- coding: utf-8 -*-
"""Round3 generalization boundary probe: render printed pages 8-11 from the original PDF and test the
table-layout analyzer. Pages 8+ are continuous bracket-paragraph dictionary prose (not numbered
single-row table entries); results are diagnostic only and MUST NOT be interpreted as recognized headwords.
"""
import json, fitz
from pathlib import Path
HERE = Path(__file__).resolve().parent
PDF = HERE.parent.parent / '示例词典' / 'YUE_示例词典.pdf'
d = fitz.open(PDF)
out = {'pdf': str(PDF), 'render': {'matrix': 2.2, 'colorspace': 'gray', 'pattern': 'idx = printed_page + 46'}, 'pages': {}}
for n in (8, 9, 10, 11):
    idx = n + 46
    f = HERE.parent / 'pages' / ('pdf%d_printed%d.png' % (idx + 1, n))
    pix = d[idx].get_pixmap(matrix=fitz.Matrix(2.2, 2.2), colorspace=fitz.csGRAY)
    pix.save(str(f))
    rec = {'render': f.name, 'width': pix.width, 'height': pix.height, 'format': 'continuous bracket-paragraph dictionary prose, no numbered table rows'}
    try:
        from layout_general import analyze_page
        pg = analyze_page(f.name)
        rec.update(status='table-analyzer returned candidates but layout domain mismatch', heads=len(pg['heads']), bands={k: len(v) for k, v in pg['bands'].items()}, valid_table_entries=False)
    except Exception as e:
        rec.update(status='table-analyzer failed', error=type(e).__name__ + ': ' + str(e), valid_table_entries=False)
    out['pages'][str(n)] = rec
    print(n, rec)
json.dump(out, open(HERE / 'output' / 'adjacent_pages_8_11_boundary.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
