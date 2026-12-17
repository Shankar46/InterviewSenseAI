# backend/repositories/learning_repository.py
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from backend.db import get_connection

logger = logging.getLogger(__name__)


def create_learning_session(
    session_id: str,
    chat_id: str,
    user_id: int,
    topic: str,
    subject: str,
    mode: str,
    notes: str,
    concepts: List[Dict[str, Any]],
    source_text: str = "",
) -> Dict[str, Any]:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO learning_sessions (id, chat_id, user_id, topic, subject, mode, notes, source_text, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'completed')
            """,
            (session_id, chat_id, user_id, topic, subject, mode, notes, source_text),
        )

        for idx, concept in enumerate(concepts, start=1):
            # Database IDs are server-owned; model keys can repeat per session.
            c_id = f"{session_id}_c{idx}_{uuid.uuid4().hex[:8]}"
            title = concept.get("title", f"Concept {idx}")
            key = concept.get("concept_key") or f"concept_{idx}"
            conn.execute(
                """
                INSERT INTO learning_concepts (id, session_id, concept_key, title, sort_order, content_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (c_id, session_id, key, title, idx, json.dumps(concept)),
            )

    return get_learning_session(session_id, user_id=user_id)


def get_learning_session(session_id: str, user_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        if user_id is not None:
            cur = conn.execute(
                "SELECT * FROM learning_sessions WHERE id = ? AND user_id = ?",
                (session_id, user_id),
            )
        else:
            cur = conn.execute("SELECT * FROM learning_sessions WHERE id = ?", (session_id,))
        row = cur.fetchone()
        if not row:
            return None
        sess = dict(row)
        sess["concepts"] = get_session_concepts(session_id, user_id=user_id)
        return sess


def get_latest_learning_session_for_chat(chat_id: str, user_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM learning_sessions WHERE chat_id = ? AND user_id = ? ORDER BY created_at DESC, id DESC LIMIT 1",
            (chat_id, user_id),
        ).fetchone()
    return get_learning_session(row["id"], user_id=user_id) if row else None


def get_session_concepts(session_id: str, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cur = conn.execute(
            "SELECT * FROM learning_concepts WHERE session_id = ? ORDER BY sort_order ASC",
            (session_id,),
        )
        rows = cur.fetchall()
        result = []
        for r in rows:
            data = dict(r)
            try:
                parsed = json.loads(data.get("content_json") or "{}")
            except Exception:
                parsed = {}
            parsed["concept_id"] = data["id"]
            parsed["session_id"] = data["session_id"]
            parsed["order"] = data["sort_order"]
            if user_id is not None:
                prog = get_concept_progress(user_id, data["id"])
                parsed["progress"] = prog
            result.append(parsed)
        return result


def get_concept(concept_id: str, user_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cur = conn.execute(
            """
            SELECT c.*, s.user_id, s.chat_id, s.topic as session_topic, s.subject as session_subject
            FROM learning_concepts c
            JOIN learning_sessions s ON c.session_id = s.id
            WHERE c.id = ?
            """,
            (concept_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        data = dict(row)
        if user_id is not None and data["user_id"] != user_id:
            return None
        try:
            parsed = json.loads(data.get("content_json") or "{}")
        except Exception:
            parsed = {}
        parsed["concept_id"] = data["id"]
        parsed["session_id"] = data["session_id"]
        parsed["order"] = data["sort_order"]
        parsed["user_id"] = data["user_id"]
        parsed["chat_id"] = data["chat_id"]
        if user_id is not None:
            parsed["progress"] = get_concept_progress(user_id, data["id"])
        return parsed


def update_concept_progress(user_id: int, concept_id: str, status: str) -> Dict[str, Any]:
    with get_connection() as conn:
        cur = conn.execute(
            "SELECT * FROM concept_progress WHERE user_id = ? AND concept_id = ?",
            (user_id, concept_id),
        )
        existing = cur.fetchone()
        if existing:
            conn.execute(
                """
                UPDATE concept_progress
                SET status = ?, updated_at = datetime('now')
                WHERE user_id = ? AND concept_id = ?
                """,
                (status, user_id, concept_id),
            )
        else:
            conn.execute(
                """
                INSERT INTO concept_progress (user_id, concept_id, status, mastery_score)
                VALUES (?, ?, ?, NULL)
                """,
                (user_id, concept_id, status),
            )
    return get_concept_progress(user_id, concept_id)


def get_concept_progress(user_id: int, concept_id: str) -> Dict[str, Any]:
    with get_connection() as conn:
        cur = conn.execute(
            "SELECT * FROM concept_progress WHERE user_id = ? AND concept_id = ?",
            (user_id, concept_id),
        )
        row = cur.fetchone()
        if row:
            progress = dict(row)
            # Legacy client-supplied values were never calibrated evidence.
            progress["mastery_score"] = None
            return progress
        return {"status": "not_started", "mastery_score": None}


def create_concept_review(user_id: int, concept_id: str, answer_text: str, recall_rating: str) -> Dict[str, Any]:
    """Persist a learner recall attempt and schedule the next review from their rating."""
    with get_connection() as conn:
        previous = conn.execute(
            "SELECT interval_days FROM concept_review_attempts WHERE user_id = ? AND concept_id = ? ORDER BY id DESC LIMIT 1",
            (user_id, concept_id),
        ).fetchone()
        prior_interval = int(previous["interval_days"]) if previous else 0
        if recall_rating == "again":
            interval_days = 1
        elif recall_rating == "hard":
            interval_days = 3
        else:
            interval_days = 7 if prior_interval < 3 else min(prior_interval * 2, 30)
        now = datetime.now(timezone.utc).replace(microsecond=0)
        next_due_at = (now + timedelta(days=interval_days)).strftime("%Y-%m-%d %H:%M:%S")
        cursor = conn.execute(
            """INSERT INTO concept_review_attempts
               (user_id, concept_id, answer_text, recall_rating, interval_days, next_due_at)
               VALUES (?, ?, ?, ?, ?, ?) RETURNING id""",
            (user_id, concept_id, answer_text, recall_rating, interval_days, next_due_at),
        ).fetchone()
        row_id = cursor["id"]
        conn.execute(
            """INSERT INTO concept_progress (user_id, concept_id, status, mastery_score)
               VALUES (?, ?, 'completed', NULL)
               ON CONFLICT(user_id, concept_id) DO UPDATE SET
                   status = 'completed', updated_at = datetime('now')""",
            (user_id, concept_id),
        )
        row = conn.execute("SELECT * FROM concept_review_attempts WHERE id = ?", (row_id,)).fetchone()
    return _serialize_review_dates(dict(row))


def list_due_concept_reviews(user_id: int, limit: int = 20) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT c.id AS concept_id, c.title, s.topic, s.chat_id,
                      last_review.recall_rating, last_review.created_at AS last_reviewed_at,
                      COALESCE(last_review.next_due_at, cp.updated_at) AS due_at
               FROM concept_progress cp
               JOIN learning_concepts c ON c.id = cp.concept_id
               JOIN learning_sessions s ON s.id = c.session_id AND s.user_id = cp.user_id
               LEFT JOIN concept_review_attempts last_review
                 ON last_review.id = (
                     SELECT MAX(r.id) FROM concept_review_attempts r
                     WHERE r.user_id = cp.user_id AND r.concept_id = cp.concept_id
                 )
               WHERE cp.user_id = ? AND cp.status = 'completed'
                 AND (last_review.id IS NULL OR last_review.next_due_at <= datetime('now'))
               ORDER BY due_at ASC, c.title COLLATE NOCASE ASC LIMIT ?""",
            (user_id, max(1, min(int(limit), 100))),
        ).fetchall()
    return [_serialize_review_dates(dict(row)) for row in rows]


def list_upcoming_concept_reviews(user_id: int, limit: int = 20) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT c.id AS concept_id, c.title, s.topic, s.chat_id,
                      last_review.recall_rating, last_review.created_at AS last_reviewed_at,
                      last_review.next_due_at AS due_at
               FROM concept_progress cp
               JOIN learning_concepts c ON c.id = cp.concept_id
               JOIN learning_sessions s ON s.id = c.session_id AND s.user_id = cp.user_id
               JOIN concept_review_attempts last_review
                 ON last_review.id = (
                     SELECT MAX(r.id) FROM concept_review_attempts r
                     WHERE r.user_id = cp.user_id AND r.concept_id = cp.concept_id
                 )
               WHERE cp.user_id = ? AND cp.status = 'completed'
                 AND last_review.next_due_at > datetime('now')
               ORDER BY last_review.next_due_at ASC, c.title COLLATE NOCASE ASC LIMIT ?""",
            (user_id, max(1, min(int(limit), 100))),
        ).fetchall()
    return [_serialize_review_dates(dict(row)) for row in rows]


def _serialize_review_dates(review: Dict[str, Any]) -> Dict[str, Any]:
    for field in ("created_at", "last_reviewed_at", "next_due_at", "due_at"):
        value = review.get(field)
        if hasattr(value, "isoformat"):
            review[field] = value.isoformat()
    return review
