import uuid
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import ChatMessage, Document, DocumentChunk, User
from ..schemas import AskRequest, AskResponse, ChatMessageResponse, DocumentResponse, SourceResponse
from ..services.chunk_service import chunk_pages
from ..services.embeddings import embed_texts
from ..services.pdf_service import InvalidPdfError, extract_pages
from ..services.qa_service import NOT_FOUND_ANSWER, answer_metadata_question, answer_question, filter_answer_sources, retrieve_hybrid_chunks, source_snippet
from .auth_routes import get_current_user
router = APIRouter(prefix="/api/documents", tags=["documents"])
logger = logging.getLogger(__name__)
UPLOAD_ROOT = Path(__file__).resolve().parents[2] / "uploads"
MAX_FILE_SIZE = 4 * 1024 * 1024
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
    try:
        file_data = await file.read(MAX_FILE_SIZE + 1)
    finally:
        await file.close()
    if len(file_data) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="PDF must be under 4 MB.")
    if not file_data:
        raise HTTPException(status_code=400, detail="Uploaded PDF is empty.")
    if not file_data.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="File is not a valid PDF.")
    try:
        pages = extract_pages(file_data)
    except InvalidPdfError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    chunks = chunk_pages(pages)
    embeddings: list[list[float] | None] = [None] * len(chunks)
    if chunks:
        try:
            embedded_chunks = embed_texts(
                [text for _, text in chunks],
                "RETRIEVAL_DOCUMENT",
            )
            if len(embedded_chunks) != len(chunks):
                raise RuntimeError("Gemini returned an unexpected number of chunk embeddings.")
            for index, embedding in enumerate(embedded_chunks):
                embeddings[index] = embedding
        except Exception as exc:
            embeddings = [None] * len(chunks)
            logger.warning(
                "Document chunk embedding failed; upload will continue with lexical retrieval: %s",
                exc,
            )
    document = Document(
        id=document_id,
        owner_id=user.id,
        original_filename=Path(filename).name[:255],
        stored_filename=stored_filename,
        content_type="application/pdf",
        file_size_bytes=len(file_data),
        page_count=len(pages),
        status="processed" if chunks else "no_text",
        file_data=file_data,
    )
    db.add(document)
    db.add_all([
        DocumentChunk(
            document_id=document.id,
            chunk_index=i,
            page_number=page,
            content=text,
            embedding=embeddings[i],
        )
        for i, (page, text) in enumerate(chunks)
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

@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_document(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document = db.scalar(
        select(Document).where(Document.id == document_id, Document.owner_id == user.id)
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    db.delete(document)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{document_id}/file", response_class=Response)
def get_document_file(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document = db.scalar(
        select(Document).where(Document.id == document_id, Document.owner_id == user.id)
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    if document.file_data is not None:
        encoded_filename = quote(document.original_filename, safe="")
        fallback_filename = document.original_filename.encode("ascii", "replace").decode("ascii")
        fallback_filename = fallback_filename.replace("\\", "_").replace('"', "_").replace("\r", "_").replace("\n", "_")
        return Response(
            content=document.file_data,
            media_type="application/pdf",
            headers={
                "Content-Disposition": (
                    f'inline; filename="{fallback_filename}"; '
                    f"filename*=UTF-8''{encoded_filename}"
                )
            },
        )
    file_path = UPLOAD_ROOT / str(user.id) / document.stored_filename
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Document file not found.")
    return FileResponse(
        file_path,
        media_type="application/pdf",
        filename=document.original_filename,
        content_disposition_type="inline",
    )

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
    metadata_answer = answer_metadata_question(payload.question, document)
    if metadata_answer is not None:
        answer = metadata_answer
        sources = []
    else:
        if not document.chunks:
            raise HTTPException(status_code=400, detail="This document has no extracted text.")
        selected = retrieve_hybrid_chunks(
            payload.question,
            document.chunks,
            db,
            document.id,
            user.id,
        )
        if not selected:
            answer = NOT_FOUND_ANSWER
            sources = []
        else:
            try:
                answer = answer_question(payload.question, selected)
            except Exception as exc:
                raise HTTPException(status_code=502, detail="AI service failed. Try again.") from exc
            sources = [
                SourceResponse(page_number=c.page_number, chunk_index=c.chunk_index, excerpt=source_snippet(payload.question, answer, c))
                for c in filter_answer_sources(payload.question, answer, selected)
            ]
    if answer.strip().casefold().startswith(NOT_FOUND_ANSWER.casefold()):
        sources = []
    created_at = datetime.now(timezone.utc)
    db.add_all([
        ChatMessage(
            document_id=document.id,
            user_id=user.id,
            role="user",
            content=payload.question,
            created_at=created_at,
        ),
        ChatMessage(
            document_id=document.id,
            user_id=user.id,
            role="assistant",
            content=answer,
            sources=[source.model_dump(mode="json") for source in sources],
            created_at=created_at + timedelta(microseconds=1),
        ),
    ])
    db.commit()
    return AskResponse(
        answer=answer,
        sources=sources,
    )

@router.get("/{document_id}/messages", response_model=list[ChatMessageResponse])
def list_document_messages(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document = db.scalar(
        select(Document).where(Document.id == document_id, Document.owner_id == user.id)
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return db.scalars(
        select(ChatMessage)
        .where(ChatMessage.document_id == document_id)
        .order_by(ChatMessage.created_at.asc())
    ).all()
