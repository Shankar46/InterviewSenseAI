from backend.db import get_connection


def test_clear_profile_evidence_deletes_assessments_but_preserves_learning_content(client, make_user):
    headers, _ = make_user()
    profile = client.get("/api/v1/profile", headers=headers).get_json()
    user_id = profile["profile"]["user_id"]
    chat_id = "clear_evidence_chat"

    with get_connection() as conn:
        conn.execute(
            "INSERT INTO learning_sessions (id, chat_id, user_id, topic, source_text) VALUES (?, ?, ?, ?, ?)",
            ("learn-clear-1", chat_id, user_id, "Python lists", "Student handout excerpt"),
        )
        conn.execute(
            "INSERT INTO learning_concepts (id, session_id, concept_key, title) VALUES (?, ?, ?, ?)",
            ("concept-clear-1", "learn-clear-1", "iteration", "List iteration"),
        )
        conn.execute(
            "INSERT INTO concept_progress (user_id, concept_id, status, mastery_score) VALUES (?, ?, 'completed', NULL)",
            (user_id, "concept-clear-1"),
        )
        conn.execute(
            """INSERT INTO concept_review_attempts
               (user_id, concept_id, answer_text, recall_rating, interval_days, next_due_at)
               VALUES (?, ?, ?, 'hard', 3, '2030-01-01 00:00:00')""",
            (user_id, "concept-clear-1", "A learner recall answer."),
        )
        conn.execute(
            "INSERT INTO roadmaps (id, user_id, role) VALUES (?, ?, ?)",
            ("roadmap-clear-1", user_id, "Python Developer"),
        )
        conn.execute(
            "INSERT INTO roadmap_days (id, roadmap_id, day_number, topic) VALUES (?, ?, 1, ?)",
            ("day-clear-1", "roadmap-clear-1", "List iteration"),
        )
        conn.execute(
            "INSERT INTO roadmap_practice_attempts (user_id, roadmap_day_id, submission_text) VALUES (?, ?, ?)",
            (user_id, "day-clear-1", "A practice answer."),
        )
        conn.execute(
            """INSERT INTO roadmap_quiz_attempts
               (user_id, roadmap_day_id, quiz_version, question_id, answer_text, feedback, score, passed)
               VALUES (?, ?, 1, 'q1', 'A quiz answer.', 'Feedback.', 6, 1)""",
            (user_id, "day-clear-1"),
        )
        conn.execute("INSERT INTO user_chats (chat_id, user_id) VALUES (?, ?)", (chat_id, user_id))
        conn.execute(
            "INSERT INTO interview_skill_scores (interview_id, skill) VALUES (?, ?)",
            (chat_id, "Problem solving"),
        )

    assert client.put("/api/v1/profile/consent", headers=headers, json={"enabled": True}).status_code == 200
    cleared = client.delete("/api/v1/profile/evidence", headers=headers)
    assert cleared.status_code == 200
    assert cleared.get_json()["evidence_profile_enabled"] is False
    assert cleared.get_json()["deleted"] == {
        "concept_recall_attempts": 1,
        "concept_progress_records": 1,
        "roadmap_practice_attempts": 1,
        "roadmap_quiz_attempts": 1,
        "interview_skill_evaluations": 1,
    }

    after = client.get("/api/v1/profile", headers=headers).get_json()
    assert after["evidence_profile_enabled"] is False
    assert after["stats"] is None
    with get_connection() as conn:
        lesson = conn.execute("SELECT source_text FROM learning_sessions WHERE id = ?", ("learn-clear-1",)).fetchone()
        roadmap = conn.execute("SELECT role FROM roadmaps WHERE id = ?", ("roadmap-clear-1",)).fetchone()
        assert lesson["source_text"] == "Student handout excerpt"
        assert roadmap["role"] == "Python Developer"
        for table in (
            "concept_review_attempts", "concept_progress",
            "roadmap_practice_attempts", "roadmap_quiz_attempts",
        ):
            remaining = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (user_id,)).fetchone()[0]
            assert remaining == 0, f"{table} should be erased by the account evidence clear action"
        remaining_scores = conn.execute(
            """SELECT COUNT(*) FROM interview_skill_scores s
               JOIN user_chats c ON c.chat_id = s.interview_id WHERE c.user_id = ?""",
            (user_id,),
        ).fetchone()[0]
        assert remaining_scores == 0
