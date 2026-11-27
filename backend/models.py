from typing import Literal, Optional
from pydantic import BaseModel, Field


# --- Auth ---
class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    email: str
    name: str
    password: str


class UserResponse(BaseModel):
    id: int
    email: str
    name: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# --- Documents ---
class DocumentResponse(BaseModel):
    id: int
    filename: str
    doc_type: str
    page_count: int
    chunk_count: int
    uploaded_at: str


# --- Topics & Syllabus Mapping ---
class ExtractedTopicSchema(BaseModel):
    name: str = Field(..., description="Main syllabus topic title")
    subtopics: list[str] = Field(default_factory=list, description="List of subtopics")


class SyllabusExtractionSchema(BaseModel):
    topics: list[ExtractedTopicSchema] = Field(default_factory=list)


class PastQuestionsExtractionSchema(BaseModel):
    questions: list[str] = Field(default_factory=list)


class TopicResponse(BaseModel):
    id: int
    name: str
    subtopics: list[str]
    past_paper_frequency: int
    exam_weightage: float
    diagnostic_reason: str = ""


# --- Quiz Generation & Evaluation ---
class QuizQuestion(BaseModel):
    id: str
    question_type: Literal["mcq", "short_answer"] = "mcq"
    question: str
    options: list[str] = Field(default_factory=list)
    correct_answer: str
    explanation: str
    citation: str
    source_excerpt: str = ""


class GeneratedQuizSchema(BaseModel):
    questions: list[QuizQuestion]


class QuizSubmissionItem(BaseModel):
    question_id: str
    question: str
    question_type: Literal["mcq", "short_answer"] = "mcq"
    options: list[str] = Field(default_factory=list)
    correct_answer: str
    student_answer: str
    citation: str
    source_excerpt: str = ""
    explanation: str = ""


class QuizSubmitRequest(BaseModel):
    topic_id: int
    answers: list[QuizSubmissionItem]


class EvaluatedAnswer(BaseModel):
    question_id: str
    question: str
    student_answer: str
    correct_answer: str
    is_correct: bool
    score: float
    feedback: str
    citation: str


class QuizSubmitResponse(BaseModel):
    attempt_id: int
    topic_id: int
    topic_name: str
    attempt_number: int
    total_questions: int
    correct_answers: int
    accuracy_pct: float
    evaluations: list[EvaluatedAnswer]


# --- Gap Report ---
class GapTopicItem(BaseModel):
    topic_id: int
    topic_name: str
    subtopics: list[str]
    past_paper_frequency: int
    exam_weightage: float
    attempts_count: int
    correct_answers: int
    total_questions: int
    accuracy_pct: float
    status: Literal["Weak", "Medium", "Strong"]
    badge_color: Literal["red", "yellow", "green"]
    priority_score: float
    diagnostic_reason: str


class GapReportResponse(BaseModel):
    overall_accuracy_pct: float
    weak_count: int
    medium_count: int
    strong_count: int
    topics: list[GapTopicItem]


# --- Revision Plan ---
class RevisionPlanRequest(BaseModel):
    days_left: int = Field(..., ge=1, le=90)
    hours_per_day: float = Field(..., ge=0.5, le=16.0)


class RevisionSessionItem(BaseModel):
    topic_name: str
    priority: str
    hours: float
    focus_areas: list[str]
    action_items: list[str]


class RevisionDayPlan(BaseModel):
    day: int
    title: str
    total_hours: float
    sessions: list[RevisionSessionItem]


class RevisionPlanResponse(BaseModel):
    id: int
    days_left: int
    hours_per_day: float
    summary: str
    schedule: list[RevisionDayPlan]
    created_at: str


# --- Grounded Tutor Chat ---
class TopicChatRequest(BaseModel):
    topic_id: int
    question: str
    history: list[dict[str, str]] = Field(default_factory=list)


class CitationBlock(BaseModel):
    citation: str
    excerpt: str


class TopicChatResponse(BaseModel):
    answer: str
    grounded: bool
    citations: list[CitationBlock]
