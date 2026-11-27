import json
import re
from typing import Any

from backend.ingestion import get_user_collection
from backend.llm_client import llm_client
from backend.models import (
    ExtractedTopicSchema,
    GeneratedQuizSchema,
    PastQuestionsExtractionSchema,
    QuizQuestion,
    RevisionDayPlan,
    RevisionSessionItem,
    SyllabusExtractionSchema,
)


# ==============================================================================
# STAGE A: DETERMINISTIC RETRIEVAL (ChromaDB only, zero LLM generation)
# ==============================================================================

def retrieve_all_by_doc_type(user_id: int, doc_type: str) -> list[dict[str, Any]]:
    """Retrieve all chunks tagged with a specific doc_type for the user."""
    collection = get_user_collection(user_id)
    results = collection.get(where={"doc_type": doc_type})
    docs = results.get("documents") or []
    metas = results.get("metadatas") or []

    blocks = []
    for doc, meta in zip(docs, metas):
        blocks.append(
            {
                "content": doc,
                "filename": meta.get("filename", "Unknown"),
                "page": meta.get("page", 1),
                "section_heading": meta.get("section_heading", "General"),
                "citation": f"{meta.get('filename', 'Unknown')}, Page {meta.get('page', 1)}",
            }
        )
    return blocks


def retrieve_topic_context(
    user_id: int,
    query_text: str,
    top_k: int = 4,
    doc_type: str = "notes",
) -> list[dict[str, Any]]:
    """
    STAGE A — Retrieval:
    Query ChromaDB using the topic/question vector, filtering strictly by doc_type
    inside the user-specific collection. Returns top_k chunks with exact citations.
    """
    collection = get_user_collection(user_id)
    try:
        count = collection.count()
        if count == 0:
            return []
        results = collection.query(
            query_texts=[query_text],
            n_results=min(top_k, count),
            where={"doc_type": doc_type},
        )
    except Exception:
        return []

    docs = (results.get("documents") or [[]])[0]
    metas = (results.get("metadatas") or [[]])[0]
    distances = (results.get("distances") or [[]])[0]

    retrieved_blocks: list[dict[str, Any]] = []
    for idx, (doc, meta) in enumerate(zip(docs, metas)):
        dist = distances[idx] if idx < len(distances) else 1.0
        retrieved_blocks.append(
            {
                "content": doc,
                "filename": meta.get("filename", "Unknown"),
                "page": meta.get("page", 1),
                "section_heading": meta.get("section_heading", "General"),
                "citation": f"{meta.get('filename', 'Unknown')}, Page {meta.get('page', 1)}",
                "similarity": round(max(0.0, 1.0 - float(dist)), 3),
            }
        )
    return retrieved_blocks


def match_question_to_topic(
    question_text: str,
    topics: list[dict[str, Any]],
) -> str | None:
    """
    Match a past paper question to the closest syllabus topic using
    keyword + semantic token overlap (or vector similarity).
    """
    if not topics:
        return None

    q_tokens = set(re.findall(r"[a-z0-9]{3,}", question_text.lower()))
    best_topic = None
    best_score = -1.0

    for t in topics:
        topic_text = f"{t['name']} {' '.join(t.get('subtopics', []))}".lower()
        t_tokens = set(re.findall(r"[a-z0-9]{3,}", topic_text))
        if not t_tokens:
            continue
        overlap = len(q_tokens & t_tokens)
        # Boost exact topic name substring match
        if t["name"].lower() in question_text.lower():
            overlap += 5
        score = overlap / (len(t_tokens) ** 0.5)
        if score > best_score:
            best_score = score
            best_topic = t["name"]

    return best_topic if best_score > 0 else topics[0]["name"]


# ==============================================================================
# STAGE B: GROUNDED GENERATION (Uses strictly the output of Stage A)
# ==============================================================================

def extract_syllabus_topics(syllabus_blocks: list[dict[str, Any]]) -> list[ExtractedTopicSchema]:
    """Extract hierarchical Topics & Subtopics from Syllabus chunks."""
    if not syllabus_blocks:
        return []

    combined_text = "\n\n".join(
        [f"[{b['citation']}]\n{b['content']}" for b in syllabus_blocks]
    )

    prompt = f"""
    Extract a clean, structured syllabus tree of main Topics and their Subtopics from the syllabus text below.
    Group related concepts logically. Return concise topic names (2-6 words each) and 2-5 subtopics per topic.

    Syllabus Content:
    {combined_text[:12000]}
    """
    structured = llm_client.generate_structured(
        prompt,
        SyllabusExtractionSchema,
        system_instruction="You are an academic curriculum parser. Return valid JSON matching the schema.",
    )
    if structured and structured.topics:
        return structured.topics

    # Deterministic fallback parser when Gemini API key is not configured
    return _fallback_parse_syllabus(combined_text)


def _fallback_parse_syllabus(text: str) -> list[ExtractedTopicSchema]:
    topics: list[ExtractedTopicSchema] = []
    current_topic: ExtractedTopicSchema | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("["):
            continue
        # Topic line pattern: "1. Thermodynamics", "Unit 1: ...", "Topic 2 - ..."
        topic_match = re.match(
            r"^(?:Unit\s*\d+[:.\-\s]+|Topic\s*\d+[:.\-\s]+|Module\s*\d+[:.\-\s]+|\d+\.\s+)(.+)$",
            line,
            re.IGNORECASE,
        )
        if topic_match:
            if current_topic:
                topics.append(current_topic)
            title = topic_match.group(1).strip().rstrip(":")
            current_topic = ExtractedTopicSchema(name=title, subtopics=[])
        elif line.startswith(("-", "*", "•")) and current_topic is not None:
            sub = line.lstrip("-*• ").strip()
            if sub:
                current_topic.subtopics.append(sub)
        elif ":" in line and len(line) < 90 and not current_topic:
            name_part, rest = line.split(":", 1)
            subs = [s.strip() for s in rest.split(",") if s.strip()]
            topics.append(ExtractedTopicSchema(name=name_part.strip(), subtopics=subs))

    if current_topic:
        topics.append(current_topic)

    return topics


def extract_past_paper_questions(past_paper_blocks: list[dict[str, Any]]) -> list[str]:
    """Extract individual exam questions from Past Papers chunks."""
    if not past_paper_blocks:
        return []

    combined_text = "\n\n".join([b["content"] for b in past_paper_blocks])
    prompt = f"""
    Extract every individual exam question from the past exam paper text below.
    Return a JSON list of clean question strings.

    Past Paper Content:
    {combined_text[:12000]}
    """
    structured = llm_client.generate_structured(
        prompt,
        PastQuestionsExtractionSchema,
        system_instruction="You are an exam paper parser. Extract individual questions accurately.",
    )
    if structured and structured.questions:
        return structured.questions

    # Deterministic fallback parser
    questions: list[str] = []
    for line in combined_text.splitlines():
        clean = line.strip()
        if re.match(r"^(Q\d+|Question\s*\d+|\d+\))\s*[:.\-]?\s+.+", clean, re.IGNORECASE) or (
            clean.endswith("?") and len(clean) > 20
        ):
            questions.append(clean)
    return questions


def generate_grounded_quiz(
    topic_name: str,
    retrieved_blocks: list[dict[str, Any]],
    num_questions: int = 3,
) -> list[QuizQuestion]:
    """
    STAGE B — Grounded Quiz Generation:
    Passes ONLY the retrieved Stage A chunks to the LLM with strict citation rules.
    """
    if not retrieved_blocks:
        return []

    context_str = "\n\n".join(
        [f"[Source: {b['citation']} | Section: {b['section_heading']}]\n{b['content']}" for b in retrieved_blocks]
    )

    prompt = f"""
    You are a strict diagnostic exam generator. Create {num_questions} diagnostic questions on "{topic_name}".
    Include 2 multiple-choice questions ("mcq") with 4 options each, and 1 short-answer question ("short_answer") with empty options [].

    STRICT GROUNDING RULES:
    1. Use ONLY the Context provided below. Do NOT use outside knowledge.
    2. Every question MUST include the exact `citation` string from the [Source: ...] header (e.g. "{retrieved_blocks[0]['citation']}").
    3. Include a brief `source_excerpt` copied from the context that proves the answer.
    4. Provide a clear `explanation` citing the exact source.
    5. For MCQs, `correct_answer` must exactly match one of the strings in `options`.

    Context:
    {context_str}
    """
    structured = llm_client.generate_structured(
        prompt,
        GeneratedQuizSchema,
        system_instruction="You are a grounded diagnostic study doctor. Never hallucinate outside the provided context.",
    )
    if structured and structured.questions:
        return structured.questions

    # Deterministic grounded fallback when Gemini key is absent
    return _fallback_generate_quiz(topic_name, retrieved_blocks, num_questions)


def _fallback_generate_quiz(
    topic_name: str,
    retrieved_blocks: list[dict[str, Any]],
    num_questions: int = 3,
) -> list[QuizQuestion]:
    questions: list[QuizQuestion] = []
    sentences: list[tuple[str, str]] = []
    for block in retrieved_blocks:
        for s in re.split(r"(?<=[.!?])\s+", block["content"]):
            s_clean = s.strip()
            if len(s_clean) > 45:
                sentences.append((s_clean, block["citation"]))

    if not sentences:
        sentences = [(retrieved_blocks[0]["content"][:180], retrieved_blocks[0]["citation"])]

    for idx in range(min(num_questions, max(len(sentences), 1))):
        stmt, citation = sentences[idx % len(sentences)]
        words = [w.strip(".,;:()[]\"'") for w in stmt.split() if len(w.strip(".,;:()[]\"'")) > 5]
        keyword = words[-1] if words else topic_name

        if idx < num_questions - 1:
            masked = stmt.replace(keyword, "________", 1) if keyword in stmt else f"Which concept best completes this statement from {topic_name}: {stmt[:110]}..."
            distractors = ["Entropy Inversion", "Static Equilibrium", "Linear Approximation", "Thermal Drift"]
            opts = [keyword] + [d for d in distractors if d.lower() != keyword.lower()][:3]
            # Deterministic rotation so correct answer isn't always index 0
            shift = idx % len(opts)
            opts = opts[shift:] + opts[:shift]
            questions.append(
                QuizQuestion(
                    id=f"q_{idx + 1}",
                    question_type="mcq",
                    question=f"Based on your study material, complete the following: \"{masked}\"",
                    options=opts,
                    correct_answer=keyword,
                    explanation=f"According to {citation}: \"{stmt}\"",
                    citation=citation,
                    source_excerpt=stmt,
                )
            )
        else:
            questions.append(
                QuizQuestion(
                    id=f"q_{idx + 1}",
                    question_type="short_answer",
                    question=f"Briefly explain the key principle of {topic_name} described in {citation} (mention '{keyword}').",
                    options=[],
                    correct_answer=stmt,
                    explanation=f"Your notes ({citation}) state: \"{stmt}\"",
                    citation=citation,
                    source_excerpt=stmt,
                )
            )
    return questions


def evaluate_short_answer(
    question: str,
    expected_answer: str,
    student_answer: str,
    citation: str,
    source_excerpt: str,
) -> tuple[bool, float, str]:
    """Evaluate a short-answer response strictly against the retrieved source chunk."""
    if not student_answer.strip():
        return False, 0.0, f"No answer provided. Reference ({citation}): {source_excerpt or expected_answer}"

    prompt = f"""
    Grade the student's short answer strictly against the provided Reference Context.
    Question: {question}
    Expected Answer: {expected_answer}
    Reference Context ({citation}): {source_excerpt}
    Student Answer: {student_answer}

    Return JSON with:
    - is_correct (boolean, true if student demonstrates core understanding >= 60%)
    - score (float between 0.0 and 1.0)
    - feedback (concise 1-2 sentence explanation citing {citation})
    """
    from pydantic import BaseModel

    class EvalResult(BaseModel):
        is_correct: bool
        score: float
        feedback: str

    res = llm_client.generate_structured(
        prompt,
        EvalResult,
        system_instruction="You are a fair, citation-grounded grader.",
    )
    if res is not None:
        return res.is_correct, max(0.0, min(1.0, res.score)), res.feedback

    # Deterministic keyword overlap fallback
    exp_tokens = set(re.findall(r"[a-z0-9]{4,}", f"{expected_answer} {source_excerpt}".lower()))
    stu_tokens = set(re.findall(r"[a-z0-9]{4,}", student_answer.lower()))
    overlap = len(exp_tokens & stu_tokens)
    ratio = overlap / max(min(len(exp_tokens), 6), 1)
    is_ok = ratio >= 0.35 or len(stu_tokens) >= 4 and overlap >= 2
    score = round(min(1.0, ratio), 2)
    feedback = (
        f"Good grasp of the core concept from {citation}."
        if is_ok
        else f"Needs revision. According to {citation}: \"{source_excerpt or expected_answer}\""
    )
    return is_ok, score, feedback


def generate_diagnostic_reason(
    topic_name: str,
    accuracy_pct: float,
    missed_items: list[dict[str, str]],
) -> str:
    """Generate a concise medical-style diagnosis for why the student struggled or excelled."""
    if not missed_items and accuracy_pct >= 80.0:
        return f"Strong mastery ({accuracy_pct:.0f}% accuracy) across tested {topic_name} concepts."
    if not missed_items and accuracy_pct == 0.0:
        return f"Unattempted topic with exam weightage. Take a diagnostic quiz to establish a baseline."

    missed_summary = "\n".join(
        [f"- Q: {m['question']} | Student answered: '{m['student_answer']}' | Expected: '{m['correct_answer']}' ({m['citation']})" for m in missed_items[:4]]
    )
    prompt = f"""
    Write a concise 1-sentence medical-style study diagnosis for "{topic_name}" (Accuracy: {accuracy_pct:.1f}%).
    Highlight the exact concept missed based on these incorrect answers:
    {missed_summary}
    """
    text = llm_client.generate_text(
        prompt,
        system_instruction="You are an academic study doctor. Be specific, constructive, and concise (max 30 words).",
    )
    if text:
        return text.strip()

    citations = ", ".join(sorted({m["citation"] for m in missed_items if m.get("citation")}))
    return f"Scored {accuracy_pct:.0f}% on {topic_name}; missed {len(missed_items)} question(s). Review {citations or 'your study notes'}."


def generate_adaptive_revision_plan(
    days_left: int,
    hours_per_day: float,
    prioritized_topics: list[dict[str, Any]],
) -> tuple[str, list[RevisionDayPlan]]:
    """Generate a time-bound, day-by-day adaptive revision plan."""
    if not prioritized_topics:
        return "Upload a syllabus and complete a diagnostic quiz to generate a personalized plan.", []

    topic_lines = "\n".join(
        [
            f"- {t['topic_name']} | Status: {t['status']} | Accuracy: {t['accuracy_pct']}% | Weightage: {t['exam_weightage']} | Priority: {t['priority_score']} | Reason: {t['diagnostic_reason']}"
            for t in prioritized_topics
        ]
    )

    from pydantic import BaseModel

    class PlanSchema(BaseModel):
        summary: str
        schedule: list[RevisionDayPlan]

    prompt = f"""
    Create an adaptive {days_left}-day revision plan with {hours_per_day} hours per day.
    Prioritize Weak and high-priority topics first, allocating more hours to them, while scheduling quick reviews for Medium/Strong topics.

    Prioritized Topics:
    {topic_lines}
    """
    res = llm_client.generate_structured(
        prompt,
        PlanSchema,
        system_instruction="You are a diagnostic study planner. Return a realistic, actionable day-by-day schedule.",
    )
    if res and res.schedule:
        return res.summary, res.schedule

    # Deterministic adaptive fallback scheduler
    return _fallback_revision_plan(days_left, hours_per_day, prioritized_topics)


def _fallback_revision_plan(
    days_left: int,
    hours_per_day: float,
    prioritized_topics: list[dict[str, Any]],
) -> tuple[str, list[RevisionDayPlan]]:
    total_hours = days_left * hours_per_day
    total_priority = sum(max(t["priority_score"], 0.2) for t in prioritized_topics)

    # Allocate hours proportional to priority_score
    allocations: list[tuple[dict[str, Any], float]] = []
    for t in prioritized_topics:
        share = (max(t["priority_score"], 0.2) / total_priority) * total_hours
        allocations.append((t, max(0.5, round(share * 2) / 2)))

    schedule: list[RevisionDayPlan] = []
    idx = 0
    for day in range(1, days_left + 1):
        day_sessions: list[RevisionSessionItem] = []
        remaining = hours_per_day

        while remaining > 0 and allocations:
            topic, needed = allocations[idx % len(allocations)]
            alloc_hrs = min(remaining, max(0.5, min(needed, hours_per_day)))
            day_sessions.append(
                RevisionSessionItem(
                    topic_name=topic["topic_name"],
                    priority=topic["status"],
                    hours=round(alloc_hrs, 1),
                    focus_areas=topic.get("subtopics", [])[:3] or [topic["topic_name"]],
                    action_items=[
                        f"Review diagnostic note: {topic['diagnostic_reason']}",
                        f"Re-attempt {topic['topic_name']} diagnostic quiz to raise accuracy above 80%.",
                    ],
                )
            )
            remaining = round(remaining - alloc_hrs, 1)
            idx += 1
            if len(day_sessions) >= 3:
                break

        focus_names = ", ".join(s.topic_name for s in day_sessions)
        schedule.append(
            RevisionDayPlan(
                day=day,
                title=f"Day {day}: Focus on {focus_names}" if day < days_left else f"Day {day}: Final Review & Mock Retest",
                total_hours=round(sum(s.hours for s in day_sessions), 1),
                sessions=day_sessions,
            )
        )

    weak_names = [t["topic_name"] for t in prioritized_topics if t["status"] == "Weak"]
    summary = (
        f"Allocated {total_hours:.1f} total study hours across {days_left} days, prioritizing "
        f"{', '.join(weak_names[:3]) if weak_names else prioritized_topics[0]['topic_name']}."
    )
    return summary, schedule


def generate_grounded_chat_answer(
    topic_name: str,
    question: str,
    retrieved_blocks: list[dict[str, Any]],
) -> tuple[str, bool]:
    """
    STAGE B — Grounded Tutor Chat:
    Strictly answers ONLY from retrieved_blocks. If not covered, explicitly says so.
    """
    if not retrieved_blocks:
        return (
            f"Your uploaded study materials do not contain notes covering \"{question}\" under {topic_name}. "
            "Please upload relevant study notes or textbook pages first.",
            False,
        )

    context_str = "\n\n".join(
        [f"[Source: {b['citation']}]\n{b['content']}" for b in retrieved_blocks]
    )

    prompt = f"""
    Topic: {topic_name}
    Student Question: {question}

    STRICT RULES:
    1. Use ONLY the Context provided below. Do NOT use outside internet knowledge.
    2. If the answer is not present in the Context, state clearly: "Your uploaded material does not cover this."
    3. Cite the exact filename and page number (e.g. [Source: filename, Page X]) for every claim.

    Context:
    {context_str}
    """
    text = llm_client.generate_text(
        prompt,
        system_instruction="You are a strictly grounded study tutor. Never hallucinate outside the provided context.",
    )
    if text:
        not_covered = "does not cover" in text.lower() and len(text) < 180
        return text.strip(), not not_covered

    # Deterministic grounded fallback
    q_tokens = set(re.findall(r"[a-z0-9]{4,}", question.lower()))
    best_block = retrieved_blocks[0]
    best_overlap = -1
    for b in retrieved_blocks:
        b_tokens = set(re.findall(r"[a-z0-9]{4,}", b["content"].lower()))
        overlap = len(q_tokens & b_tokens)
        if overlap > best_overlap:
            best_overlap = overlap
            best_block = b

    if best_overlap == 0 and q_tokens:
        return (
            f"Your uploaded study materials do not appear to cover \"{question}\". "
            f"Closest section found was [{best_block['citation']}], which discusses {best_block['section_heading']}.",
            False,
        )

    answer = (
        f"Based on your study material ({best_block['citation']}):\n\n"
        f"\"{best_block['content']}\"\n\n"
        f"Citation: {best_block['citation']} ({best_block['section_heading']})"
    )
    return answer, True
