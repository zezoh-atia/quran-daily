#!/usr/bin/env python3
"""Normalise digits in generated text.

Every caption this pipeline writes uses Latin digits (0-9), never Arabic-Indic
ones, because the two styles side by side read badly on a phone and Arabic-Indic
5 looks like a zero at caption size. The owner asked for this on 2026-12-09.
"""

ARABIC_INDIC = "٠١٢٣٤٥٦٧٨٩"
EASTERN_ARABIC = "۰۱۲۳۴۵۶۷۸۹"

_TABLE = {ord(ch): str(i) for i, ch in enumerate(ARABIC_INDIC)}
_TABLE.update({ord(ch): str(i) for i, ch in enumerate(EASTERN_ARABIC)})


def to_latin_digits(text: str) -> str:
    """Return text with every Arabic-Indic or Eastern Arabic digit as 0-9."""
    return text.translate(_TABLE)
