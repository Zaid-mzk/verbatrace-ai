import os
import re
from collections import Counter
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from ..models import Document, DocumentChunk
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
STOPWORDS = {"the", "a", "an", "is", "are", "was", "were", "what", "which", "who", "when", "where", "why", "how", "in", "on", "of", "to", "for", "and", "or", "this", "that", "it", "me", "tell", "about", "document", "pdf", "doc", "whats", "summarize", "summary", "overview", "explain"}
NOT_FOUND_ANSWER = "I could not find that in this document."
LOW_CHUNK_SCORE_THRESHOLD = 2
SHORT_OR_GENERIC_TERM_LIMIT = 2
WIDENED_RETRIEVAL_LIMIT = 8
MAX_UNCITED_SOURCE_PAGES = 2
PAGE_CITATION_PATTERN = re.compile(r"\[\s*Page\s+(\d+(?:\s*,\s*Page\s+\d+)*)\s*\]", re.IGNORECASE)
SYNONYMS = {
    "qualification": ["education", "degree", "bachelor", "bachelors", "be", "btech", "graduated", "university", "college"],
    "qualifications": ["education", "degree", "bachelor", "be", "btech", "graduated"],
    "experience": ["worked", "work", "intern", "internship", "job", "role"],
    "skills": ["skill", "technologies", "tools", "languages", "frameworks"],
    "salary": ["stipend", "pay", "ctc", "compensation"],
    "joining": ["start", "training", "date"],
}
def answer_metadata_question(question: str, document: Document) -> str | None:
    normalized = " ".join(re.findall(r"[a-z0-9]+", question.lower()))
    if any(phrase in normalized for phrase in ("page count", "number of pages", "how many pages", "how many page", "total pages")):
        if document.page_count is None:
            return "The page count is unavailable for this document."
        return f"This document has {document.page_count} pages."
    if any(phrase in normalized for phrase in ("filename", "file name", "document name", "name of the file", "name of this file", "name of the document", "name of this document")):
        return f"The filename is {document.original_filename}."
    if any(phrase in normalized for phrase in ("file size", "size of the file", "size of this file", "pdf size", "size of the pdf", "how big", "how large")):
        return f"The file size is {document.file_size_bytes} bytes."
    if any(phrase in normalized for phrase in ("chunk count", "number of chunks", "how many chunks", "total chunks")):
        return f"This document has {document.chunk_count} chunks."
    return None

def _expanded_query_terms(question: str) -> tuple[list[str], list[str]]:
    terms = [t for t in re.findall(r"[a-z0-9]+", question.lower()) if t not in STOPWORDS and len(t) > 2]
    expanded = list(terms)
    for term in terms:
        expanded.extend(SYNONYMS.get(term, []))
    return terms, expanded

def _score_chunk(expanded_terms: list[str], chunk: DocumentChunk) -> int:
    counts = Counter(re.findall(r"[a-z0-9]+", chunk.content.lower()))
    return sum(counts[term] for term in expanded_terms)

def filter_answer_sources(question: str, answer: str, chunks: list[DocumentChunk]) -> list[DocumentChunk]:
    cited_pages = {
        int(page)
        for citation in PAGE_CITATION_PATTERN.findall(answer)
        for page in re.findall(r"\d+", citation)
    }
    _, expanded_terms = _expanded_query_terms(question)
    scored_chunks = [
        (_score_chunk(expanded_terms, chunk), chunk)
        for chunk in chunks
        if not cited_pages or chunk.page_number in cited_pages
    ]
    best_by_page: dict[int, tuple[int, DocumentChunk]] = {}
    for score, chunk in scored_chunks:
        existing = best_by_page.get(chunk.page_number)
        if existing is None or score > existing[0]:
            best_by_page[chunk.page_number] = (score, chunk)
    ranked_pages = sorted(best_by_page.values(), key=lambda item: item[0], reverse=True)
    if not cited_pages:
        ranked_pages = ranked_pages[:MAX_UNCITED_SOURCE_PAGES]
    return [chunk for _, chunk in ranked_pages]

def retrieve_chunks(question: str, chunks: list[DocumentChunk], limit: int = 5) -> list[DocumentChunk]:
    q = question.lower()
    if any(w in q for w in ("summar", "overview", "what is this", "whats this", "what's this", "about this", "main topic", "explain this")):
        step = max(1, len(chunks) // limit)
        return list(chunks[::step][:limit])
    terms, expanded = _expanded_query_terms(question)
    if not expanded:
        return chunks[:WIDENED_RETRIEVAL_LIMIT]
    scored = []
    for chunk in chunks:
        scored.append((_score_chunk(expanded, chunk), chunk))
    scored.sort(key=lambda item: item[0], reverse=True)
    if not scored or scored[0][0] == 0:
        if len(terms) <= SHORT_OR_GENERIC_TERM_LIMIT:
            return [chunk for _, chunk in scored[:WIDENED_RETRIEVAL_LIMIT]]
        return list(chunks) if len(chunks) <= 10 else []
    if scored[0][0] < LOW_CHUNK_SCORE_THRESHOLD and len(terms) <= SHORT_OR_GENERIC_TERM_LIMIT:
        return [chunk for _, chunk in scored[:WIDENED_RETRIEVAL_LIMIT]]
    return [chunk for score, chunk in scored if score > 0][:limit]
def answer_question(question: str, chunks: list[DocumentChunk]) -> str:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing. Set it in backend/.env.")
    context = "\n\n".join(f"[Page {c.page_number}]\n{c.content}" for c in chunks)
    prompt = (
        "Answer using only the document excerpts below. "
        "For factual questions, if the answer is not in the excerpts, say: I could not find that in this document. "
        "For opinion or evaluation questions (e.g. is this good, worthy, suitable), give a reasoned assessment based only on evidence in the excerpts, and label it as your assessment. "
        "Cite every factual claim with [Page X]. Do not invent information.\n\n"
        f"Excerpts:\n{context}\n\nQuestion: {question}"
    )
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        contents=prompt,
    )
    return (response.text or "").strip()
