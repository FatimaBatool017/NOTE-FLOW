import streamlit as st

import utils

st.set_page_config(page_title="StudyLM - AI Notebook", page_icon="📓", layout="wide")
st.title("📓 StudyLM")
st.caption("Upload documents, study smarter, turn YouTube into podcasts, and edit documents safely.")

if not utils.get_api_key():
    st.error("Add GEMINI_API_KEY to Streamlit secrets (see README).")
    st.stop()


def run(label, fn):
    """Run an AI step with a spinner and friendly error message."""
    try:
        with st.spinner(label):
            return fn()
    except Exception as e:
        st.error(f"Something went wrong: {e}")
        return None


def show_flashcards(cards):
    for i, c in enumerate(cards, 1):
        with st.expander(f"Card {i}: {c['front']}"):
            st.write(c["back"])


def show_quiz(items):
    for i, q in enumerate(items, 1):
        st.markdown(f"**Q{i}. {q['question']}**")
        with st.expander("Show answer"):
            st.write(q["answer"])


def show_mcqs(items):
    for i, q in enumerate(items):
        st.markdown(f"**Q{i+1}. {q['question']}**")
        st.radio("Choose", q["options"], index=None, key=f"mcq_{i}", label_visibility="collapsed")
    if st.button("Check answers"):
        score = 0
        for i, q in enumerate(items):
            right = q["options"][q["answer_index"]]
            if st.session_state.get(f"mcq_{i}") == right:
                score += 1
                st.success(f"Q{i+1}: Correct. {q['explanation']}")
            else:
                st.error(f"Q{i+1}: Answer is '{right}'. {q['explanation']}")
        st.subheader(f"Score: {score}/{len(items)}")


tab1, tab2, tab3 = st.tabs(["📚 Study Tools", "🎙️ YouTube to Podcast", "✏️ Document Editor"])

# ---------------- Tab 1: Study tools ----------------
with tab1:
    files = st.file_uploader("Upload PDF, PPTX, DOCX or TXT files", type=["pdf", "pptx", "docx", "txt", "md"],
                             accept_multiple_files=True)
    if files:
        text = "\n\n".join(f"### {f.name}\n{utils.extract_text(f)}" for f in files)
        if not text.strip():
            st.warning("No text found (scanned PDFs need OCR).")
        else:
            st.info(f"Loaded {len(files)} file(s), {len(text):,} characters.")
            n = st.slider("Number of questions/cards", 3, 20, 8)
            c1, c2, c3, c4, c5 = st.columns(5)
            if c1.button("Summary"):
                st.session_state.study = ("summary", run("Summarising...", lambda: utils.ask(
                    "Write a clear summary with headings and key points:\n\n" + text)))
            if c2.button("Easy notes"):
                st.session_state.study = ("notes", run("Making notes...", lambda: utils.ask(
                    "Turn this into simple study notes for a beginner: short bullets, "
                    "definitions in bold, and a short list of key terms at the end:\n\n" + text)))
            if c3.button("Flashcards"):
                st.session_state.study = ("cards", run("Making flashcards...", lambda: utils.ask(
                    f'Create {n} flashcards as JSON: [{{"front":"...","back":"..."}}].\n\n' + text, as_json=True)))
            if c4.button("Quiz"):
                st.session_state.study = ("quiz", run("Writing quiz...", lambda: utils.ask(
                    f'Create {n} short-answer quiz questions as JSON: [{{"question":"...","answer":"..."}}].\n\n'
                    + text, as_json=True)))
            if c5.button("MCQs"):
                for k in [k for k in st.session_state if str(k).startswith("mcq_")]:
                    del st.session_state[k]
                st.session_state.study = ("mcq", run("Writing MCQs...", lambda: utils.ask(
                    f'Create {n} multiple-choice questions as JSON: [{{"question":"...","options":["A","B","C","D"],'
                    f'"answer_index":0,"explanation":"..."}}]. Exactly 4 options.\n\n' + text, as_json=True)))

    kind, result = st.session_state.get("study", (None, None))
    if result:
        st.divider()
        if kind in ("summary", "notes"):
            st.markdown(result)
            st.download_button("Download", result, file_name=f"{kind}.md")
        elif kind == "cards":
            show_flashcards(result)
        elif kind == "quiz":
            show_quiz(result)
        elif kind == "mcq":
            show_mcqs(result)

# ---------------- Tab 2: YouTube to podcast ----------------
with tab2:
    url = st.text_input("YouTube link")
    if st.button("Create summary + podcast") and url:
        transcript = run("Fetching transcript...", lambda: utils.get_transcript(url))
        if transcript:
            summary = run("Summarising...", lambda: utils.ask(
                "Summarise this video transcript with headings and key points:\n\n" + transcript))
            script = run("Writing podcast script...", lambda: utils.ask(
                'Write a friendly 2-host podcast (Alex and Sam) of about 16-24 short lines that explains the '
                'main ideas of this video. Return JSON: {"title":"...","lines":[{"speaker":"Alex","text":"..."}]}. '
                'Speakers must be exactly "Alex" or "Sam".\n\n' + transcript, as_json=True))
            audio = run("Generating audio...", lambda: utils.make_audio(script["lines"])) if script else None
            st.session_state.yt = (summary, script, audio)
    if "yt" in st.session_state:
        summary, script, audio = st.session_state.yt
        st.subheader("Summary")
        st.markdown(summary or "")
        if script:
            st.subheader(script.get("title", "Podcast"))
            if audio:
                st.audio(audio, format="audio/mp3")
                st.download_button("Download MP3", audio, file_name="podcast.mp3")
            for l in script["lines"]:
                st.markdown(f"**{l['speaker']}:** {l['text']}")
    st.caption("If transcript fetching fails (some cloud hosts are blocked by YouTube), paste the transcript below.")
    manual = st.text_area("Or paste a transcript", height=120)
    if st.button("Use pasted transcript") and manual.strip():
        script = run("Writing podcast script...", lambda: utils.ask(
            'Write a friendly 2-host podcast (Alex and Sam), 16-24 short lines. Return JSON: '
            '{"title":"...","lines":[{"speaker":"Alex","text":"..."}]}\n\n' + manual, as_json=True))
        audio = run("Generating audio...", lambda: utils.make_audio(script["lines"])) if script else None
        summary = utils.ask("Summarise:\n\n" + manual)
        st.session_state.yt = (summary, script, audio)
        st.rerun()

# ---------------- Tab 3: Document editor ----------------
with tab3:
    st.write("Upload a **DOCX** or **TXT** file and describe the change. Everything else stays untouched.")
    doc = st.file_uploader("Document or meeting minutes", type=["docx", "txt", "md"], key="edit_file")
    instruction = st.text_area("Instruction", placeholder="Replace 'Mr. Ahmad Khan' with 'Mr. Imran Ali' in the attendee list.")
    if st.button("Apply edit") and doc and instruction.strip():
        data = doc.getvalue()
        fn = utils.edit_docx if doc.name.lower().endswith(".docx") else utils.edit_text
        res = run("Editing...", lambda: fn(data, instruction))
        if res:
            new_bytes, report = res
            if not report:
                st.warning("The AI found nothing to change for that instruction.")
            else:
                st.success(f"Changed {len(report)} line(s). Review before using:")
                for old, new in report:
                    st.markdown(f"~~{old}~~  \n➡️ **{new}**")
                st.download_button("Download edited file", new_bytes, file_name=f"edited_{doc.name}")
