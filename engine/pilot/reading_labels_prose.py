# -*- coding: utf-8 -*-
"""Round5 visual reading of prose-page (printed pages 8-11) headline IPA tokens.

Read by the pilot agent ONLY from the original page renders (1155x1896) via the 2x IPA strip sheets
in debug/_prose_ipa_strip_p8_*.png .. p11_*.png; no old OCR / old v1,v2 tables / previous outputs
were consulted. Tone labels: each tone-glyph shape class was visually checked against the page-5
confirmed reference sheet (debug/_tone_reference_p5.png) and found homogeneous per ToneGlyph class;
tokens whose tone glyph fell outside the original geometry gate are listed in PROSE_TONE_GOLD with
explicit visual readings. Uncertain vowel/coda identities are excluded from strict accuracy
denominators via PROSE_UNCERTAIN (kept for coverage transparency).

2026-12-17 user-confirmed readings (after viewing output/待确认音标_第8-11页.png in sidebar):
  33-35 (p11_R_e07.2 compound tone) / tsoŋ (p11_R_e11.2) / pan (p11_L_e09.3)
  tɛ (p11_L_e04.4) / k'ɐp (p8_L_e04.3)
Audit corrections after 6x zoom are kept next to each entry; old strip-only readings are not retained.
"""
PROSE_BASE = {
 # ---------------- page 8 ----------------
 ("p8_L_e01", 1): "ta", ("p8_L_e01", 2): "tek",
 ("p8_L_e02", 1): "ta", ("p8_L_e02", 2): "t'ek",
 ("p8_L_e03", 1): "ta", ("p8_L_e03", 2): "sek",
 ("p8_L_e04", 1): "ta", ("p8_L_e04", 2): "k'ek", ("p8_L_e04", 3): "k'ɐp",  # 2026-12-17 user-confirmed k'ɐp
 ("p8_L_e05", 1): "ta", ("p8_L_e05", 2): "kœk", ("p8_L_e05", 3): "pɔŋ",
 ("p8_L_e06", 1): "ta", ("p8_L_e06", 2): "kœk", ("p8_L_e06", 3): "kuɐt",
 ("p8_L_e07", 1): "ta", ("p8_L_e07", 2): "pɔk", ("p8_L_e07", 3): "tou",
 ("p8_L_e08", 1): "t'a", ("p8_L_e08", 2): "t'iu",
 ("p8_L_e09", 1): "na",
 ("p8_R_e01", 1): "na",
 ("p8_R_e02", 1): "na", ("p8_R_e02", 2): "na", ("p8_R_e02", 3): "leŋ", ("p8_R_e02", 4): "leŋ",
 ("p8_R_e03", 1): "na", ("p8_R_e03", 2): "kaŋ",
 ("p8_R_e04", 1): "na", ("p8_R_e04", 2): "leŋ",
 ("p8_R_e05", 1): "na",
 ("p8_R_e06", 1): "na", ("p8_R_e06", 2): "ka",
 ("p8_R_e07", 1): "na", ("p8_R_e07", 2): "lei",
 ("p8_R_e08", 1): "na", ("p8_R_e08", 2): "nim",
 ("p8_R_e09", 1): "na",
 # ---------------- page 9 ----------------
 ("p9_L_e01", 1): "la", ("p9_L_e01", 2): "la", ("p9_L_e01", 3): "seŋ",
 ("p9_L_e02", 1): "la",
 ("p9_L_e03", 1): "la", ("p9_L_e03", 2): "lei",
 ("p9_L_e04", 1): "la", ("p9_L_e04", 2): "hɐu", ("p9_L_e04", 3): "la", ("p9_L_e04", 4): "lei",
 ("p9_L_e05", 1): "la", ("p9_L_e05", 2): "hɐu", ("p9_L_e05", 3): "la", ("p9_L_e05", 4): "lei",
 ("p9_L_e06", 1): "la",
 ("p9_L_e07", 1): "la", ("p9_L_e07", 2): "mai",
 ("p9_L_e08", 1): "la", ("p9_L_e08", 2): "sɐi",
 ("p9_R_e01", 1): "la", ("p9_R_e01", 2): "ts'ou", ("p9_R_e01", 3): "iep", ("p9_R_e01", 4): "seŋ",
 ("p9_R_e02", 1): "la", ("p9_R_e02", 2): "iem", ("p9_R_e02", 3): "la", ("p9_R_e02", 4): "sek",
 ("p9_R_e03", 1): "la", ("p9_R_e03", 2): "im", ("p9_R_e03", 3): "iep", ("p9_R_e03", 4): "hɐu",
 ("p9_R_e04", 1): "la", ("p9_R_e04", 2): "sek",
 ("p9_R_e05", 1): "la", ("p9_R_e05", 2): "tsa",
 ("p9_R_e06", 1): "la",
 ("p9_R_e07", 1): "tsa",
 ("p9_R_e08", 1): "tsa", ("p9_R_e08", 2): "na",
 ("p9_R_e09", 1): "tsa", ("p9_R_e09", 2): "ka",
 ("p9_R_e10", 1): "tsa", ("p9_R_e10", 2): "ts'ɛ",
 ("p9_R_e11", 1): "tsa", ("p9_R_e11", 2): "i", ("p9_R_e11", 3): "t'an",  # 6x zoom: coda n, corrected from t'aŋ
 # ---------------- page 10 ----------------
 ("p10_L_e01", 1): "tsa", ("p10_L_e01", 2): "tsy", ("p10_L_e01", 3): "kɐi", ("p10_L_e01", 4): "si", ("p10_L_e01", 5): "teŋ",
 ("p10_L_e02", 1): "tsa", ("p10_L_e02", 2): "tai", ("p10_L_e02", 3): "k'uɐi", ("p10_L_e02", 4): "sin",
 ("p10_L_e03", 1): "tsa", ("p10_L_e03", 2): "t'ai",
 ("p10_L_e04", 1): "tsa", ("p10_L_e04", 2): "kɐi", ("p10_L_e04", 3): "kœk",
 ("p10_L_e05", 1): "tsa", ("p10_L_e05", 2): "tɔi",
 ("p10_L_e06", 1): "tsa", ("p10_L_e06", 2): "sɐu",
 ("p10_L_e07", 1): "tsa", ("p10_L_e07", 2): "iu",
 ("p10_L_e08", 1): "tsa", ("p10_L_e08", 2): "søy",  # 6x zoom: final letter is y (descender), not ŋ
 ("p10_L_e09", 1): "tsa", ("p10_L_e09", 2): "kɛŋ",
 ("p10_R_e01", 1): "tsa", ("p10_R_e01", 2): "uɐŋ", ("p10_R_e01", 3): "kœk", ("p10_R_e01", 4): "kɐi",
 ("p10_R_e02", 1): "tsa", ("p10_R_e02", 2): "t'oŋ", ("p10_R_e02", 3): "kœk",
 ("p10_R_e03", 1): "tsa", ("p10_R_e03", 2): "tsap",
 ("p10_R_e04", 1): "tsa", ("p10_R_e04", 2): "kuɐt",
 ("p10_R_e05", 1): "tsa", ("p10_R_e05", 2): "iɛ",
 ("p10_R_e06", 1): "tsa", ("p10_R_e06", 2): "tɐu",
 ("p10_R_e07", 1): "tsa", ("p10_R_e07", 2): "pei",
 ("p10_R_e08", 1): "tsa",
 ("p10_R_e09", 1): "tsa", ("p10_R_e09", 2): "iɛ",
 ("p10_R_e10", 1): "tsa", ("p10_R_e10", 2): "tɐu",
 ("p10_R_e11", 1): "tsa", ("p10_R_e11", 2): "ka", ("p10_R_e11", 3): "i",
 ("p10_R_e12", 1): "tsa", ("p10_R_e12", 2): "sɔ", ("p10_R_e12", 3): "pan", ("p10_R_e12", 4): "moŋ",
 ("p10_R_e13", 1): "tsa", ("p10_R_e13", 2): "tɐi",
 # ---------------- page 11 ----------------
 ("p11_L_e01", 1): "tsa", ("p11_L_e01", 2): "ŋɔi", ("p11_L_e01", 3): "tsa", ("p11_L_e01", 4): "ŋɐu",
 ("p11_L_e02", 1): "tsa", ("p11_L_e02", 2): "kuɐi", ("p11_L_e02", 3): "tsa", ("p11_L_e02", 4): "ma",
 ("p11_L_e03", 1): "tsa", ("p11_L_e03", 2): "kiu",
 ("p11_L_e04", 1): "tsa", ("p11_L_e04", 2): "kiu", ("p11_L_e04", 3): "loŋ", ("p11_L_e04", 4): "tɛ",  # user-confirmed tɛ
 ("p11_L_e05", 1): "tsa", ("p11_L_e05", 2): "tin", ("p11_L_e05", 3): "mai", ("p11_L_e05", 4): "ŋɔŋ",
 ("p11_L_e06", 1): "tsa", ("p11_L_e06", 2): "tin", ("p11_L_e06", 3): "pan", ("p11_L_e06", 4): "sɔ",
 ("p11_L_e07", 1): "tsa", ("p11_L_e07", 2): "tin", ("p11_L_e07", 3): "nap", ("p11_L_e07", 4): "fok",
 ("p11_L_e08", 1): "tsa", ("p11_L_e08", 2): "saŋ", ("p11_L_e08", 3): "lai", ("p11_L_e08", 4): "sei",
 ("p11_L_e09", 1): "tsa", ("p11_L_e09", 2): "loŋ", ("p11_L_e09", 3): "pan", ("p11_L_e09", 4): "a",
 ("p11_L_e10", 1): "tsa",
 ("p11_L_e11", 1): "tsa", ("p11_L_e11", 2): "lyn",
 ("p11_L_e12", 1): "tsa",
 ("p11_L_e13", 1): "ts'a", ("p11_L_e13", 2): "siu",
 ("p11_L_e14", 1): "ts'a", ("p11_L_e14", 2): "p'ei",
 ("p11_R_e01", 1): "ts'a", ("p11_R_e01", 2): "iɛt", ("p11_R_e01", 3): "p'ei",
 ("p11_R_e02", 1): "ts'a",
 ("p11_R_e03", 1): "ts'a",
 ("p11_R_e04", 1): "ts'a", ("p11_R_e04", 2): "kua",
 ("p11_R_e05", 1): "ts'a", ("p11_R_e05", 2): "lɔ",  # 6x zoom: onset l
 ("p11_R_e06", 1): "ts'a", ("p11_R_e06", 2): "kua",
 ("p11_R_e07", 1): "ts'a", ("p11_R_e07", 2): "p'au",
 ("p11_R_e08", 1): "ts'a", ("p11_R_e08", 2): "lɐu",  # 6x zoom: onset l
 ("p11_R_e09", 1): "ts'a", ("p11_R_e09", 2): "pɐn",  # 6x zoom: coda n
 ("p11_R_e10", 1): "ts'a", ("p11_R_e10", 2): "kɔŋ", ("p11_R_e10", 3): "tsok",
 ("p11_R_e11", 1): "ts'a", ("p11_R_e11", 2): "tsoŋ",
}
# tokens whose fine vowel/coda identity is not settled from the strip zoom (excluded from strict denominators)
PROSE_UNCERTAIN = {
 ("p8_L_e02", 2), ("p8_L_e08", 1), ("p8_R_e02", 3), ("p8_R_e02", 4), ("p8_R_e04", 2), ("p8_R_e07", 2),
 ("p9_L_e04", 2), ("p9_L_e05", 2), ("p9_L_e08", 2),
 ("p10_L_e04", 2), ("p10_L_e06", 2), ("p10_R_e05", 2), ("p10_R_e06", 2), ("p10_R_e09", 2),
 ("p10_R_e10", 2), ("p10_R_e12", 2), ("p10_R_e13", 2),
 ("p11_L_e02", 2),
}
# explicit visual tone readings for tokens the original geometry gate left unresolved
PROSE_TONE_GOLD_UNRESOLVED = {
 ("p8_L_e07", 3): "55",
 ("p9_R_e01", 4): "21",
 ("p10_L_e09", 2): "35",
 ("p10_R_e12", 4): "35",
 ("p11_L_e05", 4): "22",
 ("p11_R_e01", 2): "55",
 ("p11_R_e07", 2): "33-35",  # 2026-12-17 user-confirmed 33-35
}
