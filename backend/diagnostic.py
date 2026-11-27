import json
from typing import Any

from sqlalchemy.orm import Session

from backend.database import QuizAttempt, Topic
from backend.models import EvaluatedAnswer, GapReportResponse, GapTopicItem, QuizSubmitRequest
from backend.rag_engine import (
    evaluate_short_answer,
    generate_diagnostic_reason,
)


def classify_topic_gap(correct: int, total: int, exam_frequency: int, attempts_count: int = 0) -> dict[str, Any]:
    """
    Classify a topic into Weak (Red), Medium (Yellow), or Strong (Green)
    and compute its revision priority score:
    Priority = (1 - Accuracy) * Exam_Weightage
    """
    accuracy = (correct / total) if total > 0 else 0.0
    exam_weightage = round(1.0 + exam_frequency * 0.25, 2)

    if accuracy < 0.50:
        status = "Weak"
        color = "red"
    elif accuracy < 0.80:
        status = "Medium"
        color = "yellow"
    else:
        status = "Strong"
        color = "green"

    priority_score = round((1.0 - accuracy) * exam_weightage, 2)

    return {
        "accuracy_pct": round(accuracy * 100, 1),
        "status": status,
        "badge_color": color,
        "exam_weightage": exam_weightage,
        "priority_score": priority_score,
    }


def evaluate_and_save_attempt(
    db: Session,
    user_id: int,
    topic: Topic,
    payload: QuizSubmitRequest,
) -> tuple[QuizAttempt, list[EvaluatedAnswer]]:
    """Grade MCQs and short-answer questions, store the attempt, and update topic diagnosis."""
    evaluations: list[EvaluatedAnswer] = []
    correct_count = 0
    missed_items: list[dict[str, str]] = []

    for item in payload.answers:
        if item.question_type == "mcq":
            is_correct = item.student_answer.strip().lower() == item.correct_answer.strip().lower()
            score = 1.0 if is_correct else 0.0
            if is_correct:
                feedback = f"Correct! {item.explanation or f'Verified from {item.citation}.'}"
            else:
                feedback = (
                    f"Incorrect. You selected '{item.student_answer}', but the correct answer is "
                    f"'{item.correct_answer}'. {item.explanation or f'See {item.citation}.'}"
                )
        else:
            is_correct, score, feedback = evaluate_short_answer(
                question=item.question,
                expected_answer=item.correct_answer,
                student_answer=item.student_answer,
                citation=item.citation,
                source_excerpt=item.source_excerpt,
            )

        if is_correct:
            correct_count += 1
        else:
            missed_items.append(
                {
                    "question": item.question,
                    "student_answer": item.student_answer or "(blank)",
                    "correct_answer": item.correct_answer,
                    "citation": item.citation,
                }
            )

        evaluations.append(
            EvaluatedAnswer(
                question_id=item.question_id,
                question=item.question,
                student_answer=item.student_answer,
                correct_answer=item.correct_answer,
                is_correct=is_correct,
                score=score,
                feedback=feedback,
                citation=item.citation,
            )
        )

    total = len(payload.answers)
    accuracy_pct = round((correct_count / total) * 100, 1) if total > 0 else 0.0

    prev_attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == user_id, QuizAttempt.topic_id == topic.id)
        .count()
    )

    attempt = QuizAttempt(
        user_id=user_id,
        topic_id=topic.id,
        attempt_number=prev_attempts + 1,
        total_questions=total,
        correct_answers=correct_count,
        accuracy_pct=accuracy_pct,
        questions_json=json.dumps([e.model_dump() for e in evaluations]),
    )
    db.add(attempt)

    # Update topic's medical-style diagnostic reason based on latest attempt
    topic.diagnostic_reason = generate_diagnostic_reason(topic.name, accuracy_pct, missed_items)
    db.commit()
    db.refresh(attempt)
    return attempt, evaluations


def compute_gap_report(db: Session, user_id: int) -> GapReportResponse:
    """
    Aggregate quiz results by topic (using the latest attempt per topic for current mastery)
    and sort Weak topics first by priority_score.
    """
    topics = db.query(Topic).filter(Topic.user_id == user_id).all()
    gap_items: list[GapTopicItem] = []

    total_correct_all = 0
    total_questions_all = 0

    for topic in topics:
        attempts = (
            db.query(QuizAttempt)
            .filter(QuizAttempt.user_id == user_id, QuizAttempt.topic_id == topic.id)
            .order_by(QuizAttempt.attempt_number.asc())
            .all()
        )
        attempts_count = len(attempts)
        if attempts_count > 0:
            latest = attempts[-1]
            correct = latest.correct_answers
            total = latest.total_questions
            total_correct_all += correct
            total_questions_all += total
        else:
            correct = 0
            total = 0

        cls = classify_topic_gap(correct, total, topic.past_paper_frequency, attempts_count)
        subtopics = json.loads(topic.subtopics_json or "[]")
        reason = topic.diagnostic_reason or (
            "Unattempted topic — take a diagnostic quiz to measure mastery."
            if attempts_count == 0
            else f"Accuracy is {cls['accuracy_pct']}%."
        )

        gap_items.append(
            GapTopicItem(
                topic_id=topic.id,
                topic_name=topic.name,
                subtopics=subtopics,
                past_paper_frequency=topic.past_paper_frequency,
                exam_weightage=cls["exam_weightage"],
                attempts_count=attempts_count,
                correct_answers=correct,
                total_questions=total,
                accuracy_pct=cls["accuracy_pct"],
                status=cls["status"],
                badge_color=cls["badge_color"],
                priority_score=cls["priority_score"],
                diagnostic_reason=reason,
            )
        )

    # Sort by priority_score descending (Weak + High Exam Weightage at the top)
    gap_items.sort(key=lambda x: x.priority_score, reverse=True)

    weak_count = sum(1 for g in gap_items if g.status == "Weak")
    medium_count = sum(1 for g in gap_items if g.status == "Medium")
    strong_count = sum(1 for g in gap_items if g.status == "Strong")
    overall_acc = round((total_correct_all / total_questions_all) * 100, 1) if total_questions_all > 0 else 0.0

    return GapReportResponse(
        overall_accuracy_pct=overall_acc,
        weak_count=weak_count,
        medium_count=medium_count,
        strong_count=strong_count,
        topics=gap_items,
    )
