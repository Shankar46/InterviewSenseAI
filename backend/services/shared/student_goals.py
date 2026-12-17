"""Learner-owned study goals, kept separate from scored learning evidence."""
import uuid
from typing import Any, Dict, List, Optional

from backend.db import get_connection


def list_goals(user_id: int) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT id, title, target_date, status, created_at, updated_at
               FROM student_learning_goals WHERE user_id = ?
               ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'paused' THEN 1 ELSE 2 END,
                        target_date IS NULL, target_date ASC, created_at DESC""",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def create_goal(user_id: int, title: str, target_date: Optional[str] = None) -> Dict[str, Any]:
    goal_id = f"goal_{uuid.uuid4().hex}"
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO student_learning_goals (id, user_id, title, target_date) VALUES (?, ?, ?, ?)",
            (goal_id, user_id, title, target_date),
        )
        row = conn.execute(
            """SELECT id, title, target_date, status, created_at, updated_at
               FROM student_learning_goals WHERE id = ? AND user_id = ?""",
            (goal_id, user_id),
        ).fetchone()
    return dict(row)


def update_goal(user_id: int, goal_id: str, *, status: Optional[str] = None, title: Optional[str] = None, target_date: Optional[str] = None, update_target_date: bool = False) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM student_learning_goals WHERE id = ? AND user_id = ?",
            (goal_id, user_id),
        ).fetchone()
        if not row:
            return None
        if status is not None:
            conn.execute(
                "UPDATE student_learning_goals SET status = ?, updated_at = datetime('now') WHERE id = ? AND user_id = ?",
                (status, goal_id, user_id),
            )
        if title is not None:
            conn.execute(
                "UPDATE student_learning_goals SET title = ?, updated_at = datetime('now') WHERE id = ? AND user_id = ?",
                (title, goal_id, user_id),
            )
        if update_target_date:
            conn.execute(
                "UPDATE student_learning_goals SET target_date = ?, updated_at = datetime('now') WHERE id = ? AND user_id = ?",
                (target_date, goal_id, user_id),
            )
        updated = conn.execute(
            """SELECT id, title, target_date, status, created_at, updated_at
               FROM student_learning_goals WHERE id = ? AND user_id = ?""",
            (goal_id, user_id),
        ).fetchone()
    return dict(updated) if updated else None


def delete_goal(user_id: int, goal_id: str) -> bool:
    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM student_learning_goals WHERE id = ? AND user_id = ?",
            (goal_id, user_id),
        )
    return cursor.rowcount > 0
