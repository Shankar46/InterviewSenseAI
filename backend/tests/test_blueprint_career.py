# backend/tests/test_blueprint_career.py
import pytest
from backend.services.career.resource_verifier import verify_resource_url
from backend.services.career.resource_discovery import discover_free_resources
from backend.services.career.roadmap_enrichment import enrich_and_create_roadmap, _build_default_plan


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


def test_resource_verifier_flags_commercial_pages_without_guessing_page_price():
    bad1 = verify_resource_url("ftp://somewhere.com")
    assert not bad1["valid"]

    bad2 = verify_resource_url("https://www.coursera.org/specializations/python-for-everybody")
    assert bad2["valid"]
    assert bad2["cost_type"] == "unknown"
    assert bad2["commercial_platform"] is True

    bad3 = verify_resource_url("not a url at all")
    assert not bad3["valid"]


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
    assert len(day1["resources"]) >= 1
    assert day1["resources"][0]["is_primary"] is True
    assert day1["resources"][0]["cost_type"] == "unknown"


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
