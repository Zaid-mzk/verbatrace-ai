def chunk_pages(pages: list[str], chunk_size: int = 1000, overlap: int = 150) -> list[tuple[int, str]]:
    chunks: list[tuple[int, str]] = []
    step = chunk_size - overlap
    for page_index, text in enumerate(pages, start=1):
        text = " ".join(text.split())
        if not text:
            continue
        for start in range(0, len(text), step):
            piece = text[start:start + chunk_size].strip()
            if piece:
                chunks.append((page_index, piece))
            if start + chunk_size >= len(text):
                break
    return chunks
