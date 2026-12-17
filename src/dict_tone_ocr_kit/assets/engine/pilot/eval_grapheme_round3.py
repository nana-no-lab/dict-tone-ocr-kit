# -*- coding: utf-8 -*-
"""Diagnose rime compositional templates on page6/7 rejected tokens vs independent manual readings."""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from layout_general import analyze_page
from tokens_generic import extract_tokens
from toneglyph import ToneGlyph
from template_lib import ink_patch, load_template_bank
from ipa_crosspage_method import decode_token, load_lexicon, VARIANTS
from reading_labels import VISUAL_BASE
from reading_labels_cross import P6_GOLD, P6_UNCERTAIN, P7_GOLD, P7_UNCERTAIN
from grapheme_templates import build_rime_bank, compose_candidate

bank = load_template_bank(HERE / 'output' / 'templates' / 'ipa_base_templates.json')
inv, L, lexidx = load_lexicon(); rb = build_rime_bank(verbose=True)
D = json.load(open(HERE / 'debug' / '_probe_ipa_ocr6.json', encoding='utf-8')); tg = ToneGlyph()
for fn, gold, unc in [('pdf53_printed6.png', P6_GOLD, P6_UNCERTAIN), ('pdf54_printed7.png', P7_GOLD, P7_UNCERTAIN)]:
    pg = analyze_page(fn); toks = extract_tokens(pg, tg); raw = {(r['no'], r['tok']): r for r in D[fn]}
    print('====', fn)
    for t in toks:
        k = (t['no'], t['tok']); g = gold.get(k); certain = g is not None and k not in unc
        if not certain: continue
        patch = ink_patch(pg['im'], t['base_x0'], t['base_x1'], t['a'], t['b'])
        rec = decode_token(raw[k], patch, bank, lexidx, set(VISUAL_BASE))
        if rec['status'] == '自动通过': continue
        c = compose_candidate(pg['im'], t, raw[k], rb)
        flag = 'OK' if c.get('candidate') == g else ('WRONG' if c.get('candidate') else 'rej')
        print('%02d.%d gold=%-6s T/S=rej  comp=%-7s [%-3s] onset=%-3r votes=%s rime=%-3s sim=%.3f 2nd=%.3f margin=%.3f sh=%s' % (t['no'], t['tok'], g, c.get('candidate', ''), flag, c.get('onset', ''), c.get('onset_votes', ''), c.get('rime', ''), c.get('rime_sim', 0), c.get('rime_second_sim', 0), c.get('rime_margin', 0), c.get('rime_shift', '')))
