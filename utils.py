"""Helpers: Gemini calls, file reading, YouTube transcripts, audio, document editing."""
import io
import json
import os
import re

import streamlit as st
from google import genai
from google.genai import types

MODEL = "gemini-2.5-flash"
MAX_CHARS = 150_000  # keeps prompts inside the model limit


# ---------- Gemini ----------
def get_api_key():
    try:
        key = st.secrets["GEMINI_API_KEY"]
    except Exception:
        key = os.environ.get("GEMINI_API_KEY", "")
    return key


def ask(prompt, system=None, as_json=False):
    key = get_api_key()
    if not key:
        raise RuntimeError("GEMINI_API_KEY is missing. Add it to Streamlit secrets.")
    client = genai.Client(api_key=key)
    config = types.GenerateContentConfig(
        system_instruction=system,
        response_mime_type="application/json" if as_json else None,
        temperature=0.2 if as_json else 0.6,
    )
    resp = client.models.generate_content(model=MODEL, contents=prompt[:MAX_CHARS], config=config)
    text = resp.text or ""
    if as_json:
        text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
        return json.loads(text)
    return text


# ---------- Reading uploaded files ----------
def extract_text(uploaded):
    name = uploaded.name.lower()
    data = uploaded.getvalue()
    if name.endswith(".pdf"):
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        return "\n".join((p.extract_text() or "") for p in reader.pages)
    if name.endswith(".docx"):
        from docx import Document
        return "\n".join(p.text for p in all_paragraphs(Document(io.BytesIO(data))))
    if name.endswith(".pptx"):
        from pptx import Presentation
        out = []
        for i, slide in enumerate(Presentation(io.BytesIO(data)).slides, 1):
            out.append(f"--- Slide {i} ---")
            for shape in slide.shapes:
                if shape.has_text_frame:
                    out.append(shape.text_frame.text)
        return "\n".join(out)
    return data.decode("utf-8", errors="ignore")  # txt, md


# ---------- YouTube ----------
def video_id(url):
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else None


def get_transcript(url):
    from youtube_transcript_api import YouTubeTranscriptApi
    vid = video_id(url)
    if not vid:
        raise ValueError("Could not find a video ID in that link.")
    snippets = YouTubeTranscriptApi().fetch(vid)
    return " ".join(s.text for s in snippets)


# ---------- Podcast audio ----------
def make_audio(lines):
    """Two voices: Alex (US accent) and Sam (UK accent). Returns MP3 bytes."""
    from gtts import gTTS
    tld = {"Alex": "com", "Sam": "co.uk"}
    buf = io.BytesIO()
    for line in lines:
        tts = gTTS(text=line["text"], lang="en", tld=tld.get(line["speaker"], "com"))
        tts.write_to_fp(buf)
    return buf.getvalue()


# ---------- Document editing (changes only what is asked) ----------
def all_paragraphs(doc):
    paras = list(doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                paras.extend(cell.paragraphs)
    return paras


def set_par_text(par, text):
    if par.runs:  # keep the first run's font/formatting
        par.runs[0].text = text
        for r in par.runs[1:]:
            r.text = ""
    else:
        par.add_run(text)


def plan_edits(numbered_text, instruction):
    prompt = f"""You edit official documents and meeting minutes.
Apply ONLY this instruction: {instruction}

Rules:
- Change only the lines that the instruction requires.
- Never alter names, dates, numbers, titles or wording elsewhere.
- Keep the same tone and style as the original line.
- If the instruction does not apply, return an empty list.
Return JSON: {{"changes":[{{"index":<int>,"new_text":"<full replacement line>"}}]}}

DOCUMENT (each line starts with [index]):
{numbered_text}"""
    return ask(prompt, as_json=True).get("changes", [])


def edit_docx(data, instruction):
    from docx import Document
    doc = Document(io.BytesIO(data))
    paras = all_paragraphs(doc)
    numbered = "\n".join(f"[{i}] {p.text}" for i, p in enumerate(paras) if p.text.strip())
    changes = plan_edits(numbered, instruction)
    report = []
    for c in changes:
        i = c["index"]
        if 0 <= i < len(paras):
            report.append((paras[i].text, c["new_text"]))
            set_par_text(paras[i], c["new_text"])
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue(), report


def edit_text(data, instruction):
    lines = data.decode("utf-8", errors="ignore").split("\n")
    numbered = "\n".join(f"[{i}] {l}" for i, l in enumerate(lines) if l.strip())
    changes = plan_edits(numbered, instruction)
    report = []
    for c in changes:
        i = c["index"]
        if 0 <= i < len(lines):
            report.append((lines[i], c["new_text"]))
            lines[i] = c["new_text"]
    return "\n".join(lines).encode("utf-8"), report
