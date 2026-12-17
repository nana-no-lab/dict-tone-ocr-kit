# -*- coding: utf-8 -*-
"""Pilot-agent visual readings of IPA base tokens on adjacent body pages 6-7 (round 2).

Read from token crop sheets generated only from pages/pdf53_printed6.png and pdf54_printed7.png.
Tokens whose fine vowel/coda identity could not be settled at this zoom are listed in UNCERTAIN and
excluded from strict accuracy denominators. No old OCR or old body tables were consulted.

Round4 erratum after independent visual re-audit against clean printed syllable-table glyphs:
  earlier hand transcription used ASCII plain o/a in a few rimes that the book prints as open ɔ / turned ɐ.
  Corrected P6 (9,2) kuan->kuɐn, (16,3) foŋ->fɔŋ; P7 (7,2),(8,2),(9,2),(10,2) foŋ->fɔŋ,
  (11,3) kuan->kuɐn, (12,2) t'oŋ->t'ɔŋ. Round3 metrics against the frozen old spelling are kept in REPORT;
  the corrected figures are reported separately, not silently mixed. Evidence: debug/round4_rime_audit_montage.png.

Round6 erratum (2026-12-17, lead ipa review after clean closed-o prototype oŋ was added):
  Round4 wrongly turned several printed closed-o rimes into open ɔ. Re-audit with 8x crops
  debug/_lead_o_check_p6_p7.png and debug/_r6_p7_o_vs_openo_compare.png shows:
    P6 (16,3) is closed foŋ (round4 had changed the original correct "foŋ" to "fɔŋ" — reverted);
    P7 (7,2),(8,2),(9,2),(10,2) are closed foŋ and (12,2) is closed t'oŋ (reverted to the round2 readings).
  Still open ɔ (unchanged): P6 (7,3) pɔŋ; P7 (4,2),(5,2) kɔŋ. Still turned ɐ (unchanged):
  P6 (9,2) kuɐn, P7 (11,3) kuɐn. Earlier rounds' metrics remain recorded as history in REPORT;
  current gold is the round6-corrected reading.
"""
P6_GOLD = {
 (1,1):"ta",(1,2):"ham",(1,3):"lou",
 (2,1):"ta",(2,2):"ts'ɐm",
 (3,1):"ta",(3,2):"tim",
 (4,1):"ta",(4,2):"tim",
 (5,1):"ta",(5,2):"tsim",
 (6,1):"ta",(6,2):"tan",
 (7,1):"ta",(7,2):"tan",(7,3):"pɔŋ",
 (8,1):"ta",(8,2):"lan",(8,3):"tsai",(8,4):"put",
 (9,1):"ta",(9,2):"kuɐn",(9,3):"tɐu",
 (10,1):"ta",(10,2):"nɐn",(10,3):"tou",(10,4):"fok",
 (11,1):"ta",
 (12,1):"ta",(12,2):"sin",(12,3):"tou",
 (13,1):"ta",(13,2):"hin",
 (14,1):"ta",(14,2):"in",
 (15,1):"ta",(15,2):"lyn",(15,3):"tsɔŋ",
 (16,1):"ta",(16,2):"tsyn",(16,3):"foŋ",  # round6: closed o (reverted round4 fɔŋ)
 (17,1):"ta",(17,2):"laŋ",(17,3):"tsɐn",
 (18,1):"ta",(18,2):"tsaŋ",
 (19,1):"ta",(19,2):"k'uaŋ",(19,3):"k'uaŋ",
 (20,1):"ta",(20,2):"uaŋ",
 (21,1):"ta",(21,2):"uaŋ",(21,3):"ta",(21,4):"tim",
 (22,1):"ta",(22,2):"teŋ",(22,3):"lɔ",
 (23,1):"ta",(23,2):"tseŋ",
 (24,1):"ta",(24,2):"seŋ",(24,3):"tsy",(24,4):"i",
 (25,1):"ta",(25,2):"seŋ",(25,3):"tseŋ",(25,4):"sɐn",
}
P6_UNCERTAIN = {(6,2),(7,2),(15,3),(19,2),(20,2),(25,4)}

P7_GOLD = {
 (1,1):"ta",(1,2):"tsœŋ",
 (2,1):"ta",(2,2):"sœŋ",(2,3):"tsi",
 (3,1):"ta",(3,2):"sœŋ",
 (4,1):"ta",(4,2):"kɔŋ",
 (5,1):"ta",(5,2):"kɔŋ",(5,3):"ka",
 (6,1):"ta",
 (7,1):"ta",(7,2):"foŋ",  # round6: closed o (reverted round4 fɔŋ)
 (8,1):"ta",(8,2):"foŋ",(8,3):"ts'ɛ",  # round6: closed o
 (9,1):"ta",(9,2):"foŋ",  # round6: closed o
 (10,1):"ta",(10,2):"foŋ",  # round6: closed o
 (11,1):"ta",(11,3):"kuɐn",
 (12,1):"ta",(12,2):"t'oŋ",  # round6: closed o (reverted round4 t'ɔŋ)
 (13,1):"ta",
}
P7_UNCERTAIN = {(6,2),(6,3),(9,3),(10,3),(11,2),(12,3)}
