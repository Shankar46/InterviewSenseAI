from backend.db import get_connection
from backend.services.learning.concept_schema import ConceptSchema, LearningSessionSchema, VisualRecommendation


def _install_one_concept(monkeypatch):
    schema = LearningSessionSchema(
        topic="Python lists",
        subject="Programming",
        concepts=[ConceptSchema(
            concept_id="concept_001",
            title="List iteration",
            definition="Reading items in a list one at a time.",
            explanation="A loop gets one item at each iteration and runs its body.",
            learning_objective="Explain how a loop visits each list item.",
            key_points=["The loop variable receives the current item."],
            visual_recommendation=VisualRecommendation(reason="A sequence diagram makes iteration visible."),
        )],
    )
    monkeypatch.setattr(
        "backend.services.learning.learning_service.extract_concepts",
        lambda **kwargs: schema,
    )


def test_recall_review_saves_attempt_and_schedules_next_review(client, make_user, monkeypatch):
    _install_one_concept(monkeypatch)
    headers, _ = make_user()
    chat_id = "review_chat_001"
    created = client.post(
        "/api/v1/learning/sessions",
        headers=headers,
        json={"chat_id": chat_id, "topic": "Python lists", "notes_text": "A list stores items in order.", "source_text": "Course handout excerpt: lists store ordered items."},
    )
    assert created.status_code == 201
    concept_id = created.get_json()["concepts"][0]["concept_id"]
    session = client.get(f"/api/v1/learning/sessions/{created.get_json()['session_id']}", headers=headers)
    assert session.status_code == 200
    assert session.get_json()["source_text"] == "Course handout excerpt: lists store ordered items."

    first = client.post(
        f"/api/v1/learning/concepts/{concept_id}/reviews",
        headers=headers,
        json={"answer_text": "A loop takes one item from the list each time and runs its body.", "recall_rating": "easy"},
    )
    assert first.status_code == 201
    assert first.get_json()["review"]["interval_days"] == 7
    assert client.get("/api/v1/learning/reviews/due", headers=headers).get_json()["reviews"] == []

    second = client.post(
        f"/api/v1/learning/concepts/{concept_id}/reviews",
        headers=headers,
        json={"answer_text": "Each iteration assigns the next value to the loop variable.", "recall_rating": "easy"},
    )
    assert second.status_code == 201
    assert second.get_json()["review"]["interval_days"] == 14

    retry = client.post(
        f"/api/v1/learning/concepts/{concept_id}/reviews",
        headers=headers,
        json={"answer_text": "I cannot recall the details without going over the explanation again.", "recall_rating": "again"},
    )
    assert retry.status_code == 201
    assert retry.get_json()["review"]["interval_days"] == 1

    with get_connection() as conn:
        conn.execute(
            "UPDATE concept_review_attempts SET next_due_at = '2000-01-01 00:00:00' WHERE user_id = ? AND concept_id = ?",
            (client.get("/api/v1/profile", headers=headers).get_json()["profile"]["user_id"], concept_id),
        )
    due = client.get("/api/v1/learning/reviews/due", headers=headers)
    assert due.status_code == 200
    assert [item["concept_id"] for item in due.get_json()["reviews"]] == [concept_id]
    client.put("/api/v1/profile/consent", headers=headers, json={"enabled": True})
    profile = client.get("/api/v1/profile", headers=headers).get_json()
    evidence = next(item for item in profile["concept_evidence"] if item["concept_id"] == concept_id)
    assert evidence["evidence_note"] == "Self-reported recall is saved; it has not been independently graded."
    assert {item["answer_text"] for item in evidence["recall_attempts"]} == {
        "A loop takes one item from the list each time and runs its body.",
        "Each iteration assigns the next value to the loop variable.",
        "I cannot recall the details without going over the explanation again.",
    }
    assert all(item["recall_rating"] in {"again", "hard", "easy"} for item in evidence["recall_attempts"])


def test_recall_review_rejects_invalid_and_cross_account_attempts(client, make_user, monkeypatch):
    _install_one_concept(monkeypatch)
    owner_headers, _ = make_user()
    other_headers, _ = make_user()
    created = client.post(
        "/api/v1/learning/sessions",
        headers=owner_headers,
        json={"chat_id": "private_review_chat", "topic": "Python lists", "notes_text": "A list stores items in order."},
    )
    concept_id = created.get_json()["concepts"][0]["concept_id"]

    assert client.get("/api/v1/learning/reviews/due").status_code == 401
    invalid = client.post(
        f"/api/v1/learning/concepts/{concept_id}/reviews",
        headers=owner_headers,
        json={"answer_text": "short", "recall_rating": "maybe"},
    )
    assert invalid.status_code == 422
    denied = client.post(
        f"/api/v1/learning/concepts/{concept_id}/reviews",
        headers=other_headers,
        json={"answer_text": "A valid-length answer that belongs only to the owner.", "recall_rating": "easy"},
    )
    assert denied.status_code == 404
    assert client.get("/api/v1/learning/reviews/due", headers=other_headers).get_json()["reviews"] == []
