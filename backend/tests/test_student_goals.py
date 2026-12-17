import json

from backend.db import get_connection


def test_student_goal_crud_is_private_and_included_in_export(client, make_user):
    owner, _ = make_user()
    other, _ = make_user()

    assert client.get("/api/v1/profile/goals").status_code == 401
    created = client.post(
        "/api/v1/profile/goals", headers=owner,
        json={"title": "Build a Python portfolio app", "target_date": "2027-03-15"},
    )
    assert created.status_code == 201
    goal = created.get_json()["goal"]
    assert goal["status"] == "active"
    assert goal["target_date"] == "2027-03-15"

    own_list = client.get("/api/v1/profile/goals", headers=owner).get_json()["goals"]
    assert [item["id"] for item in own_list] == [goal["id"]]
    assert client.get("/api/v1/profile/goals", headers=other).get_json()["goals"] == []

    invalid = client.post(
        "/api/v1/profile/goals", headers=owner,
        json={"title": "Learn Python", "target_date": "2027-02-30"},
    )
    assert invalid.status_code == 422

    updated = client.patch(
        f"/api/v1/profile/goals/{goal['id']}", headers=owner,
        json={"status": "paused", "target_date": None},
    )
    assert updated.status_code == 200
    assert updated.get_json()["goal"]["status"] == "paused"
    assert updated.get_json()["goal"]["target_date"] is None
    assert client.patch(
        f"/api/v1/profile/goals/{goal['id']}", headers=other,
        json={"status": "completed"},
    ).status_code == 404
    assert client.delete(f"/api/v1/profile/goals/{goal['id']}", headers=other).status_code == 404

    exported = client.get("/api/v1/profile/export", headers=owner)
    assert exported.status_code == 200
    body = json.loads(exported.data)
    exported_goals = body["data"]["records"]["student_learning_goals"]
    assert len(exported_goals) == 1
    assert exported_goals[0]["title"] == "Build a Python portfolio app"

    assert client.delete(f"/api/v1/profile/goals/{goal['id']}", headers=owner).status_code == 200
    assert client.get("/api/v1/profile/goals", headers=owner).get_json()["goals"] == []


def test_clearing_assessment_evidence_preserves_student_goals(client, make_user):
    headers, _ = make_user()
    profile = client.get("/api/v1/profile", headers=headers).get_json()
    user_id = profile["profile"]["user_id"]
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO student_learning_goals (id, user_id, title) VALUES (?, ?, ?)",
            ("goal-preserve-on-clear", user_id, "Finish the course project"),
        )
    response = client.delete("/api/v1/profile/evidence", headers=headers)
    assert response.status_code == 200
    goals = client.get("/api/v1/profile/goals", headers=headers).get_json()["goals"]
    assert [goal["id"] for goal in goals] == ["goal-preserve-on-clear"]
