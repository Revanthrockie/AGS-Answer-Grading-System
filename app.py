import streamlit as st
from PIL import Image
import time

# Core logic and models
from core import (
    load_models,
    extract_text_from_image,
    refine_student_answer,
    calculate_similarity_from_text,
)

# Subject utilities
from subject import get_subject_corrections

# PDF extraction
from pdf_extract import extract_text_from_pdf


# ----------------------------------------------------------------
# LOAD MODELS ONCE
# ----------------------------------------------------------------
models = load_models()

# ----------------------------------------------------------------
# UI HEADER
# ----------------------------------------------------------------
st.markdown(
    "<h1 style='font-size:128px; font-weight:700; margin-top:-10px; color: #FFA500;'>AI Answer Grading System</h1>",
    unsafe_allow_html=True
)
st.caption("Upload a student answer, provide a model answer, and get an automatic score.")

# Subject selection
subject = st.selectbox(
    "Select Subject",
    ["Biology", "Chemistry", "Physics"],
    index=0
)

# Load correction dictionary for the chosen subject
subject_corrections = get_subject_corrections(subject)

# ----------------------------------------------------------------
# STUDENT ANSWER EXTRACTION FROM IMAGE
# ----------------------------------------------------------------
st.subheader("Provide the Student Answer Sheet")
file = st.file_uploader("Upload Answer Sheet", type=["png", "jpg", "jpeg"])

if file:
    img = Image.open(file).convert("RGB")
    st.image(img, caption="Uploaded Answer Sheet", use_container_width=True)

    with st.spinner("Extracting text from student answer sheet..."):
        extracted = extract_text_from_image(models, img)

    st.subheader("📜 Extracted Raw Text from Answer Sheet")
    st.write(extracted)

    # Refine text
    if st.button("Refine Student Answer"):
        with st.spinner("Refining answer and applying subject corrections..."):
            time.sleep(1)
            refined = refine_student_answer(models, extracted, subject_corrections)
            st.session_state["refined_answer"] = refined

    if "refined_answer" in st.session_state:
        st.subheader("🧹 Refined Student Answer")
        st.write(st.session_state["refined_answer"])

# ----------------------------------------------------------------
# MODEL ANSWER INPUT SECTION
# ----------------------------------------------------------------
st.subheader("Provide the Model Answer")

ans1 = st.text_area("Model Answer 1 (Required)")

st.markdown("Or upload a PDF containing the model answer (optional):")
model_pdf = st.file_uploader(
    "Upload Model Answer PDF (optional)",
    type=["pdf"],
    key="model_answer_pdf"
)

pdf_answer = ""

if model_pdf is not None:
    with st.spinner("Extracting text from PDF..."):
        extracted_pdf = extract_text_from_pdf(model_pdf)

        if isinstance(extracted_pdf, str) and extracted_pdf.startswith("ERROR_PDF_EXTRACTION::"):
            st.error("Unable to extract PDF text. Please try another file.")
        elif extracted_pdf == "ERROR_PDF_EMPTY":
            st.error("No readable text found in this PDF. It may be a scanned image or protected file.")
        else:
            pdf_answer = st.text_area(
                "Extracted Model Answer from PDF (editable):",
                extracted_pdf,
                key="pdf_model_answer_edit"
            )

answers = []
if ans1.strip():
    answers.append(ans1)
if pdf_answer.strip():
    answers.append(pdf_answer)

marks = st.number_input("Enter Total Marks", min_value=1, value=10)

    # ----------------------------------------------------------------
    # EVALUATION
    # ----------------------------------------------------------------
if st.button("Evaluate"):
    if not answers:
        st.error("Please provide at least one model answer before evaluating.")
    elif "refined_answer" not in st.session_state:
        st.error("Please refine the extracted answer first.")
    else:
        res = calculate_similarity_from_text(
            models,
            st.session_state["refined_answer"],
            answers,
            marks
        )

        similarity = res["similarity_percentage"]
        marks_scored = res["marks_scored"]

        if similarity >= 75:
            level = "Excellent"
            badge_color = "#16a34a"  # green
        elif similarity >= 40:
            level = "Good"
            badge_color = "#facc15"  # yellow
        else:
            level = "Needs Improvement"
            badge_color = "#ef4444"  # red

        with st.container():
            st.markdown(
                f"""
                <div style="padding:16px;border-radius:8px;border:1px solid #e5e7eb;background-color:#ffffff;">
                    <div style="font-size:24px;font-weight:600;margin-bottom:8px;color:#111827;">
                        Similarity Score: {similarity}%
                    </div>
                    <div style="margin-bottom:12px;">
                        <span style="
                            display:inline-block;
                            padding:4px 10px;
                            border-radius:999px;
                            background-color:#111827;
                            color:#ffffff;
                            font-size:12px;
                            font-weight:500;
                        ">
                            {level}
                        </span>
                    </div>
                    <div style="font-size:18px;font-weight:500;margin-bottom:4px;color:#374151;">
                        Marks Awarded: {marks_scored}/{marks}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

# ----------------------------------------------------------------
# FOOTER
# ----------------------------------------------------------------
st.markdown("""
<hr style="border: 1px solid #e5e7eb; margin-top:40px;">

<h3 style="text-align:left; font-weight:600; margin-bottom:4px;">
<span style="font-weight:400;">AUTOMATED GRADING SYSTEM USING HYBRID OCR MODEL AND SEMANTIC SIMILARITY</span>
</h3>

<p style="text-align:left; font-size:14px; margin-top:2px;">
TEAM MEMBERS:
<br>1. Revanth M
<br>2. Shashank G
<br>3. Ajay L
<br>4. Chinmayee R
</p>

<p style="text-align:left; font-size:13px; margin-top:10px; color:#555;">
Powered by <strong>AIML, SKIT, Bengaluru, KA</strong>
</p>
""", unsafe_allow_html=True)
