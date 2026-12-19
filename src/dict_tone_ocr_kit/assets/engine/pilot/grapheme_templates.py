# -*- coding: utf-8 -*-
"""Round3 grapheme-level (onset/rime) compositional templates.

Only page-5 manually labelled prototypes are split into onset and rime fields. Rime patches are
shape templates; onset comes from unanimous PP-OCRv6 coarse prefix (onsets are mostly reliable,
errors concentrate in vowel and coda shapes). Candidate syllable = raw onset + visually matched rime.
This recovers *unseen combinations of seen onsets and seen rimes* and abstains on unseen rimes.
No page6/7 labels tune the templates or thresholds; they are only used for independent evaluation.
"""
from __future__ import annotations
from collections import Counter
import os
from pathlib import Path
import numpy as np
from layout_general import analyze_page
from tokens_generic import extract_tokens
from toneglyph import ToneGlyph
from template_lib import ink_patch, match
from reading_labels import VISUAL_BASE
from ipa_crosspage_method import VARIANTS

NEWSCAN_A2 = os.environ.get("DICTOCR_NEWSCAN_PROFILE", "") in ("A2", "A3", "A4", "A5")
NEWSCAN_A5 = os.environ.get("DICTOCR_NEWSCAN_PROFILE", "") == "A5"

HERE = Path(__file__).resolve().parent
# rime -> (prototype label whose first occurrence is the cleanest source, onset/rime cut x in base crop)
RIME_SRC = {
    "a": ("ta", 9), "i": ("si", 11), "u": ("ku", 14),
    "eŋ": ("heŋ", 15), "ei": ("tei", 8), "ou": ("tou", 9), "au": ("kau", 14),
    "ai": ("tai", 9), "ɐi": ("tɐi", 8), "an": ("fan", 9), "in": ("pin", 14),
    "am": ("t'am", 17), "ɐn": ("ts'ɐn", 27), "aŋ": ("tsaŋ", 20), "ɐu": ("t'ɐu", 18),
    "ɔi": ("t'ɔi", 18), "øy": ("tøy", 9), "y": ("y", 0), "iek": ("iek", 0), "œk": ("œk", 0),
    "ɔ": ("hɔ", 15), "œŋ": ("tsœŋ", 20), "ek": ("sek", 13), "ui": ("pui", 13),
}
# raw onset -> nominal cut width (pixels in page5 crop); matching also tries +/-2 px shifts
# Round6: m=21 and n=15 measured from the clean page-5 tokens "mou" (ink cols 0..48: m 0..20,
# o starts at 21) and "niu" (ink cols 0..34: n 0..12, i starts at 15); no threshold changed.
ONSET_WIDTH = {"": 0, "t": 9, "t'": 18, "ts": 20, "ts'": 28, "k": 14, "k'": 18, "h": 14, "p": 13, "f": 9, "s": 12, "l": 7, "m": 21, "n": 15}
RAW_ONSET_ORDER = ["ts'", "k'w", "k'", "t'", "ts", "kw", "t", "k", "h", "p", "f", "s", "l", "m", "n", "w", "j"]
VOWELS = set("aeiouyɐɔɛœøəæê")
IPA_VOWELS = set("aeiouyɐɔɛœø")

# Round4 clean rime prototypes from the PRINTED SYLLABLE TABLE (pages 34-44), NOT from body test pages6/7.
# table PDF page -> ink box (x0,x1,y0,y1); tone mark is excluded. Symbol labels follow the sanctioned table.
# These are new classes absent from page5. Plain "oŋ" and plain "uan" were NOT found in the clean 35-tone
# table (it prints ɔŋ and uɐn respectively); they are intentionally not fabricated from test labels.
TABLE_RIME_SRC = {
    "ɔŋ": (42, (485, 298, 511, 316)),
    "ɐm": (38, (904, 868, 938, 880)),
    "im": (39, (105, 1123, 133, 1140)),
    "yn": (40, (693, 778, 722, 797)),
    "uɐn": (39, (942, 651, 983, 664)),
    "ɛ": (34, (690, 382, 710, 394)),
    # ---- Round6 clean rime prototypes, all from the PRINTED SYLLABLE TABLE pdf_34_44 only.
    # Tuple = (pdf page, (ink x0, ink y0, ink x1, ink y1)) in the 1155x1896 page render.
    # "oŋ"  : p42, the closed-o "moŋ" line (printed below the open-ɔ "ɔŋ" section; glyphs o 87..100,
    #         ŋ 101..113, entry tone mark starts at x>=116 and is excluded).
    "oŋ": (42, (87, 1557, 114, 1576)),
    # "ok"  : p44, the closed-o "fok" line (f 691..699, o 700..712, k 714..726, tone x>=730 cutoff).
    "ok": (44, (700, 601, 726, 619)),
    # "ɔk"  : p44, the open-ɔ "pɔk" line (p 274..286, ɔ 287..297, k 299..311, tone x>=316 cutoff).
    "ɔk": (44, (287, 514, 311, 532)),
    # "ap"  : p42, standalone "ap" line under the ap section (a 483..495, p 498..511; tone foot x>=513).
    "ap": (42, (483, 1426, 511, 1444)),
    # "ɐp"  : p42, "kɐp" line (k 694..707, ɐ 709..720, p 722..735, tone x>=737 cutoff).
    "ɐp": (42, (709, 689, 735, 706)),
    # "iep" : p42, "iep" line at y~1122 (i dot/stem 694..698, e+p merged 701..727, tone x>=729 cutoff).
    "iep": (42, (694, 1117, 727, 1140)),
    # "uɐt" : p43 col1, standalone "uɐt" line at y~1556 (u 70..82, ɐ+t 84..103, tone x>=106 cutoff).
    "uɐt": (43, (70, 1556, 103, 1573)),
    # NOTE: uɐi (p36) and uai (p35) prototypes were also located and tried in round6, but their
    # cosine scores compete with the existing ai / ɐi / ek prototypes (they caused 4 previously
    # accepted prose tokens, incl. certain t'ai, to fail the unchanged margin gate without adding
    # any correct acceptance). They are therefore NOT enabled in the bank; see ROUND6_IPA.md.
    # "ua"  : p34 col3, standalone "ua" line at y~556 (u 483..495, a 497..509, tone x>=512 cutoff).
    "ua": (34, (483, 556, 510, 568)),
}
# Round7.1: extra clean prototypes for a rime that already has a template (multi-prototype class).
# Each class is still one candidate name; compose_candidate scores it as the max cosine over its
# prototypes, so thresholds (sim>=0.77, margin>=0.04) and candidate strings are unchanged.
# Only printed syllable-table pages (pdf_34_44) are allowed here; never body/test pages or gold.
# "a" (pdf p34, col2, col_row 22): the first standalone "a" row below the ha- rows (the same
#   column also contains pa/ta/na/la/tsa/sa/ka/k'a/ŋa/ha rows above and ia/ua sections below).
#   Ink box (x0,y0,x1,y1) = (272,1249,283,1261), pure "a" glyph; the tone mark starts at x>=286
#   and is excluded. The old page-5 "a" prototype (from "ta") stays first and is never replaced.
#   Round7.1 tried the other standalone a rows (272,1293,283,1305) and (271,1336,283,1348) too:
#   they gave smaller/noisy gains (+3/+6 and +1/+4 on pages 8-11 / 12-15) and no gain beyond row22.
TABLE_RIME_EXTRA_SRC = {
    "a": [
        (34, (272, 1249, 283, 1261)),
    ],
}
# Round7.2: clean printed onset prototypes for the voiced velar nasal "ŋ", from the PRINTED syllable
# table pdf p34 col2 (the three "ŋa" rows between k'a and ha). Each tuple = (x0, y0, x1, y1)
# ink box of the ŋ glyph only (the following "a" starts at x>=288 and is excluded).
# Calibration on the clean printed table only: the 3 prototypes have pairwise cosine 0.907-0.932,
# while printed negatives ka/k'a/ha/a score <=0.318. NG_SHAPE_MIN=0.60 lies between those two
# regimes (and above the 0.519 max of other-onset body glyphs); body pages/gold were NOT used to fit it.
TABLE_ONSET_NG_SRC = [
    (274, 902, 286, 920),
    (274, 946, 286, 963),
    (274, 989, 286, 1007),
]
NG_SHAPE_MIN = 0.60
NG_WIDTH_NOMINAL = 14   # body-page ŋ ink width 13-16 px; rime-cut search already allows +/-2
NG_WIDTH_SEARCH = 2
# OCR coarse spellings of printed ŋa observed in PP-OCRv6: g/0 are not IPA onsets at all; n is a real
# onset, so raw text alone must never be mapped to ŋ -- the left-shape gate decides.
NG_CONFUSABLE_FIRST = ("g", "0", "n", "ŋ")
_ng_onset_patch_cache = None
RAW_VOWEL_CLASSES = {
    "a": {"a", "ɐ"}, "ɐ": {"ɐ"}, "e": {"e", "ɐ", "ɛ"}, "ɛ": {"ɛ", "e"}, "æ": {"a", "ɛ"},
    "i": {"i"}, "o": {"o", "ɔ"}, "ɔ": {"ɔ", "o"}, "u": {"u"}, "y": {"y"},
    "œ": {"œ", "ø"}, "ø": {"œ", "ø"}, "ə": {"ɔ", "o", "ə"},
}


def raw_vowel_classes(rime_raw):
    """Raw coarse rime -> vowel possibilities. Coda letters are ignored (their confusion is handled by rime shape)."""
    out = []; i = 0
    while i < len(rime_raw):
        if rime_raw.startswith("oe", i):
            out.append({"œ", "ø"}); i += 2; continue
        ch = rime_raw[i]
        if ch == "ε": ch = "ɛ"
        if ch in RAW_VOWEL_CLASSES: out.append(RAW_VOWEL_CLASSES[ch])
        i += 1
    return out


def vowel_coherent(raw, onset, rime):
    """Reject a visual rime hypothesis that contradicts the vowel class of any raw OCR variant."""
    rem = raw[len(onset):] if onset else raw
    raw_cls = raw_vowel_classes(rem)
    ipa_v = [ch for ch in rime if ch in IPA_VOWELS]
    # Allow noisy extra raw vowel symbols (e.g. sœerj for sœŋ): canonical vowels must match in order,
    # but every canonical vowel needs a compatible raw vowel class.
    j = 0
    for v in ipa_v:
        while j < len(raw_cls) and v not in raw_cls[j]:
            j += 1
        if j >= len(raw_cls):
            return False, raw_cls, ipa_v
        j += 1
    return True, raw_cls, ipa_v


def build_rime_bank(verbose=False):
    cache_npz = HERE / "output" / "templates" / "rime_bank_cache.npz"
    cache_meta = HERE / "output" / "templates" / "rime_bank_cache.json"
    if cache_npz.exists() and cache_meta.exists():
        # Precomputed prototype patches derived from clean reference pages; avoids requiring
        # the scanned reference pages at runtime. Build from pages only when cache is absent.
        import json as _json
        meta = _json.loads(cache_meta.read_text(encoding="utf-8"))
        with np.load(cache_npz, allow_pickle=False) as z:
            bank = {}
            for rime, info in meta.items():
                patches = [z["rime__%s__%d" % (rime, i)] for i in range(len(info["prototypes"]))]
                bank[rime] = dict(info, patch=patches[0], patches=patches)
        if verbose:
            print("rime bank (cache)", len(bank))
        return bank
    pg = analyze_page(HERE.parent / "pages" / "body5.png")
    toks = extract_tokens(pg, ToneGlyph())
    by_label = {}
    for lab, t in zip(VISUAL_BASE, toks):
        by_label.setdefault(lab, t)
    bank = {}; meta = {}
    for rime, (lab, split) in RIME_SRC.items():
        t = by_label[lab]
        patch = ink_patch(pg["im"], t["base_x0"] + split, t["base_x1"], t["a"], t["b"])
        assert float(np.linalg.norm(patch)) > 0.1, rime
        proto = "%02d.%d" % (t["no"], t["tok"])
        bank[rime] = {"patch": patch, "patches": [patch], "prototype": proto, "prototypes": [proto], "split": split}
        meta[rime] = (lab, split, "%02d.%d" % (t["no"], t["tok"]))
    from PIL import Image
    table_dir = Path(__file__).resolve().parent.parent.parent / "音节表识别" / "pdf_34_44"
    for rime, (pdfpage, (x0, y0, x1, y1)) in TABLE_RIME_SRC.items():
        assert rime not in bank, rime
        g = np.array(Image.open(table_dir / ("page_%03d.png" % pdfpage)).convert("L"))
        patch = ink_patch(g, x0, x1, y0, y1)
        assert float(np.linalg.norm(patch)) > 0.1, rime
        proto = "table_p%02d_%s" % (pdfpage, rime)
        bank[rime] = {"patch": patch, "patches": [patch], "prototype": proto, "prototypes": [proto], "split": None, "source": "printed_syllable_table"}
        meta[rime] = ("table_p%02d" % pdfpage, None, proto)
    table_cache = {}
    for rime, entries in TABLE_RIME_EXTRA_SRC.items():
        assert rime in bank, rime
        for pdfpage, (x0, y0, x1, y1) in entries:
            if pdfpage not in table_cache:
                table_cache[pdfpage] = np.array(Image.open(table_dir / ("page_%03d.png" % pdfpage)).convert("L"))
            patch = ink_patch(table_cache[pdfpage], x0, x1, y0, y1)
            assert float(np.linalg.norm(patch)) > 0.1, rime
            proto = "table_p%02d_%s_alt%d" % (pdfpage, rime, len(bank[rime]["patches"]))
            bank[rime]["patches"].append(patch)
            bank[rime]["prototypes"].append(proto)
            meta.setdefault(rime + "#extra", []).append((pdfpage, (x0, y0, x1, y1), proto))
    if verbose:
        print("rime bank", len(bank), meta)
    return bank


def _rime_class_score(p, v):
    """Max cosine over all prototypes registered for one rime class (single prototype: same as before)."""
    patches = v.get("patches")
    if not patches:
        return float(np.sum(p * v["patch"])), 0
    best_s, best_i = None, 0
    for i, q in enumerate(patches):
        s = float(np.sum(p * q))
        if best_s is None or s > best_s:
            best_s, best_i = s, i
    return best_s, best_i


def norm_raw(raw):
    return raw.strip().lower().replace("‘", "'").replace("’", "'").rstrip(" -_+.|`´")


def raw_onset(raw):
    s = norm_raw(raw)
    if not s: return None
    if s[0] in VOWELS: return ""
    for o in RAW_ONSET_ORDER:
        if s.startswith(o):
            return o if o in ONSET_WIDTH else None
    return None


def _ng_onset_patches():
    """Round7.2: normalized ink patches of the clean printed ŋ prototypes (syllable table p34 only)."""
    global _ng_onset_patch_cache
    if _ng_onset_patch_cache is None:
        cache_npz = HERE / "output" / "templates" / "rime_bank_cache.npz"
        if cache_npz.exists():
            with np.load(cache_npz, allow_pickle=False) as z:
                _ng_onset_patch_cache = [z["ng__%d" % i] for i in range(3)]
            return _ng_onset_patch_cache
        from PIL import Image
        table_dir = Path(__file__).resolve().parent.parent.parent / "音节表识别" / "pdf_34_44"
        g = np.array(Image.open(table_dir / "page_034.png").convert("L"))
        _ng_onset_patch_cache = [ink_patch(g, x0, x1, y0, y1) for (x0, y0, x1, y1) in TABLE_ONSET_NG_SRC]
    return _ng_onset_patch_cache


def _ng_onset_shape(gray, t):
    """Best cosine of the left onset-shaped crop against the printed ŋ prototypes, width 12..16 px."""
    best_s, best_w = -1.0, None
    for w in range(NG_WIDTH_NOMINAL - NG_WIDTH_SEARCH, NG_WIDTH_NOMINAL + NG_WIDTH_SEARCH + 1):
        if t["base_x0"] + w >= t["base_x1"] - 2:
            continue
        p = ink_patch(gray, t["base_x0"], t["base_x0"] + w - 1, t["a"], t["b"])
        if float(np.linalg.norm(p)) < 0.1:
            continue
        s = max(float(np.sum(p * q)) for q in _ng_onset_patches())
        if s > best_s:
            best_s, best_w = s, w
    return best_s, best_w


def compose_candidate(gray, t, rawrec, rime_bank, threshold=0.77, margin_min=0.04, onset_min_agree=4):
    """Return name-matched rime candidate or abstention with evidence."""
    raws = [norm_raw(rawrec["variants"][k][0]) for k in VARIANTS]
    ons = [raw_onset(s) for s in raws if s]
    cnt = Counter(o for o in ons if o is not None)
    out = {"raw_onsets": ons, "raw_variants_norm": raws}
    onset = votes = width = None
    if cnt:
        onset, votes = cnt.most_common(1)[0]
    rescued_ng = False
    out["onset_source"] = "raw-coarse"
    # Round A2: the printed ŋ vs n left-shape gate is meaningful even when raw coarse onsets
    # agree on "n" (new sharp scan frequently misreads ŋ as n). Apply the unchanged shape
    # threshold to every ambiguous n/g/0/ŋ-leading token, not only low-vote ones.
    amb_raws = [s for s in raws if s and s[0] in NG_CONFUSABLE_FIRST and len(s) > 1 and s[1] in VOWELS]
    if NEWSCAN_A2 and amb_raws and len(amb_raws) >= onset_min_agree and onset != "ŋ":
        ng_shape, ng_width = _ng_onset_shape(gray, t)
        out["ng_shape_sim"] = round(ng_shape, 4)
        out["ng_shape_width"] = ng_width
        # A5: the 0.60 gate also fires on plain n (C p215 na sim 0.626/0.659; B p1_R_e05 na 0.611;
        # B p241_L_e02 nɐi 0.623). Keep low-shape rescue only when raw coarse OCR shows g, which
        # supports ŋ; all-n raw candidates need the stricter 0.70 shape gate.
        a5_ok = (not NEWSCAN_A5) or ng_shape >= 0.70 or any(s.startswith("g") for s in raws)
        if ng_shape >= NG_SHAPE_MIN and a5_ok:
            onset, votes, width, rescued_ng = "ŋ", len(amb_raws), ng_width, True
            out["onset_source"] = "shape-gated-printed-ng(A2 all ambiguous)"
    if (not cnt) or votes < onset_min_agree:
        # Round7.2 shape-gated rescue for the printed ŋ onset. Only when the normal raw-onset channel
        # did not reach the unchanged 4/5 agreement gate. The left-shape gate against clean printed ŋ
        # prototypes must pass; if it does, the candidate still needs the unchanged rime sim/margin
        # gate and vowel_coherent >=3/5 gate below. Real n/na is never mapped by raw spelling alone.
        ng_raws = [s for s in raws if s and s[0] in NG_CONFUSABLE_FIRST and len(s) > 1 and s[1] in VOWELS]
        if len(ng_raws) >= onset_min_agree:
            ng_shape, ng_width = _ng_onset_shape(gray, t)
            out["ng_shape_sim"] = round(ng_shape, 4)
            out["ng_shape_width"] = ng_width
            a5_ok = (not NEWSCAN_A5) or ng_shape >= 0.70 or any(s.startswith("g") for s in raws)
            if ng_shape >= NG_SHAPE_MIN and a5_ok:
                onset, votes, width, rescued_ng = "ŋ", len(ng_raws), ng_width, True
                out["onset_rescue"] = "shape-gated-printed-ng"
    if onset is None:
        out.update(status="拒识-待核", candidate="", reason="no parseable onset in raw coarse OCR")
        return out
    out["onset"] = onset; out["onset_votes"] = votes
    if votes < onset_min_agree:
        out.update(status="拒识-待核", candidate="", reason="raw onsets not unanimous (%d/%d): %s" % (votes, len(VARIANTS), dict(cnt)))
        return out
    if width is None:
        width = ONSET_WIDTH.get(onset)
    if width is None:
        out.update(status="拒识-待核", candidate="", reason="no shape template for onset %r" % onset)
        return out
    # Crop rime with small shift search; cosine similarity is invariant to moderate tight-crop normalization.
    best = None
    for sh in range(-2, 3):
        xc = t["base_x0"] + width + sh
        if xc >= t["base_x1"] - 2: continue
        p = ink_patch(gray, xc, t["base_x1"], t["a"], t["b"])
        if float(np.linalg.norm(p)) < 0.1: continue
        for rime, v in rime_bank.items():
            s, pi = _rime_class_score(p, v)
            if best is None or s > best[0]: best = (s, rime, sh, pi)
    if best is None:
        out.update(status="拒识-待核", candidate="", reason="empty rime crop")
        return out
    sim, rime, shift, proto_i = best
    # second best rime for margin
    second = -1.0
    for sh in range(-2, 3):
        xc = t["base_x0"] + width + sh
        if xc >= t["base_x1"] - 2: continue
        p = ink_patch(gray, xc, t["base_x1"], t["a"], t["b"])
        for r, v in rime_bank.items():
            if r == rime: continue
            s, _ = _rime_class_score(p, v)
            if s > second: second = s
    out.update(rime=rime, rime_sim=round(sim, 4), rime_second_sim=round(second, 4), rime_shift=shift,
               rime_margin=round(sim - second, 4), composed=onset + rime)
    protos = rime_bank[rime].get("prototypes")
    if protos:
        out["rime_proto"] = protos[proto_i]
    # Joint coarse-OCR vowel class constraint. feŋ from raw "fon" (o-class) vs rime e (front class) is contradictory.
    checks = []
    for s in raws:
        if rescued_ng:
            if not (s and s[0] in NG_CONFUSABLE_FIRST and len(s) > 1 and s[1] in VOWELS):
                continue
        else:
            o = raw_onset(s)
            if o != onset: continue
        ok, rc, iv = vowel_coherent(s, onset, rime)
        checks.append((s, ok, rc, iv))
    out["vowel_checks"] = checks
    coherent_votes = sum(1 for _, ok, _, _ in checks if ok)
    out["vowel_coherent_votes"] = "%d/%d" % (coherent_votes, len(VARIANTS))
    if coherent_votes < 3:
        out.update(status="拒识-待核", candidate="", reason="rime shape hypothesis contradicts raw vowel class: %s" % checks)
        return out
    # Round A2: all five raw coarse variants may agree on an -iu final while the rime shape
    # template hallucinates -in. Do not discard a unanimous u-final raw reading here.
    if (NEWSCAN_A2 and len(set(raws)) == 1 and len(raws[0]) == len(onset) + 2
            and raws[0].startswith(onset) and raws[0].endswith("iu") and rime.endswith("n")
            and sim >= threshold and (sim - second) >= margin_min):
        out.update(rime=raws[0][len(onset):], composed=raws[0], candidate=raws[0], status="自动通过",
                   reason="A2 coarse-u-final guard: 5 raw variants agree %r; rime shape %r rejected as n/u confusion" % (raws[0], rime))
        out["coarse_u_coda_guard"] = "%s: %s -> %s" % (onset, rime, out["rime"])
        return out
    if sim >= threshold and (sim - second) >= margin_min:
        out.update(status="自动通过", candidate=onset + rime, reason="compositional onset+rime template sim>=%.2f margin>=%.2f" % (threshold, margin_min))
    else:
        out.update(status="拒识-待核", candidate="", reason="rime template sim/margin below gate or unseen rime")
    return out
