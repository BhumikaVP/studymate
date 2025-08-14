import streamlit as st
import os
import tempfile
import re
from studymate_offline.pdf_loader import extract_text_with_pages
from studymate_offline.text_splitter import chunk_text_records
from studymate_offline.retriever import Retriever
from studymate_offline.utils import suggested_index_dir

# App settings
st.set_page_config(page_title="StudyMate Offline", page_icon="📚", layout="wide")
st.title("📚 StudyMate – Fully Offline (Definition Extractor)")

# Sidebar settings
with st.sidebar:
    st.header("Settings")
    chunk_size = st.number_input("Chunk size (chars)", 200, 4000, 1200, 100)
    chunk_overlap = st.number_input("Chunk overlap (chars)", 0, 1000, 200, 50)
    top_k = st.slider("Top-k chunks", 1, 20, 8)

# File uploader
uploaded = st.file_uploader("Upload one or more PDFs", type=["pdf"], accept_multiple_files=True)
status = st.empty()

# Session retriever
if "retriever" not in st.session_state:
    st.session_state.retriever = Retriever()

# Save uploaded PDFs to temp dir
def save_uploads(files):
    paths = []
    if not files:
        return paths
    tmpdir = tempfile.mkdtemp(prefix="studymate_off_")
    for f in files:
        p = os.path.join(tmpdir, f.name)
        with open(p, "wb") as out:
            out.write(f.read())
        paths.append(p)
    return paths

# Index building/reset buttons
col1, col2 = st.columns(2)

if col1.button("📦 Build / Update Index", use_container_width=True):
    pdf_paths = save_uploads(uploaded)
    if not pdf_paths:
        status.warning("Please upload PDFs first.")
    else:
        status.info("Extracting and indexing…")
        pages = []
        for path in pdf_paths:
            pages.extend(extract_text_with_pages(path))
        chunks = chunk_text_records(pages, int(chunk_size), int(chunk_overlap))
        st.session_state.retriever = Retriever(index_dir=suggested_index_dir(pdf_paths))
        st.session_state.retriever.build_index(chunks)
        status.success("Index built.")

if col2.button("🗑️ Reset Index", use_container_width=True):
    st.session_state.retriever.reset_index()
    status.success("Index cleared.")

st.markdown("---")

# Question input
question = st.text_input("Ask a question about your PDFs:", placeholder="e.g., What is an algorithm?")
if st.button("🔎 Answer", type="primary"):
    if not question.strip():
        st.warning("Type a question first.")
    else:
        hits = st.session_state.retriever.query(question, int(top_k))
        contexts = [{**m, "score": s} for (s, m) in hits]

        if not contexts:
            st.error("No matching text found in your PDFs.")
        else:
            # Get the best chunk text
            best_chunk = contexts[0]["text"]

            # Clean extra metadata
            best_chunk_clean = re.sub(r"\(Doc:.*?\)", "", best_chunk).strip()

            # Split into paragraphs and pick longest
            paragraphs = [p.strip() for p in best_chunk_clean.split("\n") if p.strip()]
            full_answer = max(paragraphs, key=lambda p: len(p))

            # Optional: try to find sentence starting with "An algorithm" or similar
            match = re.search(r"([A-Z][^.]*algorithm[^.]*\.)", full_answer, re.IGNORECASE)
            if match:
                full_answer = match.group(1).strip()

            # Display clean answer
            st.subheader("Answer")
            st.write(full_answer)

            # Display top source
            st.subheader("Source")
            top_source = contexts[0]
            st.markdown(
                f"- {os.path.basename(top_source['doc_id'])}, "
                f"p.{top_source['page']} (score {top_source['score']:.3f})"
            )
