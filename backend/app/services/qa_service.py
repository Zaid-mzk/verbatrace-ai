import os
import re
from collections import Counter
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from ..models import DocumentChunk
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
STOPWORDS = {"the", "a", "an", "is", "are", "was", "were", "what", "which", "who", "when", "where", "why", "how", "in", "on", "of", "to", "for", "and", "or", "this", "that", "it", "me", "tell", "about", "document", "pdf"}
def retrieve_chunks(question: str, chunks: list[DocumentChunk], limit: int = 5) -> list[DocumentChunk]:
    terms = [t for t in re.findall(r"[a-z0-9]+", question.lower()) if t not in STOPWORDS and len(t) > 2]
    if not terms:
        return chunks[:limit]
    scored = []
    for chunk in chunks:
        counts = Counter(re.findall(r"[a-z0-9]+", chunk.content.lower()))
        score = sum(counts[t] for t in terms)
        if score:
            scored.append((score, chunk))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [chunk for _, chunk in scored[:limit]]
def answer_question(question: str, chunks: list[DocumentChunk]) -> str:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing. Set it in backend/.env.")
    context = "\n\n".join(f"[Page {c.page_number}]\n{c.content}" for c in chunks)
    prompt = (
        "Answer using only the document excerpts below. "
        "If the answer is not in the excerpts, say: I could not find that in this document. "
        "Cite every factual claim with [Page X]. Do not invent information.\n\n"
        f"Excerpts:\n{context}\n\nQuestion: {question}"
    )
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        contents=prompt,
    )
    return (response.text or "").strip()
