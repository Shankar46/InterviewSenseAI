# backend/tests/test_blueprint_career.py
import pytest
from backend.career_assistant import _generate_plan
from backend.services.career.resource_verifier import verify_resource_url
from backend.services.career.resource_discovery import discover_free_resources
from backend.services.career.roadmap_enrichment import enrich_and_create_roadmap, _build_default_plan
from backend.db import get_connection
from backend.repositories.resource_repository import upsert_learning_resource, _resource_conflicts_with_day_topic


def test_resource_verifier_does_not_claim_free_or_available_without_page_checks():
    v1 = verify_resource_url("https://docs.python.org/3/tutorial/controlflow.html")
    assert v1["valid"]
    assert v1["cost_type"] == "unknown"
    assert v1["availability_status"] == "unchecked"
    assert v1["trusted_domain"] is True
    assert v1["reachable"] is None
    assert v1["free_claim_verified"] is False

    v2 = verify_resource_url("https://developer.mozilla.org/en-US/docs/Web/HTTP")
    assert v2["valid"]
    assert v2["cost_type"] == "unknown"

    v3 = verify_resource_url("https://ocw.mit.edu/courses/6-006")
    assert v3["valid"]
    assert v3["cost_type"] == "unknown"

    jupyter = verify_resource_url("https://docs.jupyter.org/en/stable/start/")
    assert jupyter["valid"]
    assert jupyter["trusted_domain"] is True
    assert jupyter["cost_type"] == "unknown"


def test_resource_verifier_flags_commercial_pages_without_guessing_page_price():
    bad1 = verify_resource_url("ftp://somewhere.com")
    assert not bad1["valid"]

    bad2 = verify_resource_url("https://www.coursera.org/specializations/python-for-everybody")
    assert bad2["valid"]
    assert bad2["cost_type"] == "unknown"
    assert bad2["commercial_platform"] is True

    bad3 = verify_resource_url("not a url at all")
    assert not bad3["valid"]


@pytest.mark.parametrize("url", [
    "javascript:alert(1)",
    "https://user:password@docs.python.org/3/",
    "http://localhost/admin",
    "http://127.0.0.1:5000/api/health",
    "http://[::1]/",
    "https://docs.python.org:8443/3/",
    "https://docs.python.org:80/3/",
    "https://docs.python.org/3/\n@127.0.0.1",
    "https://docs.python.org/" + "x" * 2050,
])
def test_resource_verifier_rejects_unsafe_or_unbounded_urls(url):
    assert verify_resource_url(url)["valid"] is False


def test_resource_discovery_ranking_and_primary_assignment():
    resources = discover_free_resources("Python Functions", level="beginner", max_count=3)
    assert len(resources) >= 1
    # Exactly one primary resource
    primary = [r for r in resources if r.get("is_primary")]
    assert len(primary) == 1
    # Pricing remains unknown until the specific page has been checked.
    for r in resources:
        assert r["cost"] == "unknown"
        assert r["score"] > 0.0
    assert discover_free_resources("Quantum Blockchain", level="beginner") == []


def test_resource_discovery_matches_notebook_setup_and_avoids_generic_language_false_positives():
    notebook_resources = discover_free_resources("Set up a Python notebook", level="beginner")
    assert notebook_resources
    assert notebook_resources[0]["title"] == "Try Jupyter - Create and Run a Notebook"
    assert notebook_resources[0]["is_primary"] is True

    function_resources = discover_free_resources("Python Functions", level="beginner")
    assert "Functions and Flow Control" in function_resources[0]["title"]
    assert discover_free_resources("Python Developer", level="beginner") == []


def test_python_syntax_does_not_recommend_postgresql_and_sql_gets_sql_resource():
    python_resources = discover_free_resources("Python syntax basics", level="beginner", max_count=3)
    sql_resources = discover_free_resources("SQL syntax basics", level="beginner", max_count=3)

    assert len(python_resources) == 1
    assert "Python Official Tutorial" in python_resources[0]["title"]
    assert len(sql_resources) >= 1
    assert "PostgreSQL Tutorial" in sql_resources[0]["title"]
    assert sql_resources[0]["is_primary"] is True
    assert python_resources[0]["availability_status"] == "unchecked"
    assert python_resources[0]["cost"] == "unknown"
    assert python_resources[0]["free_claim_verified"] is False


def test_legacy_day_resource_filter_uses_the_roadmap_role_context():
    sql_link = {
        "canonical_url": "https://www.postgresql.org/docs/current/tutorial-sql.html",
        "title": "PostgreSQL Tutorial — SQL Syntax and Queries",
        "provider": "PostgreSQL Global Development Group",
    }
    python_link = {
        "canonical_url": "https://docs.python.org/3/tutorial/",
        "title": "Python Official Tutorial",
        "provider": "Python Official Documentation",
    }
    topic = "Basic syntax and primitive data types"
    assert _resource_conflicts_with_day_topic(sql_link, topic, "Python Developer")
    assert not _resource_conflicts_with_day_topic(python_link, topic, "Python Developer")


def test_roadmap_enrichment_creates_structured_days(make_user, monkeypatch):
    headers, username = make_user()
    from backend.db import get_user_by_token
    token = headers["Authorization"].split(" ")[1]
    user = get_user_by_token(token)

    monkeypatch.setattr(
        "backend.services.career.roadmap_enrichment._generate_plan",
        lambda *a, **kw: _build_default_plan("Backend Developer", 7, True),
    )
    roadmap = enrich_and_create_roadmap(
        user_id=user["user_id"],
        role="Backend Developer",
        level="beginner",
        duration_days=7,
        hours_per_day="2",
        dsa_track=True,
    )
    assert roadmap["total_days"] == 7
    days = roadmap["days"]
    assert len(days) == 7
    day1 = days[0]
    assert day1["day_number"] == 1
    assert "objective" in day1
    assert "practice_task" in day1
    assert "assessment" in day1
    assert "resources" in day1
    # Generic "Backend Developer" doesn't identify a language or specific
    # topic, so a resource would be an unsupported guess.
    assert day1["resources"] == []


def test_roadmap_enrichment_reuses_matching_career_chat_plan(monkeypatch):
    session_plan = _build_default_plan("Backend Developer", 2, True)
    monkeypatch.setattr(
        "backend.services.career.roadmap_enrichment.load_session_state",
        lambda chat_id: {
            "role": "Backend Developer",
            "level": "beginner",
            "duration_days": 2,
            "dsa_track": True,
            "day_plan": session_plan,
        },
    )
    monkeypatch.setattr(
        "backend.services.career.roadmap_enrichment._generate_plan",
        lambda *args, **kwargs: pytest.fail("A matching chat plan should be reused"),
    )
    monkeypatch.setattr(
        "backend.services.career.roadmap_enrichment.discover_free_resources",
        lambda *args, **kwargs: [],
    )
    monkeypatch.setattr(
        "backend.services.career.roadmap_enrichment.resource_repository.create_roadmap",
        lambda **kwargs: {"days": kwargs["days"], "role": kwargs["role"]},
    )

    roadmap = enrich_and_create_roadmap(
        user_id=1,
        role="Backend Developer",
        level="beginner",
        duration_days=2,
        hours_per_day="2",
        dsa_track=True,
        chat_id="career-session",
    )

    assert [day["topic"] for day in roadmap["days"]] == [day["topic"] for day in session_plan]


def test_roadmap_enrichment_does_not_hide_plan_generation_failure(monkeypatch):
    monkeypatch.setattr(
        "backend.services.career.roadmap_enrichment.load_session_state",
        lambda chat_id: None,
    )
    monkeypatch.setattr(
        "backend.services.career.roadmap_enrichment._generate_plan",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("model unavailable")),
    )
    monkeypatch.setattr(
        "backend.services.career.roadmap_enrichment.resource_repository.create_roadmap",
        lambda **kwargs: pytest.fail("A failed plan must not be persisted"),
    )

    with pytest.raises(RuntimeError, match="model unavailable"):
        enrich_and_create_roadmap(
            user_id=1,
            role="Backend Developer",
            duration_days=2,
            chat_id="career-session",
        )


def test_career_and_roadmap_api_flow(client, make_user, monkeypatch):
    headers, username = make_user()
    monkeypatch.setattr(
        "backend.services.career.roadmap_enrichment._generate_plan",
        lambda *a, **kw: _build_default_plan("Python Developer", 14, True),
    )

    # Step 1: Create enriched roadmap
    res = client.post(
        "/api/v1/roadmaps",
        json={
            "role": "Python Developer",
            "level": "beginner",
            "duration_days": 14,
            "hours_per_day": "2",
            "dsa_track": True,
            "chat_id": "career-session-1",
        },
        headers=headers,
    )
    assert res.status_code == 201
    data = res.get_json()
    assert "id" in data
    roadmap_id = data["id"]
    assert data["total_days"] == 14
    by_chat_res = client.get("/api/v1/roadmaps/by-chat/career-session-1", headers=headers)
    assert by_chat_res.status_code == 200
    assert by_chat_res.get_json()["id"] == roadmap_id
    other_headers, _ = make_user()
    assert client.get("/api/v1/roadmaps/by-chat/career-session-1", headers=other_headers).status_code == 404

    # Step 2: Retrieve single day
    day_res = client.get(f"/api/v1/roadmaps/{roadmap_id}/days/1", headers=headers)
    assert day_res.status_code == 200
    day_data = day_res.get_json()
    assert day_data["day_number"] == 1
    assert len(day_data["resources"]) >= 1

    # Simulate an older saved roadmap containing the unrelated SQL link from
    # the reported Python Day 1 bug. Reads should sanitize it without needing
    # the user to regenerate their roadmap.
    with get_connection() as conn:
        sql_resource = upsert_learning_resource(
            "https://www.postgresql.org/docs/current/tutorial-sql.html",
            "PostgreSQL Tutorial — SQL Syntax and Queries",
            "PostgreSQL Global Development Group",
            conn=conn,
        )
        conn.execute(
            "INSERT INTO roadmap_day_resources (roadmap_day_id, resource_id, rank, is_primary) VALUES (?, ?, ?, ?)",
            (day_data["id"], sql_resource["id"], 2, 0),
        )
    reread_day = client.get(f"/api/v1/roadmaps/{roadmap_id}/days/1", headers=headers).get_json()
    assert len(reread_day["resources"]) == 1
    assert "python.org" in reread_day["resources"][0]["canonical_url"]

    day_two_res = client.get(f"/api/v1/roadmaps/{roadmap_id}/days/2", headers=headers)
    assert day_two_res.status_code == 200
    day_two = day_two_res.get_json()
    assert day_two["day_number"] == 2
    assert day_two["id"] != day_data["id"]
    assert day_two["topic"] != day_data["topic"]
    assert day_two["practice_task"] != day_data["practice_task"]

    scheduled = client.patch(
        f"/api/v1/roadmaps/{roadmap_id}/days/2/schedule",
        json={"scheduled_date": "2026-12-20"},
        headers=headers,
    )
    assert scheduled.status_code == 200
    assert scheduled.get_json()["scheduled_date"] == "2026-12-20"
    assert client.get(f"/api/v1/roadmaps/{roadmap_id}/days/2", headers=headers).get_json()["scheduled_date"] == "2026-12-20"
    assert client.patch(
        f"/api/v1/roadmaps/{roadmap_id}/days/2/schedule",
        json={"scheduled_date": "not-a-date"},
        headers=headers,
    ).status_code == 400
    assert client.patch(
        f"/api/v1/roadmaps/{roadmap_id}/days/2/schedule",
        json={"scheduled_date": None},
        headers=headers,
    ).get_json()["scheduled_date"] is None
    resource_id = day_data["resources"][0]["id"]
    day_id = day_data["id"]

    # Step 3: Record resource progress
    prog_res = client.post(
        f"/api/v1/roadmaps/{roadmap_id}/progress",
        json={"resource_id": resource_id, "roadmap_day_id": day_id, "status": "completed"},
        headers=headers,
    )
    assert prog_res.status_code == 200
    assert prog_res.get_json()["status"] == "completed"

    # Step 4: Verify resource endpoint
    ver_res = client.post(
        "/api/v1/resources/verify",
        json={"url": "https://docs.python.org/3/tutorial/"},
        headers=headers,
    )
    assert ver_res.status_code == 200
    assert ver_res.get_json()["valid"] is True
    assert ver_res.get_json()["cost_type"] == "unknown"

    from backend.db import delete_session
    from backend.repositories import resource_repository
    delete_session("career-session-1")
    assert resource_repository.get_roadmap(roadmap_id) is None


def test_roadmap_api_rejects_invalid_duration(client, make_user):
    headers, _ = make_user()
    response = client.post(
        "/api/v1/roadmaps",
        json={"role": "Backend Developer", "duration_days": 0},
        headers=headers,
    )

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "INVALID_INPUT"


def test_machine_learning_plan_is_split_into_ordered_lessons():
    plan = _generate_plan("Machine Learning", "beginner", 14, False)
    topics = [day["topic"] for day in plan]
    assert topics[0] == "Set up a Python notebook"
    assert topics.index("NumPy arrays and shapes") < topics.index("Load a dataset with pandas")
    assert topics.index("Load a dataset with pandas") < topics.index("Split data for training and evaluation")
    assert topics.index("Split data for training and evaluation") < topics.index("Build a mean baseline regressor")
    assert all(day["practice_task"] and day["outcome"] for day in plan)


def test_python_plan_does_not_bundle_oop_with_python_basics():
    plan = _generate_plan("Python foundations", "beginner", 20, False)
    assert plan[0]["topic"] == "Run a Python script"
    oop_day = next(index for index, day in enumerate(plan) if day["topic"] == "Define a class and create an object")
    assert oop_day > 10
