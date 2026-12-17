import json
from datetime import datetime, timezone


def test_profile_requires_authentication(client):
    assert client.get("/api/v1/profile").status_code == 401
    assert client.get("/api/v1/profile/export").status_code == 401


def test_profile_is_opt_in_and_export_excludes_auth_secrets(client, make_user):
    headers, _ = make_user()

    initial = client.get("/api/v1/profile", headers=headers)
    assert initial.status_code == 200
    assert initial.get_json()["evidence_profile_enabled"] is False
    assert initial.get_json()["stats"] is None

    invalid = client.put("/api/v1/profile/consent", json={"enabled": "yes"}, headers=headers)
    assert invalid.status_code == 400

    enabled = client.put("/api/v1/profile/consent", json={"enabled": True}, headers=headers)
    assert enabled.status_code == 200
    profile = client.get("/api/v1/profile", headers=headers).get_json()
    assert profile["stats"]["active_roadmaps"] == 0
    assert "average_mastery" not in profile["stats"]
    assert profile["concept_evidence"] == []
    assert profile["evidence_totals"] == {"practice_attempts": 0, "quiz_attempts": 0, "concepts_completed": 0, "recall_attempts": 0}
    assert profile["activity"] == []
    assert profile["learning_checks"] == []
    assert profile["reviews_due"] == []
    assert profile["reviews_upcoming"] == []
    assert profile["next_action"]["basis"] == "no recorded learning evidence"

    exported = client.get("/api/v1/profile/export", headers=headers)
    assert exported.status_code == 200
    assert "attachment" in exported.headers.get("Content-Disposition", "")
    body = json.loads(exported.data)
    assert body["export_version"] == 1
    assert body["data"]["account"]["username"]
    assert "password_hash" not in body["data"]["account"]
    assert "user_sessions" not in body["data"]["records"]

    disabled = client.put("/api/v1/profile/consent", json={"enabled": False}, headers=headers)
    assert disabled.get_json()["evidence_profile_enabled"] is False
    private_profile = client.get("/api/v1/profile", headers=headers).get_json()
    assert private_profile["stats"] is None
    assert "activity" not in private_profile
    assert "learning_checks" not in private_profile
    assert "evidence_totals" not in private_profile
    assert "reviews_due" not in private_profile
    assert "reviews_upcoming" not in private_profile
    assert private_profile["concept_evidence"] == []


def test_profile_export_serializes_postgres_timestamp_values(client, make_user, monkeypatch):
    headers, _ = make_user()
    timestamp = datetime(2026, 12, 17, 10, 30, tzinfo=timezone.utc)
    monkeypatch.setattr(
        "backend.api.profile_routes.student_profile.export_user_data",
        lambda user_id: {"data": {"created_at": timestamp}},
    )
    response = client.get("/api/v1/profile/export", headers=headers)
    assert response.status_code == 200
    assert json.loads(response.data)["data"]["created_at"] == "2026-12-17T10:30:00+00:00"
