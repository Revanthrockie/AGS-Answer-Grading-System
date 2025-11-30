import re
from PyPDF2 import PdfReader

def extract_text_from_pdf(file) -> str:
    """
    Extracts and returns cleaned text from a PDF file.
    Returns a plain string with spaces normalized.
    On error, returns a string starting with 'ERROR_PDF_EXTRACTION::'.
    """
    try:
        # Streamlit's UploadedFile is a file-like object, PdfReader can handle it directly
        reader = PdfReader(file)

        text_parts = []

        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)

        # Join all page texts
        text = " ".join(text_parts)

        # Normalize whitespace
        text = re.sub(r"\s+", " ", text).strip()

        # If nothing extracted, return a special marker
        if not text:
            return "ERROR_PDF_EMPTY"

        return text

    except Exception as e:
        return f"ERROR_PDF_EXTRACTION::{e}"