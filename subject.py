

"""Subject utilities for the AI grading system.

This module is responsible for:
- Loading subject-specific correction dictionaries from the `Dictionary/` package.
- Applying those corrections to raw OCR text for the chosen subject.
"""

from __future__ import annotations

import importlib
from typing import Dict


def get_subject_corrections(subject: str) -> Dict[str, str]:

    if not subject:
        return {}

    module_name = f"Dictionary.{subject.lower()}"
    attr_name = f"{subject.upper()}_CORRECTIONS"

    try:
        dictionary_module = importlib.import_module(module_name)
        corrections = getattr(dictionary_module, attr_name, {})
    except Exception:
        # Any import error → no corrections available for this subject
        return {}

    # Ensure we always return a dict
    if not isinstance(corrections, dict):
        return {}

    # Normalize keys to lowercase for safer matching
    normalized: Dict[str, str] = {}
    for wrong, right in corrections.items():
        if isinstance(wrong, str) and isinstance(right, str):
            normalized[wrong.lower()] = right

    return normalized


def correct_subject_terms(text: str, subject_corrections: Dict[str, str]) -> str:
    if not text:
        return ""

    if not subject_corrections:
        # Nothing to correct, but still normalize spacing/capitalization a bit
        sentences = [s.strip() for s in text.split(".") if s.strip()]
        return ". ".join(s.capitalize() for s in sentences)

    # Work on a lowercase copy so replacements are case-insensitive
    lowered = text.lower()

    for wrong, right in subject_corrections.items():
        if wrong:
            lowered = lowered.replace(wrong.lower(), right)

    # Basic sentence-style formatting: split on '.', strip, and capitalize
    sentences = [s.strip() for s in lowered.split(".") if s.strip()]
    corrected = ". ".join(s.capitalize() for s in sentences)

    return corrected


__all__ = [
    "get_subject_corrections",
    "correct_subject_terms",
]