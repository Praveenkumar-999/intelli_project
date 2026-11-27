import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from backend.auth import create_access_token, get_current_user, hash_password, verify_password
from backend.config import settings
from backend.database import Document, QuizAttempt, RevisionPlan, SessionLocal, Topic, User, get_db, init_db
from backend.diagnostic import compute_gap_report, evaluate_and_save_attempt
from backend.ingestion import (
    delete_document_chunks,
    extract_chunks_with_metadata,
    index_document_chunks,
)
from backend.llm_client import llm_client
from backend.models import (
    AuthResponse,
    CitationBlock,
    DocumentResponse,
    GapReportResponse,
    LoginRequest,
    QuizQuestion,
    QuizSubmitRequest,
    QuizSubmitResponse,
    RegisterRequest,
    RevisionDayPlan,
    RevisionPlanRequest,
    RevisionPlanResponse,
    TopicChatRequest,
    TopicChatResponse,
    TopicResponse,
    UserResponse,
)
from backend.rag_engine import (
    extract_past_paper_questions,
    extract_syllabus_topics,
    generate_adaptive_revision_plan,
    generate_grounded_chat_answer,
    generate_grounded_quiz,
    match_question_to_topic,
    retrieve_all_by_doc_type,
    retrieve_topic_context,
)
from backend.seed_demo import seed_demo_data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_demo_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Intellina Diagnostic Study Assistant API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "llm_mode": "gemini" if llm_client.is_live else "deterministic_fallback",
        "model": settings.GEMINI_MODEL if llm_client.is_live else "local-grounded-fallback",
    }


# ==============================================================================
# AUTHENTICATION
# ==============================================================================

@app.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    token = create_access_token(user.id, user.email)
    return AuthResponse(
        access_token=token,
        user=UserResponse(id=user.id, email=user.email, name=user.name),
    )


@app.post("/api/auth/register", response_model=AuthResponse)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")

    user = User(email=email, name=payload.name.strip() or "Student", password_hash=hash_password(payload.password))
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.email)
    return AuthResponse(
        access_token=token,
        user=UserResponse(id=user.id, email=user.email, name=user.name),
    )


@app.get("/api/auth/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return UserResponse(id=current_user.id, email=current_user.email, name=current_user.name)


# ==============================================================================
# DOCUMENT INGESTION & CHUNKING
# ==============================================================================

@app.post("/api/documents/upload", response_model=DocumentResponse)
async def upload_document(
    file: Annotated[UploadFile, File(...)],
    doc_type: Annotated[str, Form(...)],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_types = {"syllabus", "notes", "past_paper"}
    normalized_type = doc_type.strip().lower()
    if normalized_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid doc_type '{doc_type}'. Must be one of: syllabus, notes, past_paper",
        )

    filename = Path(file.filename or "document.txt").name
    ext = Path(filename).suffix.lower()
    if ext not in {".pdf", ".txt"}:
        raise HTTPException(status_code=400, detail="Only .pdf and .txt files are supported")

    user_dir = Path(settings.UPLOAD_DIR) / f"user_{current_user.id}"
    user_dir.mkdir(parents=True, exist_ok=True)
    dest_path = user_dir / filename

    content_bytes = await file.read()
    dest_path.write_bytes(content_bytes)

    chunks, page_count = extract_chunks_with_metadata(str(dest_path), filename, normalized_type, current_user.id)

    doc_rec = Document(
        user_id=current_user.id,
        filename=filename,
        doc_type=normalized_type,
        file_path=str(dest_path),
        page_count=page_count,
        chunk_count=len(chunks),
    )
    db.add(doc_rec)
    db.commit()
    db.refresh(doc_rec)

    index_document_chunks(current_user.id, doc_rec.id, chunks)

    return DocumentResponse(
        id=doc_rec.id,
        filename=doc_rec.filename,
        doc_type=doc_rec.doc_type,
        page_count=doc_rec.page_count,
        chunk_count=doc_rec.chunk_count,
        uploaded_at=doc_rec.uploaded_at.isoformat(),
    )


@app.get("/api/documents", response_model=list[DocumentResponse])
def list_documents(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    docs = (
        db.query(Document)
        .filter(Document.user_id == current_user.id)
        .order_by(Document.uploaded_at.desc())
        .all()
    )
    return [
        DocumentResponse(
            id=d.id,
            filename=d.filename,
            doc_type=d.doc_type,
            page_count=d.page_count,
            chunk_count=d.chunk_count,
            uploaded_at=d.uploaded_at.isoformat(),
        )
        for d in docs
    ]


@app.delete("/api/documents/{doc_id}")
def delete_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id, Document.user_id == current_user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    delete_document_chunks(current_user.id, doc.filename)
    file_p = Path(doc.file_path)
    if file_p.exists():
        file_p.unlink(missing_ok=True)
    db.delete(doc)
    db.commit()
    return {"deleted": True, "id": doc_id}


# ==============================================================================
# SYLLABUS TOPIC MAPPING & EXAM WEIGHTAGE
# ==============================================================================

@app.post("/api/topics/map", response_model=list[TopicResponse])
def map_syllabus_topics(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    syllabus_blocks = retrieve_all_by_doc_type(current_user.id, "syllabus")
    if not syllabus_blocks:
        raise HTTPException(
            status_code=400,
            detail="No Syllabus documents found. Please upload a syllabus (.pdf or .txt) first.",
        )

    extracted_topics = extract_syllabus_topics(syllabus_blocks)
    if not extracted_topics:
        raise HTTPException(status_code=422, detail="Could not extract topics from the uploaded syllabus.")

    # Match Past Paper questions to syllabus topics
    past_blocks = retrieve_all_by_doc_type(current_user.id, "past_paper")
    past_questions = extract_past_paper_questions(past_blocks)

    topic_dicts = [{"name": t.name, "subtopics": t.subtopics} for t in extracted_topics]
    freq_map: dict[str, int] = {t.name: 0 for t in extracted_topics}
    for q in past_questions:
        matched = match_question_to_topic(q, topic_dicts)
        if matched and matched in freq_map:
            freq_map[matched] += 1

    # Replace existing topics for user (keep clean map)
    db.query(Topic).filter(Topic.user_id == current_user.id).delete()
    db.commit()

    saved_topics: list[Topic] = []
    for t in extracted_topics:
        freq = freq_map.get(t.name, 0)
        topic_row = Topic(
            user_id=current_user.id,
            name=t.name,
            subtopics_json=json.dumps(t.subtopics),
            past_paper_frequency=freq,
            exam_weightage=round(1.0 + freq * 0.25, 2),
        )
        db.add(topic_row)
        saved_topics.append(topic_row)

    db.commit()
    for row in saved_topics:
        db.refresh(row)

    return [
        TopicResponse(
            id=r.id,
            name=r.name,
            subtopics=json.loads(r.subtopics_json or "[]"),
            past_paper_frequency=r.past_paper_frequency,
            exam_weightage=r.exam_weightage,
            diagnostic_reason=r.diagnostic_reason or "",
        )
        for r in saved_topics
    ]


@app.get("/api/topics", response_model=list[TopicResponse])
def list_topics(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Topic).filter(Topic.user_id == current_user.id).order_by(Topic.id.asc()).all()
    return [
        TopicResponse(
            id=r.id,
            name=r.name,
            subtopics=json.loads(r.subtopics_json or "[]"),
            past_paper_frequency=r.past_paper_frequency,
            exam_weightage=r.exam_weightage,
            diagnostic_reason=r.diagnostic_reason or "",
        )
        for r in rows
    ]


# ==============================================================================
# DIAGNOSTIC QUIZ & EVALUATION
# ==============================================================================

@app.post("/api/quiz/generate/{topic_id}", response_model=list[QuizQuestion])
def generate_quiz_for_topic(
    topic_id: int,
    num_questions: int = 3,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    topic = db.query(Topic).filter(Topic.id == topic_id, Topic.user_id == current_user.id).first()
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found")

    # Stage A: Deterministic Retrieval from Study Material ("notes")
    subtopics = json.loads(topic.subtopics_json or "[]")
    query_str = f"{topic.name} {' '.join(subtopics[:3])}"
    retrieved_blocks = retrieve_topic_context(current_user.id, query_str, top_k=4, doc_type="notes")

    if not retrieved_blocks:
        raise HTTPException(
            status_code=400,
            detail="No Study Material ('notes') found in your vector store. Please upload notes or textbook chapters first.",
        )

    # Stage B: Grounded Generation
    return generate_grounded_quiz(topic.name, retrieved_blocks, num_questions=num_questions)


@app.post("/api/quiz/submit", response_model=QuizSubmitResponse)
def submit_quiz(
    payload: QuizSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    topic = db.query(Topic).filter(Topic.id == payload.topic_id, Topic.user_id == current_user.id).first()
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found")

    attempt, evaluations = evaluate_and_save_attempt(db, current_user.id, topic, payload)
    return QuizSubmitResponse(
        attempt_id=attempt.id,
        topic_id=topic.id,
        topic_name=topic.name,
        attempt_number=attempt.attempt_number,
        total_questions=attempt.total_questions,
        correct_answers=attempt.correct_answers,
        accuracy_pct=attempt.accuracy_pct,
        evaluations=evaluations,
    )


@app.get("/api/quiz/history")
def get_quiz_history(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == current_user.id)
        .order_by(QuizAttempt.created_at.asc())
        .all()
    )
    topics_by_id = {
        t.id: t.name
        for t in db.query(Topic).filter(Topic.user_id == current_user.id).all()
    }
    return [
        {
            "id": a.id,
            "topic_id": a.topic_id,
            "topic_name": topics_by_id.get(a.topic_id, f"Topic {a.topic_id}"),
            "attempt_number": a.attempt_number,
            "total_questions": a.total_questions,
            "correct_answers": a.correct_answers,
            "accuracy_pct": a.accuracy_pct,
            "created_at": a.created_at.isoformat(),
        }
        for a in attempts
    ]


# ==============================================================================
# GAP REPORT (CORE OUTPUT)
# ==============================================================================

@app.get("/api/gap-report", response_model=GapReportResponse)
def get_gap_report(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return compute_gap_report(db, current_user.id)


# ==============================================================================
# ADAPTIVE REVISION PLAN
# ==============================================================================

@app.post("/api/revision-plan", response_model=RevisionPlanResponse)
def create_revision_plan(
    payload: RevisionPlanRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    gap_report = compute_gap_report(db, current_user.id)
    prioritized = [t.model_dump() for t in gap_report.topics]

    summary, schedule = generate_adaptive_revision_plan(
        days_left=payload.days_left,
        hours_per_day=payload.hours_per_day,
        prioritized_topics=prioritized,
    )

    plan_row = RevisionPlan(
        user_id=current_user.id,
        days_left=payload.days_left,
        hours_per_day=payload.hours_per_day,
        summary=summary,
        schedule_json=json.dumps([d.model_dump() for d in schedule]),
    )
    db.add(plan_row)
    db.commit()
    db.refresh(plan_row)

    return RevisionPlanResponse(
        id=plan_row.id,
        days_left=plan_row.days_left,
        hours_per_day=plan_row.hours_per_day,
        summary=plan_row.summary,
        schedule=schedule,
        created_at=plan_row.created_at.isoformat(),
    )


@app.get("/api/revision-plan/latest", response_model=RevisionPlanResponse | None)
def get_latest_revision_plan(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    plan_row = (
        db.query(RevisionPlan)
        .filter(RevisionPlan.user_id == current_user.id)
        .order_by(RevisionPlan.created_at.desc())
        .first()
    )
    if not plan_row:
        return None
    raw_schedule = json.loads(plan_row.schedule_json or "[]")
    schedule = [RevisionDayPlan.model_validate(d) for d in raw_schedule]
    return RevisionPlanResponse(
        id=plan_row.id,
        days_left=plan_row.days_left,
        hours_per_day=plan_row.hours_per_day,
        summary=plan_row.summary,
        schedule=schedule,
        created_at=plan_row.created_at.isoformat(),
    )


# ==============================================================================
# GROUNDED TUTOR CHAT ("Explain this topic")
# ==============================================================================

@app.post("/api/chat/explain", response_model=TopicChatResponse)
def explain_topic_chat(
    payload: TopicChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    topic = db.query(Topic).filter(Topic.id == payload.topic_id, Topic.user_id == current_user.id).first()
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found")

    # Stage A: Retrieve strictly from user's Study Material ("notes")
    query_str = f"{topic.name}: {payload.question}"
    retrieved_blocks = retrieve_topic_context(current_user.id, query_str, top_k=4, doc_type="notes")

    # Stage B: Grounded answer generation
    answer, grounded = generate_grounded_chat_answer(topic.name, payload.question, retrieved_blocks)
    citations = [
        CitationBlock(citation=b["citation"], excerpt=b["content"][:220])
        for b in retrieved_blocks[:3]
    ]
    return TopicChatResponse(answer=answer, grounded=grounded, citations=citations)
