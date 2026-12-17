import pytest


def _create_roadmap(client, headers, monkeypatch):
    monkeypatch.setattr(
        "backend.api.resource_routes.evaluate_practice_submission",
        lambda **kwargs: ("**Formative score: 8/10**\n\nClear evidence. Add one test case next.", 8),
    )
    monkeypatch.setattr(
        "backend.services.career.roadmap_enrichment.discover_free_resources",
        lambda *args, **kwargs: [{
            "url": "https://docs.python.org/3/tutorial/",
            "title": "Python Tutorial",
            "provider": "Python Documentation",
            "is_primary": True,
        }],
    )
    monkeypatch.setattr(
        "backend.services.career.roadmap_enrichment._generate_plan",
        lambda *args, **kwargs: [
            {
                "day": day,
                "topic": "Python function parameters",
                "focus": "Write a function with a default argument.",
                "outcome": "A runnable function and examples showing its default and overridden values.",
                "practice_task": "Write a greeting function with a default name; call it with and without an explicit name.",
            }
            for day in range(1, 4)
        ],
    )
    response = client.post(
        "/api/v1/roadmaps",
        json={
            "role": "Python Developer",
            "level": "beginner",
            "duration_days": 3,
            "hours_per_day": "1",
            "dsa_track": False,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def test_practice_attempts_persist_and_retries_are_ordered(client, make_user, monkeypatch):
    headers, _ = make_user()
    roadmap = _create_roadmap(client, headers, monkeypatch)
    day_url = f"/api/v1/roadmaps/{roadmap['id']}/days/1"

    task = client.get(day_url, headers=headers).get_json()
    assert task["practice"]["prompt"].startswith("Write a greeting function")
    assert task["practice"]["expected_evidence"]
    assert task["practice"]["skill_tags"] == ["Python function parameters"]
    assert task["practice"]["hints"]
    assert task["practice"]["rubric"]
    assert task["practice_attempts"] == []

    first = client.post(
        f"{day_url}/practice-attempts",
        json={"submission_text": "def greet(name='friend'):\n    return f'Hello, {name}'\n\nprint(greet())\nprint(greet('Ada'))"},
        headers=headers,
    )
    assert first.status_code == 201, first.get_json()
    assert first.get_json()["attempt"]["attempt_number"] == 1
    assert first.get_json()["status"] == "evaluated"
    assert first.get_json()["attempt"]["score"] == 8
    assert "Add one test case" in first.get_json()["attempt"]["feedback"]

    retry = client.post(
        f"{day_url}/practice-attempts",
        json={"submission_text": "I added a test for an empty name and decided it should use the default."},
        headers=headers,
    )
    assert retry.status_code == 201, retry.get_json()
    assert retry.get_json()["attempt"]["attempt_number"] == 2

    restored = client.get(day_url, headers=headers).get_json()
    assert [a["attempt_number"] for a in restored["practice_attempts"]] == [1, 2]
    assert restored["practice_attempts"][1]["submission_text"].startswith("I added a test")
    # Formative feedback is saved while retries remain available.
    assert all(a["status"] == "evaluated" for a in restored["practice_attempts"])


@pytest.mark.parametrize("submission", ["", "   ", "x" * 20_001, 17])
def test_practice_attempt_rejects_invalid_submissions_without_saving(client, make_user, monkeypatch, submission):
    headers, _ = make_user()
    roadmap = _create_roadmap(client, headers, monkeypatch)
    day_url = f"/api/v1/roadmaps/{roadmap['id']}/days/1"

    response = client.post(
        f"{day_url}/practice-attempts",
        json={"submission_text": submission},
        headers=headers,
    )
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "INVALID_INPUT"
    assert client.get(day_url, headers=headers).get_json()["practice_attempts"] == []


def test_practice_attempts_are_private_to_the_roadmap_owner(client, make_user, monkeypatch):
    owner_headers, _ = make_user()
    roadmap = _create_roadmap(client, owner_headers, monkeypatch)
    other_headers, _ = make_user()

    response = client.post(
        f"/api/v1/roadmaps/{roadmap['id']}/days/1/practice-attempts",
        json={"submission_text": "private work"},
        headers=other_headers,
    )

    assert response.status_code == 404
    owner_day = client.get(f"/api/v1/roadmaps/{roadmap['id']}/days/1", headers=owner_headers).get_json()
    assert owner_day["practice_attempts"] == []


def test_versioned_quiz_retries_persist_and_completion_requires_all_evidence(client, make_user, monkeypatch):
    headers, _ = make_user()
    roadmap = _create_roadmap(client, headers, monkeypatch)
    day_url = f"/api/v1/roadmaps/{roadmap['id']}/days/1"
    day = client.get(day_url, headers=headers).get_json()
    assessment = day["assessment"]
    assert assessment["version"] == 1
    assert assessment["pass_score"] == 6
    assert len(assessment["questions"]) == 1
    question = assessment["questions"][0]
    assert question["prompt"] and question["expected_evidence"]
    practice_response = client.post(
        f"{day_url}/practice-attempts",
        json={"submission_text": "Runnable function example with a default and explicit value."},
        headers=headers,
    )
    assert practice_response.status_code == 201

    first_grade = ("Score 3/10\n\nAdd a test case.", False, 3)
    pass_grade = ("Score 8/10\n\nYour example demonstrates the idea.", True, 8)
    grades = iter([first_grade, pass_grade])
    calls = []
    monkeypatch.setattr(
        "backend.api.resource_routes.evaluate_quiz_answer",
        lambda **kwargs: (calls.append(kwargs), next(grades))[1],
    )

    for answer, expected_score, expected_pass in [
        ("A weak first explanation", 3, False),
        ("I show the behavior with both a default and explicit argument.", 8, True),
    ]:
        response = client.post(
            f"{day_url}/quiz-attempts",
            json={"quiz_version": 1, "question_id": question["id"], "answer_text": answer},
            headers=headers,
        )
        assert response.status_code == 201, response.get_json()
        body = response.get_json()
        assert body["attempt"]["score"] == expected_score
        assert body["attempt"]["passed"] is expected_pass
        assert body["completion"]["completed"] is False

    assert calls[0]["question"] == question["prompt"]
    assert calls[0]["expected_evidence"] == question["expected_evidence"]
    restored = client.get(day_url, headers=headers).get_json()
    assert [attempt["score"] for attempt in restored["quiz_attempts"]] == [3, 8]
    assert [attempt["attempt_number"] for attempt in restored["quiz_attempts"]] == [1, 2]

    resource_id = restored["resources"][0]["id"]
    progress = client.post(
        f"/api/v1/roadmaps/{roadmap['id']}/progress",
        json={"resource_id": resource_id, "roadmap_day_id": restored["id"], "status": "completed"},
        headers=headers,
    )
    assert progress.status_code == 200
    completed = client.get(day_url, headers=headers).get_json()
    assert completed["completion"] == {
        "practice_submitted": True,
        "required_resource_completed": True,
        "quiz_passed": True,
        "completed": True,
    }
    assert completed["status"] == "completed"


def test_quiz_rejects_stale_versions_without_grading(client, make_user, monkeypatch):
    headers, _ = make_user()
    roadmap = _create_roadmap(client, headers, monkeypatch)
    monkeypatch.setattr(
        "backend.api.resource_routes.evaluate_quiz_answer",
        lambda **kwargs: pytest.fail("A stale quiz must not be graded"),
    )

    response = client.post(
        f"/api/v1/roadmaps/{roadmap['id']}/days/1/quiz-attempts",
        json={"quiz_version": 0, "question_id": "day-1-v1-q1", "answer_text": "answer"},
        headers=headers,
    )
    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "QUIZ_VERSION_MISMATCH"


def test_legacy_roadmap_assessment_is_upgraded_to_a_stable_quiz(client, make_user, monkeypatch):
    import json
    from backend.db import get_connection

    headers, _ = make_user()
    roadmap = _create_roadmap(client, headers, monkeypatch)
    day_url = f"/api/v1/roadmaps/{roadmap['id']}/days/1"
    day_id = client.get(day_url, headers=headers).get_json()["id"]
    with get_connection() as conn:
        conn.execute(
            "UPDATE roadmap_days SET assessment_json = ? WHERE id = ?",
            (json.dumps({"type": "quiz", "question_count": 5, "pass_score": 4}), day_id),
        )

    upgraded = client.get(day_url, headers=headers).get_json()["assessment"]
    assert upgraded["version"] == 1
    assert upgraded["type"] == "short_answer"
    question_id = upgraded["questions"][0]["id"]
    assert client.get(day_url, headers=headers).get_json()["assessment"]["questions"][0]["id"] == question_id


def test_quiz_provider_outage_is_retryable_and_does_not_save_a_failed_attempt(client, make_user, monkeypatch):
    from backend.llm_errors import LLMUnavailable

    headers, _ = make_user()
    roadmap = _create_roadmap(client, headers, monkeypatch)
    monkeypatch.setattr(
        "backend.api.resource_routes.evaluate_quiz_answer",
        lambda **kwargs: (_ for _ in ()).throw(LLMUnavailable("The AI service is temporarily unavailable.")),
    )

    response = client.post(
        f"/api/v1/roadmaps/{roadmap['id']}/days/1/quiz-attempts",
        json={"quiz_version": 1, "question_id": "day-1-v1-q1", "answer_text": "A valid attempt"},
        headers=headers,
    )
    assert response.status_code == 503
    assert client.get(f"/api/v1/roadmaps/{roadmap['id']}/days/1", headers=headers).get_json()["quiz_attempts"] == []


def test_quiz_attempts_are_private_to_the_roadmap_owner(client, make_user, monkeypatch):
    owner_headers, _ = make_user()
    roadmap = _create_roadmap(client, owner_headers, monkeypatch)
    intruder_headers, _ = make_user()
    monkeypatch.setattr(
        "backend.api.resource_routes.evaluate_quiz_answer",
        lambda **kwargs: pytest.fail("Unauthorized quiz attempts must not reach grading"),
    )

    response = client.post(
        f"/api/v1/roadmaps/{roadmap['id']}/days/1/quiz-attempts",
        json={"quiz_version": 1, "question_id": "day-1-v1-q1", "answer_text": "private answer"},
        headers=intruder_headers,
    )
    assert response.status_code == 404
