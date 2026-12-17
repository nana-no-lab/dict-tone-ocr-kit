# -*- coding: utf-8 -*-
"""Page-local visual reading resource for the body5 pilot.

Every value here was read by the pilot agent directly from 独立词条试核/pages/body5.png
(or enlarged crops derived only from that render).  No old OCR, v1/v2 tables or old
outputs were consulted.  The Chinese strings / IPA base labels are used for
(a) evaluation of EasyOCR / template matcher and (b) building page-local templates.
They are *not* a general lexicon and must not be used as ground truth for other pages.
"""

# Printed Chinese headwords (traditional/simplified exactly as visually read).
VISUAL_WORD = {
 1: "打河", 2: "打荷", 3: "打荷包", 4: "打思肔", 5: "打斧頭", 6: "打鼓趁興", 7: "打鼓邊", 8: "打預",
 9: "打敗仗", 10: "打大翻", 11: "打齋", 12: "打晒色", 13: "打低", 14: "打仔", 15: "打鷄",
 16: "打地氣", 17: "打理", 18: "打戲釘", 19: "打背語", 20: "打包踭", 21: "打飽□", 22: "打交",
 23: "打交叉", 24: "打抽", 25: "打武仔", 26: "打倒椗", 27: "打尿震", 28: "打對臺", 29: "打探",
}
# Rows where even the rare / variant printed glyph identity merits a typographic check.
VISUAL_WORD_UNCERTAIN = {4, 11, 26}
# 2026-12-16 二轮复核：第15条10x放大＋PP-OCRv6多输入一致读为“鷄”（奚+鳥，非“雞”），修正首轮手读。

# One base string per IPA token, ordered by (entry no, token no) i.e. read order.
# Unicode IPA symbols used: ɐ U+0250, ɔ U+0254, œ U+0153, ø U+00F8, ŋ U+014B.
# 2026-12-16 二轮复核：28.2 原图字形为带斜杠的 ø（tøy），不是 œ；已修正首轮转写。
VISUAL_BASE = [
 # 01 打河
 "ta", "hɔ",
 # 02 打荷
 "ta", "hɔ",
 # 03 打荷包
 "ta", "hɔ", "pau",
 # 04 打思肔
 "ta", "si", "iek",
 # 05 打斧頭
 "ta", "fu", "t'ɐu",
 # 06 打鼓趁興
 "ta", "ku", "ts'ɐn", "heŋ",
 # 07 打鼓邊
 "ta", "ku", "pin",
 # 08 打預
 "ta", "y",
 # 09 打敗仗
 "ta", "pai", "tsœŋ",
 # 10 打大翻
 "ta", "tai", "fan",
 # 11 打齋
 "ta", "tsai",
 # 12 打晒色
 "ta", "sai", "sek",
 # 13 打低
 "ta", "tɐi",
 # 14 打仔
 "ta", "tsɐi",
 # 15 打雞
 "ta", "kɐi",
 # 16 打地氣
 "ta", "tei", "hei",
 # 17 打理
 "ta", "lei",
 # 18 打戲釘
 "ta", "hei", "teŋ",
 # 19 打背語
 "ta", "pui", "y",
 # 20 打包踭
 "ta", "pau", "tsaŋ",
 # 21 打飽□
 "ta", "pau", "œk",
 # 22 打交
 "ta", "kau",
 # 23 打交叉
 "ta", "kau", "ts'a",
 # 24 打抽
 "ta", "ts'ɐu",
 # 25 打武仔
 "ta", "mou", "tsɐi",
 # 26 打倒椗
 "ta", "tou", "teŋ",
 # 27 打尿震
 "ta", "niu", "tsɐn",
 # 28 打對臺
 "ta", "tøy", "t'ɔi",
 # 29 打探
 "ta", "t'am",
]

# User-authoritative examples (HANDOFF): these two rows' Chinese+IPA may be treated as user-confirmed.
USER_CONFIRMED = {
 1: ("打河", "ta35 hɔ21-35"),
 3: ("打荷包", "ta35 hɔ21 pau55"),
}

# Round 2: user-confirmed tone readings by the actual printed glyph (not a model error).
# (entry no, token no) -> accepted tone cluster string
USER_CONFIRMED_TONES = {(6, 2): "35"}
