"""Status vocabulary and grouping helpers for five-field dictionary OCR drafts."""
from __future__ import annotations
from collections import Counter, defaultdict
from typing import Iterable, Mapping, Sequence

CLEAN_COLUMNS = ("序号", "页数", "首字音节", "词语音标", "词语中文", "整条状态")
STATUS_FULL = "中文✓ 音标✓"
STATUS_FULL_UNCERTAIN = "中文✓ 音标✓（含手读不确定）"
STATUS_CN_NO_IPA = "中文✓ 音标✗"
STATUS_NO_CN_IPA = "中文✗ 音标✓"
STATUS_NONE = "中文✗ 音标✗"
PENDING = "待核"
FULL_AUTO_STATUSES = (STATUS_FULL, STATUS_FULL_UNCERTAIN)


def token_display(base_ok: bool, base: str, tone_ok: bool, tone: str) -> tuple[str, bool]:
    """Return the user-facing display and complete flag for one IPA token.

    Missing/unaccepted parts become ``?``. An explicit empty base or tone is treated as not
    available even if the corresponding gate flag is True.
    """
    base_ok = bool(base_ok and base)
    tone_ok = bool(tone_ok and tone)
    if base_ok and tone_ok:
        return f"{base}{tone}", True
    if base_ok:
        return f"{base}?", False
    return "?", False


def first_tone(token: Mapping | None) -> str:
    """Return the first tone string only when its gate is auto and the value is non-empty."""
    if token and token.get("tone_status") == "auto" and str(token.get("tone_str", "")) != "":
        return str(token["tone_str"])
    return PENDING


def tone_sort_key(tone: str) -> tuple[int, tuple[int, ...]]:
    """Sort numeric tone values (including hyphenated compounds) before ``待核``."""
    if tone == PENDING:
        return (1, ())
    parts = tuple(int(p) for p in str(tone).split("-") if p.isdigit())
    return (0, parts) if parts else (0, (10**9,))


def status_from_sides(cn_auto: bool, ipa_complete: bool, has_uncertain: bool = False) -> str:
    """Compose the whole-entry status from Chinese-headword and IPA side flags."""
    if cn_auto and ipa_complete:
        return STATUS_FULL_UNCERTAIN if has_uncertain else STATUS_FULL
    if ipa_complete:
        return STATUS_NO_CN_IPA
    if cn_auto:
        return STATUS_CN_NO_IPA
    return STATUS_NONE


def is_full_auto(status: str) -> bool:
    return status in FULL_AUTO_STATUSES


def summarize_statuses(statuses: Iterable[str]) -> dict[str, int]:
    return dict(Counter(statuses))


def build_syllable_index(
    rows: Sequence[Mapping],
    first_tone_by_entry: Mapping[str, str],
) -> list[tuple[str, str, list[int]]]:
    """Aggregate pages for first syllables that have both base and tone accepted.

    ``rows`` need ``entry_id``, ``页数``, and ``首字音节``. Returns ``(syllable, tone, pages)``
    sorted by numeric tone then syllable; pages are unique and ascending.
    """
    pages: dict[tuple[str, str], set[int]] = defaultdict(set)
    for row in rows:
        syllable = str(row.get("首字音节") or "")
        tone = str(first_tone_by_entry.get(str(row.get("entry_id")), PENDING))
        if syllable and tone != PENDING:
            pages[(syllable, tone)].add(int(row["页数"]))
    return sorted(
        ((s, t, sorted(v)) for (s, t), v in pages.items()),
        key=lambda item: (tone_sort_key(item[1]), item[0]),
    )


def classify_review_priority(base_ok: bool, tone: str, status: str) -> tuple[str, str]:
    """Classify a row for a human review queue.

    Returns ``(code, focus)`` where code is ``P1`` (first-syllable base/tone pending),
    ``P2`` (first syllable accepted but rest pending), or ``P3`` (both sides fully automatic;
    optional spot-check only). ``✓`` means an automatic gate passed, not human confirmation.
    """
    if is_full_auto(status):
        return "P3", "可选抽查：两侧全自动；✓只表示自动门通过，不是人工确认"
    tone_ok = tone != PENDING
    if not (base_ok and tone_ok):
        missing = []
        if not base_ok:
            missing.append("首字音节缺")
        if not tone_ok:
            missing.append("首调待核")
        return "P1", "；".join(missing) + "（影响按首调分类/音节表）"
    return "P2", "首字已自动；后续音标或中文词目待核"
