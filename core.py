"""Core logic for the AI Grading System.

This module is **UI-agnostic** and contains:
- Model loading
- OCR text extraction from images (printed + handwritten)
- Text enhancement and subject-aware refinement
- Semantic similarity scoring and marks computation

The Streamlit app (`app.py`) should:
- Call `load_models()` once and keep the returned `models` dict
- Pass `models` into the functions defined here
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, List

import cv2
import numpy as np
from PIL import Image

import easyocr
import torch
import wordninja
from sentence_transformers import SentenceTransformer, util
from transformers import (
    AutoModelForSeq2SeqLM,
    AutoTokenizer,
    TrOCRProcessor,
    VisionEncoderDecoderModel,
)

from subject import correct_subject_terms


# Avoid TensorFlow warnings when using HuggingFace transformers
os.environ["TRANSFORMERS_NO_TF"] = "1"


# ---------------------------------------------------------------------------
# 1️⃣ MODEL LOADING
# ---------------------------------------------------------------------------

def load_models() -> Dict[str, Any]:
    """Load and return all models used in the pipeline.

    Returns
    -------
    dict
        A dictionary containing all loaded models and processors.
    """

    device = torch.device("mps") if torch.backends.mps.is_available() else torch.device("cpu")

    models: Dict[str, Any] = {}
    models["device"] = device

    # Sentence embedding model for semantic similarity
    models["embedding_model"] = SentenceTransformer(
        "all-MiniLM-L6-v2",
        device=str(device)
    )

    # Handwriting OCR (TrOCR) — optional, guard against version / device issues
    try:
        models["trocr_processor"] = TrOCRProcessor.from_pretrained(
            "microsoft/trocr-base-handwritten"
        )
        trocr_model = VisionEncoderDecoderModel.from_pretrained(
            "microsoft/trocr-base-handwritten"
        ).to(device)
        models["trocr_model"] = trocr_model
    except Exception:
        # If there is any problem loading TrOCR (e.g., incompatible torch/transformers),
        # fall back to printed-text OCR only.
        models["trocr_processor"] = None
        models["trocr_model"] = None

    # Printed OCR (EasyOCR)
    models["easyocr_reader"] = easyocr.Reader(["en"], gpu=False)

    # Offline grammar correction model (currently optional / disabled in app)
    models["grammar_tokenizer"] = AutoTokenizer.from_pretrained(
        "prithivida/grammar_error_correcter_v1"
    )
    grammar_model = AutoModelForSeq2SeqLM.from_pretrained(
        "prithivida/grammar_error_correcter_v1"
    ).to(device)
    models["grammar_model"] = grammar_model

    return models


# ---------------------------------------------------------------------------
# 2️⃣ RAW TEXT ENHANCEMENT
# ---------------------------------------------------------------------------

def enhance_text(raw_list: List[str]) -> str:
    """Clean and lightly normalize a list of OCR text fragments.

    - Joins fragments
    - Removes weird characters
    - Normalizes whitespace
    - Splits suspiciously long or mixed tokens using `wordninja`
    """

    text = " ".join(raw_list)

    # Remove unusual characters, keep basic punctuation
    text = re.sub(r"[^a-zA-Z0-9\s\.,\?!\-\'\"]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    # Try to split merged words
    words: List[str] = []
    for w in text.split():
        if len(w) > 12 or any(c.isdigit() for c in w):
            words.extend(wordninja.split(w))
        else:
            words.append(w)

    return " ".join(words)


# ---------------------------------------------------------------------------
# 3️⃣ OPTIONAL OFFLINE GRAMMAR CORRECTION
# ---------------------------------------------------------------------------

def correct_grammar(models: Dict[str, Any], text: str) -> str:
    """Apply offline grammar correction using the loaded model.

    Note: This is *not* used by default in the refinement pipeline, but
    is kept here for future use. The calling code can decide whether to
    enable it or not.
    """

    tokenizer = models["grammar_tokenizer"]
    model = models["grammar_model"]

    device = models.get("device", torch.device("cpu"))

    input_text = "gec: " + text
    inputs = tokenizer.encode(
        input_text,
        return_tensors="pt",
        max_length=512,
        truncation=True,
    ).to(device)

    with torch.no_grad():
        outputs = model.generate(
            inputs,
            max_length=512,
            num_beams=4,
            early_stopping=True,
        )

    corrected = tokenizer.decode(outputs[0], skip_special_tokens=True)
    return corrected


# ---------------------------------------------------------------------------
# 4️⃣ HYBRID OCR PIPELINE (PRINTED + HANDWRITTEN)
# ---------------------------------------------------------------------------

def extract_text_from_image(models: Dict[str, Any], image: Image.Image) -> List[str]:
    """Extract text from an answer sheet image.

    Combines:
    - EasyOCR for printed text
    - TrOCR for handwritten text

    Returns a list of text fragments which can be later enhanced and joined.
    """

    img_np = np.array(image)

    # Printed text via EasyOCR (paragraph mode)
    printed: List[str] = models["easyocr_reader"].readtext(
        img_np, detail=0, paragraph=True
    )

    handwritten_segments: List[str] = []

    # Handwritten text via TrOCR (if available)
    trocr_processor = models.get("trocr_processor")
    trocr_model = models.get("trocr_model")
    device = models.get("device", torch.device("cpu"))

    if trocr_processor is not None and trocr_model is not None:
        gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
        denoise = cv2.fastNlMeansDenoising(gray, h=20)
        denoise_rgb = cv2.cvtColor(denoise, cv2.COLOR_GRAY2RGB)
        pil = Image.fromarray(denoise_rgb)

        pixel_vals = trocr_processor(pil, return_tensors="pt").pixel_values.to(device)
        gen = trocr_model.generate(pixel_vals)
        handwritten_text = trocr_processor.batch_decode(
            gen, skip_special_tokens=True
        )[0]

        if handwritten_text and handwritten_text.strip():
            handwritten_segments.append(handwritten_text)

    # Return printed segments plus any handwritten segments we managed to extract
    return printed + handwritten_segments


# ---------------------------------------------------------------------------
# 5️⃣ STUDENT ANSWER REFINEMENT (SUBJECT-AWARE)
# ---------------------------------------------------------------------------

def refine_student_answer(
    models: Dict[str, Any],
    extracted: List[str],
    subject_corrections: Dict[str, str],
    use_grammar: bool = False,
) -> str:
    """Refine raw OCR text into a cleaner student answer string.

    Steps:
    1. Basic cleanup via `enhance_text`.
    2. Apply subject-specific term corrections.
    3. Optionally run offline grammar correction.
    """

    # 1) Basic cleanup of OCR output
    student_raw = enhance_text(extracted)

    # 2) SUBJECT-specific corrections (e.g., photosynthesis, chlorophyll)
    student_subject = correct_subject_terms(student_raw, subject_corrections)

    # 3) Optional grammar correction (disabled by default for performance
    #    and to avoid over-correcting technical terms).
    if use_grammar:
        student_final = correct_grammar(models, student_subject)
    else:
        student_final = student_subject

    return student_final


# ---------------------------------------------------------------------------
# 6️⃣ SIMILARITY & MARKING
# ---------------------------------------------------------------------------

def calculate_similarity_from_text(
    models: Dict[str, Any],
    student_answer: str,
    answers: List[str],
    total_marks: float,
) -> Dict[str, float]:
    """Calculate similarity between student answer and model answers.

    Parameters
    ----------
    models:
        The loaded models dict (must include `embedding_model`).
    student_answer:
        The refined student answer string.
    answers:
        A list of one or more model answers (text or PDF-derived).
    total_marks:
        The maximum marks for the question.

    Returns
    -------
    dict
        {
            "corrected_student_answer": student_answer,
            "similarity_percentage": similarity * 100,
            "marks_scored": similarity * total_marks,
        }
    """

    if not answers:
        return {
            "corrected_student_answer": student_answer,
            "similarity_percentage": 0.0,
            "marks_scored": 0.0,
        }

    emb_student = models["embedding_model"].encode(
        student_answer, convert_to_tensor=True
    )

    best_score = 0.0

    for ans in answers:
        if not ans or not ans.strip():
            continue

        emb_ans = models["embedding_model"].encode(ans, convert_to_tensor=True)
        score = float(util.cos_sim(emb_student, emb_ans).item())

        if score > best_score:
            best_score = score

    similarity_percentage = round(best_score * 100.0, 2)
    marks_scored = round(best_score * float(total_marks), 2)

    return {
        "corrected_student_answer": student_answer,
        "similarity_percentage": similarity_percentage,
        "marks_scored": marks_scored,
    }


__all__ = [
    "load_models",
    "extract_text_from_image",
    "refine_student_answer",
    "calculate_similarity_from_text",
]
