import pytest
from fastapi.testclient import TestClient

from backend.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _get_auth_headers(client: TestClient):
    res = client.post(
        "/api/auth/login",
        json={"email": "student@demo.com", "password": "demo123"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_demo_login_and_seeded_data(client: TestClient):
    headers = _get_auth_headers(client)
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "student@demo.com"

    docs = client.get("/api/documents", headers=headers)
    assert docs.status_code == 200
    assert len(docs.json()) >= 3

    topics = client.get("/api/topics", headers=headers)
    assert topics.status_code == 200
    assert len(topics.json()) >= 4


def test_upload_and_map_topics(client: TestClient):
    headers = _get_auth_headers(client)
    upload_res = client.post(
        "/api/documents/upload",
        headers=headers,
        data={"doc_type": "notes"},
        files={"file": ("extra_notes.txt", b"Section 5.1: Thermal Radiation\nBlackbody radiation follows Stefan-Boltzmann Law where power is proportional to T^4.", "text/plain")},
    )
    assert upload_res.status_code == 200
    doc_id = upload_res.json()["id"]
    assert upload_res.json()["chunk_count"] >= 1

    del_res = client.delete(f"/api/documents/{doc_id}", headers=headers)
    assert del_res.status_code == 200


def test_quiz_gap_report_plan_and_chat(client: TestClient):
    headers = _get_auth_headers(client)
    topics = client.get("/api/topics", headers=headers).json()
    topic_id = topics[0]["id"]

    # Generate grounded quiz
    quiz_res = client.post(f"/api/quiz/generate/{topic_id}", headers=headers)
    assert quiz_res.status_code == 200
    questions = quiz_res.json()
    assert len(questions) >= 2
    for q in questions:
        assert q["citation"]

    # Submit answers
    answers = [
        {
            "question_id": q["id"],
            "question": q["question"],
            "question_type": q["question_type"],
            "options": q["options"],
            "correct_answer": q["correct_answer"],
            "student_answer": q["correct_answer"],
            "citation": q["citation"],
            "source_excerpt": q.get("source_excerpt", ""),
            "explanation": q.get("explanation", ""),
        }
        for q in questions
    ]
    sub_res = client.post(
        "/api/quiz/submit",
        headers=headers,
        json={"topic_id": topic_id, "answers": answers},
    )
    assert sub_res.status_code == 200
    assert sub_res.json()["accuracy_pct"] == 100.0

    # Gap report
    gap_res = client.get("/api/gap-report", headers=headers)
    assert gap_res.status_code == 200
    assert "topics" in gap_res.json()

    # Revision plan
    plan_res = client.post(
        "/api/revision-plan",
        headers=headers,
        json={"days_left": 5, "hours_per_day": 2.0},
    )
    assert plan_res.status_code == 200
    assert len(plan_res.json()["schedule"]) == 5

    # Grounded tutor chat
    chat_res = client.post(
        "/api/chat/explain",
        headers=headers,
        json={"topic_id": topic_id, "question": "Explain adiabatic process"},
    )
    assert chat_res.status_code == 200
    assert len(chat_res.json()["citations"]) >= 1
