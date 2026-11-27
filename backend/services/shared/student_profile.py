# backend/services/shared/student_profile.py
from typing import Any, Dict, List
from backend.db import get_connection, get_progress_stats, get_streak
from backend.repositories import competency_repository, learning_repository


def get_student_profile(user_id: int) -> Dict[str, Any]:
    """
    Unified learning profile linking concepts, roadmap progress, and interview skill competencies.
    """
    with get_connection() as conn:
        # User details
        u_cur = conn.execute("SELECT user_id, username, created_at FROM users WHERE user_id = ?", (user_id,))
        user_row = u_cur.fetchone()
        if not user_row:
            return {}

        # Concept progress count
        cp_cur = conn.execute(
            """
            SELECT status, COUNT(*) as count, AVG(mastery_score) as avg_mastery
            FROM concept_progress
            WHERE user_id = ?
            GROUP BY status
            """,
            (user_id,),
        )
        concept_stats = {r["status"]: r["count"] for r in cp_cur.fetchall()}
        completed_concepts = concept_stats.get("completed", 0)

        # Roadmap count
        rm_cur = conn.execute("SELECT COUNT(*) as count FROM roadmaps WHERE user_id = ?", (user_id,))
        roadmap_count = rm_cur.fetchone()["count"]

        # Interview scores
        iv_cur = conn.execute(
            """
            SELECT COUNT(DISTINCT interview_id) as total_interviews
            FROM interview_competencies
            WHERE interview_id IN (
                SELECT chat_id FROM user_chats WHERE user_id = ?
            )
            """,
            (user_id,),
        )
        interview_count = iv_cur.fetchone()["total_interviews"]

        return {
            "user_id": user_id,
            "username": user_row["username"],
            "member_since": user_row["created_at"],
            "stats": {
                "completed_concepts": completed_concepts,
                "active_roadmaps": roadmap_count,
                "completed_interviews": interview_count,
            },
        }
