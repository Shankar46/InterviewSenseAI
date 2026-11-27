# backend/repositories/learning_repository.py
import json
import logging
import uuid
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
) -> Dict[str, Any]:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO learning_sessions (id, chat_id, user_id, topic, subject, mode, notes, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'completed')
            """,
            (session_id, chat_id, user_id, topic, subject, mode, notes),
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


def update_concept_progress(
    user_id: int, concept_id: str, status: str, mastery_score: Optional[float] = None
) -> Dict[str, Any]:
    with get_connection() as conn:
        cur = conn.execute(
            "SELECT * FROM concept_progress WHERE user_id = ? AND concept_id = ?",
            (user_id, concept_id),
        )
        existing = cur.fetchone()
        if existing:
            new_score = mastery_score if mastery_score is not None else existing["mastery_score"]
            conn.execute(
                """
                UPDATE concept_progress
                SET status = ?, mastery_score = ?, updated_at = datetime('now')
                WHERE user_id = ? AND concept_id = ?
                """,
                (status, new_score, user_id, concept_id),
            )
        else:
            conn.execute(
                """
                INSERT INTO concept_progress (user_id, concept_id, status, mastery_score)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, concept_id, status, mastery_score if mastery_score is not None else 0.0),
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
            return dict(row)
        return {"status": "not_started", "mastery_score": 0.0}
