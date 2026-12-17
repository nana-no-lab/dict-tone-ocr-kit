"""Failure-isolated helpers for batch inference and empty-collection checks."""
from __future__ import annotations
from typing import Callable, Sequence, TypeVar

T = TypeVar("T")
R = TypeVar("R")


def safe_call(fn: Callable[..., R], *args, default: R | None = None, **kwargs) -> R | None:
    """Call ``fn`` and return ``default`` if it raises an ordinary exception."""
    try:
        return fn(*args, **kwargs)
    except Exception:
        return default


def safe_predict(predict_fn: Callable[[T], R], crop: T, default: R = 0.0) -> R:
    """Run a per-crop predictor; a bad/empty crop yields ``default`` instead of aborting a batch."""
    try:
        return predict_fn(crop)
    except Exception:
        return default


def complete_auto(token_count: int, token_flags: Sequence[bool]) -> bool:
    """True only when there is at least one token and every token passed its gate.

    ``all([])`` is True in Python; requiring a positive count avoids marking an entry with
    no recognized tokens as fully automatic.
    """
    return token_count > 0 and len(token_flags) == token_count and all(bool(x) for x in token_flags)
