import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Document, DocumentChunk, User
from ..schemas import AskRequest, AskResponse, DocumentResponse, SourceResponse
from ..services.chunk_service import chunk_pages
from ..services.pdf_service import InvalidPdfError, extract_pages
from ..services.qa_service import answer_question, retrieve_chunks
from .auth_routes import get_current_user
router = APIRouter(prefix="/api/documents", tags=["documents"])
UPLOAD_ROOT = Path(__file__).resolve().parents[2] / "uploads"
MAX_FILE_SIZE = 10 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024
@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filename = file.filename or ""
    if not filename.lower().endswith(".pdf") or file.content_type != "application/pdf":
        raise HTTPException(status_code=400, detail="Only PDF files are allowed.")
    document_id = uuid.uuid4()
    stored_filename = f"{document_id}.pdf"
    user_dir = UPLOAD_ROOT / str(user.id)
    user_dir.mkdir(parents=True, exist_ok=True)
    destination = user_dir / stored_filename
    size = 0
    first_chunk = True
    try:
        with destination.open("wb") as output:
            while chunk := await file.read(CHUNK_SIZE):
                if first_chunk and not chunk.startswith(b"%PDF"):
                    raise HTTPException(status_code=400, detail="File is not a valid PDF.")
                first_chunk = False
                size += len(chunk)
                if size > MAX_FILE_SIZE:
                    raise HTTPException(status_code=413, detail="PDF must be 10 MB or smaller.")
                output.write(chunk)
    except HTTPException:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
    if size == 0:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded PDF is empty.")
    try:
        pages = extract_pages(destination)
    except InvalidPdfError as exc:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    document = Document(
        id=document_id,
        owner_id=user.id,
        original_filename=Path(filename).name[:255],
        stored_filename=stored_filename,
        content_type="application/pdf",
        file_size_bytes=size,
        page_count=len(pages),
        status="processed" if chunk_pages(pages) else "no_text",
    )
    db.add(document)
    db.add_all([
        DocumentChunk(document_id=document.id, chunk_index=i, page_number=page, content=text)
        for i, (page, text) in enumerate(chunk_pages(pages))
    ])
    db.commit()
    db.refresh(document)
    return document
@router.get("", response_model=list[DocumentResponse])
def list_documents(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(Document)
        .where(Document.owner_id == user.id)
        .order_by(Document.created_at.desc())
    ).all()

@router.post("/{document_id}/ask", response_model=AskResponse)
def ask_document(
    document_id: uuid.UUID,
    payload: AskRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document = db.scalar(
        select(Document).where(Document.id == document_id, Document.owner_id == user.id)
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    if not document.chunks:
        raise HTTPException(status_code=400, detail="This document has no extracted text.")
    selected = retrieve_chunks(payload.question, document.chunks)
    if not selected:
        return AskResponse(answer="I could not find that in this document.", sources=[])
    try:
        answer = answer_question(payload.question, selected)
    except Exception as exc:
        raise HTTPException(status_code=502, detail="AI service failed. Try again.") from exc
    return AskResponse(
        answer=answer,
        sources=[
            SourceResponse(page_number=c.page_number, chunk_index=c.chunk_index, excerpt=c.content[:300])
            for c in selected
        ],
    )
