"""Private, evidence-based learner profile and account data export."""
from typing import Any, Dict, List

from backend.db import get_connection
from backend.repositories import competency_repository, learning_repository


def set_profile_consent(user_id: int, enabled: bool) -> bool:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO learner_profile_preferences (user_id, evidence_profile_enabled)
            VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                evidence_profile_enabled = excluded.evidence_profile_enabled,
                updated_at = datetime('now')
            """,
            (user_id, 1 if enabled else 0),
        )
    return enabled


def clear_student_evidence(user_id: int) -> Dict[str, int]:
    """Delete assessment evidence used by profile analysis, preserving lesson and plan content."""
    with get_connection() as conn:
        counts = {}
        counts["concept_recall_attempts"] = conn.execute(
            "DELETE FROM concept_review_attempts WHERE user_id = ?", (user_id,)
        ).rowcount
        counts["concept_progress_records"] = conn.execute(
            "DELETE FROM concept_progress WHERE user_id = ?", (user_id,)
        ).rowcount
        counts["roadmap_practice_attempts"] = conn.execute(
            "DELETE FROM roadmap_practice_attempts WHERE user_id = ?", (user_id,)
        ).rowcount
        counts["roadmap_quiz_attempts"] = conn.execute(
            "DELETE FROM roadmap_quiz_attempts WHERE user_id = ?", (user_id,)
        ).rowcount
        counts["interview_skill_evaluations"] = conn.execute(
            """DELETE FROM interview_skill_scores
               WHERE interview_id IN (SELECT chat_id FROM user_chats WHERE user_id = ?)""",
            (user_id,),
        ).rowcount
        conn.execute(
            """UPDATE interview_competencies SET mastery_score = NULL
               WHERE interview_id IN (SELECT chat_id FROM user_chats WHERE user_id = ?)""",
            (user_id,),
        )
        conn.execute(
            """INSERT INTO learner_profile_preferences (user_id, evidence_profile_enabled)
               VALUES (?, 0)
               ON CONFLICT(user_id) DO UPDATE SET
                   evidence_profile_enabled = 0, updated_at = datetime('now')""",
            (user_id,),
        )
    return {key: max(0, int(value or 0)) for key, value in counts.items()}


def get_student_profile(user_id: int) -> Dict[str, Any]:
    with get_connection() as conn:
        user = conn.execute(
            "SELECT user_id, username, full_name, email, created_at FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if not user:
            return {}
        pref = conn.execute(
            "SELECT evidence_profile_enabled FROM learner_profile_preferences WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        consent = bool(pref and pref["evidence_profile_enabled"])
        result: Dict[str, Any] = {
            "profile": {
                "user_id": user["user_id"],
                "username": user["username"],
                "full_name": user["full_name"] or "",
                "email": user["email"] or "",
                "member_since": user["created_at"],
            },
            "evidence_profile_enabled": consent,
            "stats": None,
            "skills": [],
            "interviews": [],
            "concept_evidence": [],
        }
        if not consent:
            return result

        concept_rows = conn.execute(
            """SELECT status, COUNT(*) AS total
               FROM concept_progress WHERE user_id = ? GROUP BY status""",
            (user_id,),
        ).fetchall()
        concept_stats = {row["status"]: row["total"] for row in concept_rows}
        concept_evidence_rows = conn.execute(
            """SELECT c.id AS concept_id, c.title, s.topic, s.subject, cp.status,
                      cp.updated_at AS progress_updated_at
               FROM concept_progress cp
               JOIN learning_concepts c ON c.id = cp.concept_id
               JOIN learning_sessions s ON s.id = c.session_id AND s.user_id = cp.user_id
               WHERE cp.user_id = ?
               ORDER BY cp.updated_at DESC, c.title COLLATE NOCASE ASC LIMIT 100""",
            (user_id,),
        ).fetchall()
        concept_evidence = [dict(row) for row in concept_evidence_rows]
        evidence_by_concept = {row["concept_id"]: row for row in concept_evidence}
        recall_rows = conn.execute(
            """SELECT concept_id, answer_text, recall_rating, interval_days, next_due_at, created_at
               FROM (
                   SELECT concept_id, answer_text, recall_rating, interval_days, next_due_at, created_at,
                          ROW_NUMBER() OVER (PARTITION BY concept_id ORDER BY id DESC) AS attempt_rank
                   FROM concept_review_attempts
                   WHERE user_id = ? AND concept_id IN (
                       SELECT concept_id FROM concept_progress WHERE user_id = ?
                   )
               ) recent WHERE attempt_rank <= 3 ORDER BY created_at DESC""",
            (user_id, user_id),
        ).fetchall()
        recall_history: Dict[str, List[Dict[str, Any]]] = {}
        for recall in recall_rows:
            concept_id = recall["concept_id"]
            if concept_id not in evidence_by_concept:
                continue
            attempts = recall_history.setdefault(concept_id, [])
            if len(attempts) < 3:
                attempts.append(dict(recall))
        for item in concept_evidence:
            item["recall_attempts"] = recall_history.get(item["concept_id"], [])
            item["evidence_note"] = (
                "Self-reported recall is saved; it has not been independently graded."
                if item["recall_attempts"]
                else "Not enough recall evidence yet. This status records lesson progress only."
            )
        result["concept_evidence"] = concept_evidence

        roadmap_rows = conn.execute(
            "SELECT id FROM roadmaps WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()
        active_roadmaps = completed_roadmaps = 0
        for roadmap in roadmap_rows:
            days = conn.execute(
                "SELECT id FROM roadmap_days WHERE roadmap_id = ?",
                (roadmap["id"],),
            ).fetchall()
            if not days:
                active_roadmaps += 1
                continue
            all_complete = True
            for day in days:
                day_id = day["id"]
                practice_done = conn.execute(
                    "SELECT 1 FROM roadmap_practice_attempts WHERE user_id = ? AND roadmap_day_id = ? LIMIT 1",
                    (user_id, day_id),
                ).fetchone() is not None
                quiz_done = conn.execute(
                    "SELECT 1 FROM roadmap_quiz_attempts WHERE user_id = ? AND roadmap_day_id = ? AND passed = 1 LIMIT 1",
                    (user_id, day_id),
                ).fetchone() is not None
                required = conn.execute(
                    """SELECT r.id FROM roadmap_day_resources rdr
                       JOIN learning_resources r ON r.id = rdr.resource_id
                       WHERE rdr.roadmap_day_id = ? AND rdr.is_primary = 1""",
                    (day_id,),
                ).fetchall()
                resource_done = all(
                    conn.execute(
                        "SELECT 1 FROM resource_progress WHERE user_id = ? AND roadmap_day_id = ? AND resource_id = ? AND status = 'completed' LIMIT 1",
                        (user_id, day_id, resource["id"]),
                    ).fetchone() is not None
                    for resource in required
                )
                if not (practice_done and quiz_done and resource_done):
                    all_complete = False
                    break
            if all_complete:
                completed_roadmaps += 1
            else:
                active_roadmaps += 1

        result["stats"] = {
            "concepts_completed": concept_stats.get("completed", 0),
            "concepts_in_progress": concept_stats.get("in_progress", 0),
            "active_roadmaps": active_roadmaps,
            "completed_roadmaps": completed_roadmaps,
        }

        # A small, transparent activity series lets the dashboard show whether
        # evidence is accumulating over time without inventing a mastery trend.
        result["activity"] = [dict(row) for row in conn.execute(
            """SELECT day, SUM(items) AS items FROM (
                   SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS items
                   FROM roadmap_practice_attempts WHERE user_id = ? GROUP BY day
                   UNION ALL
                   SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS items
                   FROM roadmap_quiz_attempts WHERE user_id = ? GROUP BY day
                   UNION ALL
                   SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS items
                   FROM concept_review_attempts WHERE user_id = ? GROUP BY day
               ) WHERE day IS NOT NULL GROUP BY day ORDER BY day DESC LIMIT 14""",
            (user_id, user_id, user_id),
        ).fetchall()]
        result["learning_checks"] = [dict(row) for row in conn.execute(
            """SELECT * FROM (
                   SELECT a.created_at, d.topic, 'practice' AS evidence_type,
                          a.score, a.evaluation_status AS result_status,
                          (SELECT COUNT(*) FROM roadmap_practice_attempts prior
                           WHERE prior.user_id = a.user_id AND prior.roadmap_day_id = a.roadmap_day_id
                             AND prior.id <= a.id) AS attempt_number
                   FROM roadmap_practice_attempts a
                   JOIN roadmap_days d ON d.id = a.roadmap_day_id
                   JOIN roadmaps r ON r.id = d.roadmap_id AND r.user_id = a.user_id
                   WHERE a.user_id = ?
                   UNION ALL
                   SELECT q.created_at, d.topic, 'quiz' AS evidence_type,
                          q.score, CASE WHEN q.passed = 1 THEN 'passed' ELSE 'retry' END AS result_status,
                          (SELECT COUNT(*) FROM roadmap_quiz_attempts prior
                           WHERE prior.user_id = q.user_id AND prior.roadmap_day_id = q.roadmap_day_id
                             AND prior.question_id = q.question_id AND prior.quiz_version = q.quiz_version
                             AND prior.id <= q.id) AS attempt_number
                   FROM roadmap_quiz_attempts q
                   JOIN roadmap_days d ON d.id = q.roadmap_day_id
                   JOIN roadmaps r ON r.id = d.roadmap_id AND r.user_id = q.user_id
                   WHERE q.user_id = ?
               ) ORDER BY created_at DESC LIMIT 30""",
            (user_id, user_id),
        ).fetchall()]
        result["evidence_totals"] = {
            "practice_attempts": conn.execute("SELECT COUNT(*) FROM roadmap_practice_attempts WHERE user_id = ?", (user_id,)).fetchone()[0],
            "quiz_attempts": conn.execute("SELECT COUNT(*) FROM roadmap_quiz_attempts WHERE user_id = ?", (user_id,)).fetchone()[0],
            "concepts_completed": conn.execute("SELECT COUNT(*) FROM concept_progress WHERE user_id = ? AND status = 'completed'", (user_id,)).fetchone()[0],
            "recall_attempts": conn.execute("SELECT COUNT(*) FROM concept_review_attempts WHERE user_id = ?", (user_id,)).fetchone()[0],
        }

    result["reviews_due"] = learning_repository.list_due_concept_reviews(user_id, limit=12)
    result["reviews_upcoming"] = learning_repository.list_upcoming_concept_reviews(user_id, limit=12)
    interviews = competency_repository.get_user_interview_history(user_id)
    result["interviews"] = interviews
    skills: Dict[str, Dict[str, Any]] = {}
    with get_connection() as conn:
        practices = conn.execute(
            """SELECT d.topic, COUNT(*) AS total FROM roadmap_practice_attempts a
               JOIN roadmap_days d ON d.id = a.roadmap_day_id
               JOIN roadmaps r ON r.id = d.roadmap_id
               WHERE a.user_id = ? AND r.user_id = ? GROUP BY d.topic""",
            (user_id, user_id),
        ).fetchall()
        for row in practices:
            skills.setdefault(row["topic"], {"practice_submissions": 0, "quiz_scores": [], "interview_scores": []})["practice_submissions"] += row["total"]
        quizzes = conn.execute(
            """SELECT d.topic, q.score FROM roadmap_quiz_attempts q
               JOIN roadmap_days d ON d.id = q.roadmap_day_id
               JOIN roadmaps r ON r.id = d.roadmap_id
               WHERE q.user_id = ? AND r.user_id = ?""",
            (user_id, user_id),
        ).fetchall()
        for row in quizzes:
            skills.setdefault(row["topic"], {"practice_submissions": 0, "quiz_scores": [], "interview_scores": []})["quiz_scores"].append(float(row["score"]))
    for interview in interviews:
        # Interview reports are evidence only for sessions owned through this user's chats.
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT s.skill, s.correctness, s.depth, s.reasoning, s.clarity, s.communication
                   FROM interview_skill_scores s
                   JOIN user_chats c ON c.chat_id = s.interview_id
                   WHERE c.user_id = ? AND s.interview_id = ?""",
                (user_id, interview["interview_id"]),
            ).fetchall()
        for row in rows:
            scores = [float(row[key]) for key in ("correctness", "depth", "reasoning", "clarity", "communication")]
            skills.setdefault(row["skill"], {"practice_submissions": 0, "quiz_scores": [], "interview_scores": []})["interview_scores"].append(round(sum(scores) / len(scores), 1))
    result["skills"] = []
    for skill, evidence in sorted(skills.items()):
        scores = evidence["quiz_scores"] + evidence["interview_scores"]
        result["skills"].append({
            "skill": skill,
            "practice_submissions": evidence["practice_submissions"],
            "quiz_attempts": len(evidence["quiz_scores"]),
            "interview_evaluations": len(evidence["interview_scores"]),
            "evidence_count": len(scores),
            "quiz_average_score": round(sum(evidence["quiz_scores"]) / len(evidence["quiz_scores"]), 1) if evidence["quiz_scores"] else None,
            "interview_average_score": round(sum(evidence["interview_scores"]) / len(evidence["interview_scores"]), 1) if evidence["interview_scores"] else None,
        })
    if result.get("reviews_due"):
        due = result["reviews_due"][0]
        result["next_action"] = {
            "title": f"Review {due['title']}",
            "reason": (
                f"Your last self-rating makes this recall check due. Topic: {due['topic']}."
                if due.get("recall_rating")
                else f"This lesson is marked complete but has no saved recall answer yet. Topic: {due['topic']}."
            ),
            "basis": (
                "your saved recall rating and review date"
                if due.get("recall_rating") else "lesson progress; no recall attempt recorded"
            ),
        }
    elif result.get("reviews_upcoming"):
        upcoming = result["reviews_upcoming"][0]
        result["next_action"] = {
            "title": f"Next review: {upcoming['title']}",
            "reason": f"A recall check is scheduled for {str(upcoming['due_at'])[:10]} based on your last self-rating.",
            "basis": "your saved recall rating and review date",
        }
    elif (result.get("evidence_totals", {}).get("practice_attempts", 0)
          and not result.get("evidence_totals", {}).get("quiz_attempts", 0)):
        result["next_action"] = {
            "title": "Add a quick knowledge check",
            "reason": "You have practice work saved. A short quiz can add a separate check of what you can recall.",
            "basis": "recorded practice submissions",
        }
    elif result.get("evidence_totals", {}).get("quiz_attempts", 0):
        result["next_action"] = {
            "title": "Continue with a new practice question",
            "reason": "Your saved quiz attempts are shown below. Try a new question to add another comparable result.",
            "basis": "recorded quiz attempts",
        }
    elif any(item["interview_evaluations"] for item in result["skills"]):
        result["next_action"] = {
            "title": "Continue interview practice",
            "reason": "Your saved interview evaluations are shown by skill. A new answer will create a separate comparison point.",
            "basis": "recorded interview evaluations",
        }
    elif result.get("stats", {}).get("concepts_completed", 0) or result.get("stats", {}).get("concepts_in_progress", 0):
        result["next_action"] = {
            "title": "Try a short recall check",
            "reason": "You have lesson progress saved, but no recall answer yet to show what you can bring back from memory.",
            "basis": "lesson progress only; no recall answer recorded",
        }
    else:
        result["next_action"] = {
            "title": "Start with one short lesson",
            "reason": "There is not enough saved learning evidence to identify a strength or gap yet.",
            "basis": "no recorded learning evidence",
        }
    return result


def export_user_data(user_id: int) -> Dict[str, Any]:
    """Export account-owned rows; deliberately excludes password/session secrets."""
    with get_connection() as conn:
        user = conn.execute(
            "SELECT user_id, username, full_name, email, phone, created_at FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if not user:
            return {}
        chats = [row["chat_id"] for row in conn.execute(
            "SELECT chat_id FROM user_chats WHERE user_id = ? ORDER BY chat_id", (user_id,)
        ).fetchall()]
        chat_tables = {
            "messages": "chat_id", "progress": "chat_id", "notifications": "chat_id",
            "course_sessions": "chat_id", "interview_sessions": "chat_id", "interview_qa": "chat_id",
        }
        data: Dict[str, Any] = {"account": dict(user), "chats": chats, "records": {}}
        for table, user_column in {
            "learning_sessions": "user_id", "concept_progress": "user_id", "visual_jobs": "user_id",
            "roadmaps": "user_id", "resource_progress": "user_id",
            "roadmap_practice_attempts": "user_id", "roadmap_quiz_attempts": "user_id",
            "shared_key_usage": "user_id", "concept_review_attempts": "user_id",
            "student_learning_goals": "user_id",
        }.items():
            data["records"][table] = [dict(row) for row in conn.execute(
                f"SELECT * FROM {table} WHERE {user_column} = ?", (user_id,)
            ).fetchall()]
        if chats:
            placeholders = ",".join("?" for _ in chats)
            for table, chat_column in chat_tables.items():
                data["records"][table] = [dict(row) for row in conn.execute(
                    f"SELECT * FROM {table} WHERE {chat_column} IN ({placeholders})", chats
                ).fetchall()]
            for table in ("interview_profiles", "interview_competencies", "interview_question_events", "interview_skill_scores"):
                data["records"][table] = [dict(row) for row in conn.execute(
                    f"SELECT * FROM {table} WHERE interview_id IN ({placeholders})", chats
                ).fetchall()]
        else:
            for table in (*chat_tables, "interview_profiles", "interview_competencies", "interview_question_events", "interview_skill_scores"):
                data["records"][table] = []
        session_ids = [row["id"] for row in data["records"]["learning_sessions"]]
        roadmap_ids = [row["id"] for row in data["records"]["roadmaps"]]
        if session_ids:
            marks = ",".join("?" for _ in session_ids)
            data["records"]["learning_concepts"] = [dict(row) for row in conn.execute(
                f"SELECT * FROM learning_concepts WHERE session_id IN ({marks})", session_ids
            ).fetchall()]
            concept_ids = [row["id"] for row in data["records"]["learning_concepts"]]
            if concept_ids:
                concept_marks = ",".join("?" for _ in concept_ids)
                data["records"]["visual_assets"] = [dict(row) for row in conn.execute(
                    f"SELECT * FROM visual_assets WHERE concept_id IN ({concept_marks})", concept_ids
                ).fetchall()]
            else:
                data["records"]["visual_assets"] = []
        else:
            data["records"].update({"learning_concepts": [], "visual_assets": []})
        if roadmap_ids:
            marks = ",".join("?" for _ in roadmap_ids)
            data["records"]["roadmap_days"] = [dict(row) for row in conn.execute(
                f"SELECT * FROM roadmap_days WHERE roadmap_id IN ({marks})", roadmap_ids
            ).fetchall()]
            day_ids = [row["id"] for row in data["records"]["roadmap_days"]]
            if day_ids:
                day_marks = ",".join("?" for _ in day_ids)
                links = [dict(row) for row in conn.execute(
                    f"SELECT * FROM roadmap_day_resources WHERE roadmap_day_id IN ({day_marks})", day_ids
                ).fetchall()]
                data["records"]["roadmap_day_resources"] = links
                resource_ids = sorted({row["resource_id"] for row in links})
                if resource_ids:
                    resource_marks = ",".join("?" for _ in resource_ids)
                    data["records"]["learning_resources"] = [dict(row) for row in conn.execute(
                        f"SELECT * FROM learning_resources WHERE id IN ({resource_marks})", resource_ids
                    ).fetchall()]
                else:
                    data["records"]["learning_resources"] = []
            else:
                data["records"].update({"roadmap_day_resources": [], "learning_resources": []})
        else:
            data["records"].update({"roadmap_days": [], "roadmap_day_resources": [], "learning_resources": []})
        data["records"]["learner_profile_preferences"] = [dict(row) for row in conn.execute(
            "SELECT evidence_profile_enabled, updated_at FROM learner_profile_preferences WHERE user_id = ?",
            (user_id,),
        ).fetchall()]
        return {"export_version": 1, "exported_at": _utc_now(), "data": data}


def _utc_now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()
