# -*- coding: utf-8 -*-
"""Cross-page IPA base pipeline:
  (A) PP-OCRv6 rec-only coarse Latin OCR of the base crop (5 preprocessing variants);
  (B) confusion-class skeletonization of raw OCR and of IPA symbols;
  (C) matching against the printed syllable inventory (pages 34-44, 35-tone subset; used as a legality
      constraint only, never as body ground truth) plus page-5 observed base types;
  (D) nearest page-5 whole-syllable template as an auxiliary high-precision signal and for resolving
      some confusables; otherwise reject when the skeleton maps to >1 syllable or none.
Outputs candidate + confidence tier. No page-6/7 labels are used by the recognizer.
"""
from __future__ import annotations
import csv, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path
import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from layout_general import analyze_page, HERE as LAY_HERE, INK_T
from template_lib import ink_patch, load_template_bank, match
from tokens_generic import extract_tokens
from toneglyph import ToneGlyph
from reading_labels import VISUAL_BASE


# ---------------------------------------------------------------- skeleton classes
def sk_ipa(s: str) -> str:
    """Coarse confusion-class skeleton of a canonical IPA syllable."""
    out = []
    i = 0
    while i < len(s):
        ch = s[i]
        if ch in "ɐeɛ": out.append("E")
        elif ch in "oɔ": out.append("O")
        elif ch in "œø": out.append("W")
        elif ch == "ŋ": out.append("N")
        elif ch == "æ": out.append("a")
        else: out.append(ch)
        i += 1
    return "".join(out)


def sk_raw(raw: str) -> str:
    """Map coarse Latin OCR output to the same confusion-class skeleton."""
    s = raw.strip().lower()
    s = s.replace("‘", "'").replace("’", "'").replace("`", "'").replace("´", "'")
    # cut trailing tone bleed / punctuation artifacts
    s = s.strip(" -_+.|'`´")
    # drop characters not plausible in a Latin/IPA coarse reading
    s = "".join(ch for ch in s if ch in "abcdefghijklmnopqrstuvwxyzəæœøɛεŋ'ː")
    # common multi-char raw vowel groups
    s = s.replace("æe", "œ").replace("æ", "a")
    s = s.replace("ε", "e").replace("ə", "o").replace("œ", "W").replace("ø", "W")
    # raw 'oe' is usually the œ ligature misread as two letters
    s = s.replace("oe", "W")
    out = []
    for ch in s:
        if ch in "ɐeɛ": out.append("E")
        elif ch in "oɔ": out.append("O")
        elif ch == "W": out.append("W")
        elif ch in "ŋg j".replace(" ", ""): out.append("N")   # coda/initial eng misread as g or j
        elif ch in "nr": out.append("N")                     # raw n conflicts with ŋ; r is usually coda noise
        elif ch in "bB": out.append("E")                     # turned-a ɐ misread as B/b
        elif ch == "m":
            out.append("m")
        elif ch == "æ": out.append("a")
        elif ch in "a i u y t k p h f s l m w".replace(" ", ""): out.append(ch)
        elif ch == "'": out.append("'")
        else: out.append(ch)
    return "".join(out)


def load_lexicon():
    inv_path = HERE.parent.parent / "音节表识别" / "output" / "syllable_inventory_35tone.csv"
    inv = []
    with open(inv_path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            inv.append(r["音节（表内罗马字）"])
    L = sorted(set(inv) | set(VISUAL_BASE))
    idx = defaultdict(list)
    for syl in L:
        idx[sk_ipa(syl)].append(syl)
    return inv, L, idx


VARIANTS = ["p0_s3", "pad6_s3", "pad10_s3", "pad14_s3", "pad8_s4"]


def decode_token(rawrec, patch, bank, lexidx, visual_labels, sim_threshold=0.80):
    """Return dict with skeleton candidates, template score, candidate and status."""
    variants = rawrec["variants"]
    sk_votes = Counter()
    raw_votes = Counter()
    matches_votes = Counter()
    for k in VARIANTS:
        raw = variants[k][0]
        if not raw:
            continue
        raw_votes[raw] += 1
        sk = sk_raw(raw)
        sk_votes[sk] += 1
        cands = lexidx.get(sk, [])
        for c in cands:
            matches_votes[c] += 1
    # template matching against page-5 prototypes only
    scores = match(patch, bank)
    top, s1 = scores[0]; sec, s2 = scores[1]
    # skeleton candidates with vote count
    cands = [c for c, n in matches_votes.most_common()]
    out = {"sk_votes": dict(sk_votes), "raw_votes": dict(raw_votes), "lex_candidates": cands,
           "tmpl_top": top, "tmpl_sim": round(float(s1), 4), "tmpl_second": sec, "tmpl_sim2": round(float(s2), 4)}
    # Decision policy (conservative, validated on pages 6-7):
    # 1) page-5 whole-syllable template is very close -> automatic pass (seen-syllable transfer)
    if s1 >= 0.82 and (s1 - s2) >= 0.06:
        out.update(candidate=top, method="page5-whole-template(transfer)", status="自动通过", reason="template sim>=0.82 & margin>=0.06")
        return out
    # 2) coarse Latin OCR is unanimous across 5 inputs and uses only shape-safe letters
    safe = re.compile(r"^[ifumptkshlyw']+$")
    raw_norm = [rawrec["variants"][k][0].strip().lower().replace("‘", "'").replace("’", "'").rstrip(" -_+.|`´") for k in VARIANTS]
    if len(set(raw_norm)) == 1 and raw_norm[0] and safe.match(raw_norm[0]):
        out.update(candidate=raw_norm[0], method="PP-OCRv6-raw-unanimous-safe", status="自动通过", reason="5 raw variants identical & only shape-safe letters")
        return out
    # 3) otherwise reject automatic IPA assignment; keep coarse raw OCR only as an explicit unconfirmed candidate
    uniq = len(cands) == 1
    out.update(candidate="", method="reject", status="拒识-待核",
               coarse_raw_candidate=raw_norm[0] if raw_norm else "",
               raw_unanimous=len(set(raw_norm)) == 1,
               reason=("lexicon skeleton gave one candidate but contains confusable ɐ/e, ɔ/o, œ/ø or n/ŋ and is not auto-accepted" if uniq else
                       "skeleton ambiguous or absent from incomplete 35-tone inventory; needs grapheme/visual templates"))
    return out
