import logging
import math
import os
import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID
from dotenv import load_dotenv
from google import genai
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import Document, DocumentChunk
from .embeddings import embed_texts
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
logger = logging.getLogger(__name__)
STOPWORDS = {"the", "a", "an", "is", "are", "was", "were", "what", "which", "who", "when", "where", "why", "how", "in", "on", "of", "to", "for", "and", "or", "this", "that", "it", "me", "tell", "about", "document", "pdf", "doc", "whats", "summarize", "summary", "overview", "explain"}
NOT_FOUND_ANSWER = "I could not find that in this document."
LOW_CHUNK_SCORE_THRESHOLD = 2
SHORT_OR_GENERIC_TERM_LIMIT = 2
WIDENED_RETRIEVAL_LIMIT = 8
RETRIEVAL_CANDIDATE_LIMIT = 20
RRF_K = 60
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

def _cited_pages(text: str) -> set[int]:
    return {
        int(page)
        for citation in PAGE_CITATION_PATTERN.findall(text)
        for page in re.findall(r"\d+", citation)
    }

def filter_answer_sources(question: str, answer: str, chunks: list[DocumentChunk]) -> list[DocumentChunk]:
    cited_pages = _cited_pages(answer)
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

def _sentences(text: str) -> list[str]:
    normalized = re.sub(r"\s+", " ", text).strip()
    return [sentence.strip() for sentence in re.split(r"(?<=[.!?])\s+", normalized) if sentence.strip()]

def _keyword_terms(text: str) -> set[str]:
    return {
        term
        for term in re.findall(r"[a-z0-9]+", text.lower())
        if term not in STOPWORDS and len(term) > 2
    }

def _answer_terms_by_page(answer: str) -> tuple[dict[int, set[str]], set[str]]:
    terms_by_page: dict[int, set[str]] = {}
    all_terms: set[str] = set()
    previous_terms: set[str] | None = None
    pending_pages: set[int] = set()
    for sentence in _sentences(answer):
        prefix = PAGE_CITATION_PATTERN.match(sentence)
        if prefix:
            pages = _cited_pages(prefix.group())
            if previous_terms is None:
                pending_pages.update(pages)
            else:
                for page in pages:
                    terms_by_page.setdefault(page, set()).update(previous_terms)
            sentence = sentence[prefix.end():].strip()
        if not sentence:
            continue
        cited_pages = _cited_pages(sentence)
        terms = _keyword_terms(PAGE_CITATION_PATTERN.sub(" ", sentence))
        all_terms.update(terms)
        for page in pending_pages | cited_pages:
            terms_by_page.setdefault(page, set()).update(terms)
        pending_pages.clear()
        previous_terms = terms
    return terms_by_page, all_terms

def source_snippet(question: str, answer: str, chunk: DocumentChunk, max_chars: int = 300) -> str:
    sentences = _sentences(chunk.content)
    if not sentences:
        return ""
    answer_terms_by_page, all_answer_terms = _answer_terms_by_page(answer)
    answer_terms = answer_terms_by_page.get(chunk.page_number, all_answer_terms)
    question_terms = _keyword_terms(question)
    scores = []
    for index, sentence in enumerate(sentences):
        sentence_terms = _keyword_terms(sentence)
        score = 2 * len(sentence_terms & answer_terms) + len(sentence_terms & question_terms)
        scores.append((score, index, sentence))
    selected = sorted(scores, key=lambda item: (-item[0], item[1]))[:2]
    if len(selected) > 1 and selected[1][0] < selected[0][0] / 2:
        selected = selected[:1]
    selected = sorted((item for item in selected if item[0] > 0), key=lambda item: item[1])
    if not selected:
        selected = [(scores[0][0], 0, sentences[0])]
    snippet = " ".join(sentence for _, _, sentence in selected)
    if len(snippet) > max_chars:
        snippet = snippet[:max_chars - 3].rstrip() + "..."
    return snippet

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

def reciprocal_rank_fusion(
    vector_candidates: Sequence[DocumentChunk],
    lexical_candidates: Sequence[DocumentChunk],
    limit: int = 5,
    rrf_k: int = RRF_K,
) -> list[DocumentChunk]:
    scores: dict[UUID, float] = {}
    chunks_by_id: dict[UUID, DocumentChunk] = {}
    first_seen: dict[UUID, int] = {}
    for candidates in (vector_candidates, lexical_candidates):
        seen: set[UUID] = set()
        for rank, chunk in enumerate(candidates, start=1):
            if chunk.id in seen:
                continue
            seen.add(chunk.id)
            chunks_by_id[chunk.id] = chunk
            first_seen.setdefault(chunk.id, len(first_seen))
            scores[chunk.id] = scores.get(chunk.id, 0.0) + 1 / (rrf_k + rank)
    ranked_ids = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], first_seen[chunk_id]))
    return [chunks_by_id[chunk_id] for chunk_id in ranked_ids[:limit]]

def _vector_candidates(
    query_embedding: list[float],
    chunks: Sequence[DocumentChunk],
    db: Session,
    document_id: UUID,
    owner_id: UUID,
) -> list[DocumentChunk]:
    chunk_by_id = {chunk.id: chunk for chunk in chunks}
    scope = (
        Document.id == document_id,
        Document.owner_id == owner_id,
        DocumentChunk.document_id == document_id,
        DocumentChunk.embedding.is_not(None),
    )
    query = select(DocumentChunk).join(
        Document, Document.id == DocumentChunk.document_id
    ).where(*scope)
    if db.get_bind().dialect.name == "postgresql":
        return list(db.scalars(
            query.order_by(DocumentChunk.embedding.cosine_distance(query_embedding))
            .limit(RETRIEVAL_CANDIDATE_LIMIT)
        ).all())

    rows = db.execute(
        select(DocumentChunk.id, DocumentChunk.embedding)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(*scope)
    ).all()
    scored: list[tuple[float, DocumentChunk]] = []
    for chunk_id, embedding in rows:
        if embedding is None or len(embedding) != len(query_embedding):
            continue
        chunk = chunk_by_id.get(chunk_id)
        if chunk is not None:
            similarity = math.fsum(
                query_value * chunk_value
                for query_value, chunk_value in zip(query_embedding, embedding)
            )
            scored.append((similarity, chunk))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [chunk for _, chunk in scored[:RETRIEVAL_CANDIDATE_LIMIT]]

def retrieve_hybrid_chunks(
    question: str,
    chunks: list[DocumentChunk],
    db: Session,
    document_id: UUID,
    owner_id: UUID,
    limit: int = 5,
) -> list[DocumentChunk]:
    has_embeddings = db.scalar(
        select(DocumentChunk.id)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            Document.id == document_id,
            Document.owner_id == owner_id,
            DocumentChunk.document_id == document_id,
            DocumentChunk.embedding.is_not(None),
        )
        .limit(1)
    )
    if has_embeddings is None:
        return retrieve_chunks(question, chunks, limit)
    try:
        query_embedding = embed_texts([question], "RETRIEVAL_QUERY")[0]
    except Exception as exc:
        logger.warning("Query embedding failed; using lexical retrieval: %s", exc)
        return retrieve_chunks(question, chunks, limit)
    vector_candidates = _vector_candidates(query_embedding, chunks, db, document_id, owner_id)
    lexical_candidates = retrieve_chunks(question, chunks, RETRIEVAL_CANDIDATE_LIMIT)
    return reciprocal_rank_fusion(vector_candidates, lexical_candidates, limit)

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
