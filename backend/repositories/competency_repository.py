# backend/repositories/competency_repository.py
import json
import logging
import uuid
from typing import Any, Dict, List, Optional
from backend.db import get_connection

logger = logging.getLogger(__name__)


def reset_interview(interview_id: str) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM interview_question_events WHERE interview_id = ?", (interview_id,))
        conn.execute("DELETE FROM interview_skill_scores WHERE interview_id = ?", (interview_id,))
        conn.execute("DELETE FROM interview_competencies WHERE interview_id = ?", (interview_id,))
        conn.execute("DELETE FROM interview_profiles WHERE interview_id = ?", (interview_id,))


def save_interview_profile(
    interview_id: str,
    role: str,
    company: str,
    job_description: str,
    domain: str,
    round_type: str,
    difficulty: str,
) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO interview_profiles (
                interview_id, role, company, job_description, domain, round_type, difficulty
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(interview_id) DO UPDATE SET
                role = excluded.role,
                company = excluded.company,
                job_description = excluded.job_description,
                domain = excluded.domain,
                round_type = excluded.round_type,
                difficulty = excluded.difficulty,
                updated_at = datetime('now')
            """,
            (interview_id, role, company, job_description, domain, round_type, difficulty),
        )


def get_interview_profile(interview_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM interview_profiles WHERE interview_id = ?",
            (interview_id,),
        ).fetchone()
        return dict(row) if row else None


def get_user_interview_history(user_id: int, limit: int = 20) -> List[Dict[str, Any]]:
    """Return score summaries for only the current user's interview chats."""
    with get_connection() as conn:
        profiles = conn.execute(
            """
            SELECT p.interview_id, p.role, p.company, p.round_type, p.updated_at
            FROM interview_profiles p
            JOIN user_chats uc ON uc.chat_id = p.interview_id
            WHERE uc.user_id = ?
            ORDER BY p.updated_at DESC, p.interview_id DESC
            LIMIT ?
            """,
            (user_id, max(1, min(int(limit), 50))),
        ).fetchall()

    history = []
    for profile_row in profiles:
        profile = dict(profile_row)
        events = get_question_events(profile["interview_id"])
        evaluations = [event.get("evaluation") or {} for event in events]
        evaluations = [evaluation for evaluation in evaluations if evaluation.get("score") is not None]
        if not evaluations:
            continue
        profile["answer_count"] = len(evaluations)
        profile["average_score"] = round(sum(float(item["score"]) for item in evaluations) / len(evaluations), 1)
        profile["status"] = "completed" if events and all(event.get("answer_text") for event in events) else "in_progress"
        history.append(profile)
    return history


def save_competencies(interview_id: str, competencies: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        # Clear existing competencies for this interview if re-initialized
        conn.execute("DELETE FROM interview_competencies WHERE interview_id = ?", (interview_id,))
        for comp in competencies:
            comp_id = comp.get("id") or f"comp_{uuid.uuid4().hex[:12]}"
            skill = comp.get("skill", "")
            importance = float(comp.get("importance", 1.0))
            source = json.dumps(comp.get("source", []))
            target_depth = comp.get("target_depth", "intermediate")
            mastery = comp.get("mastery_score")
            conn.execute(
                """
                INSERT INTO interview_competencies (
                    id, interview_id, skill, importance, source_json, target_depth, mastery_score
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (comp_id, interview_id, skill, importance, source, target_depth, mastery),
            )
    return get_competencies(interview_id)


def get_competencies(interview_id: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cur = conn.execute(
            "SELECT * FROM interview_competencies WHERE interview_id = ? ORDER BY importance DESC",
            (interview_id,),
        )
        rows = cur.fetchall()
        result = []
        for r in rows:
            data = dict(r)
            try:
                data["source"] = json.loads(data.get("source_json") or "[]")
            except Exception:
                data["source"] = []
            result.append(data)
        return result


def record_question_event(
    interview_id: str,
    question_id: str,
    skill: str,
    question_type: str,
    question_text: str,
    parent_question_id: Optional[str] = None,
) -> int:
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO interview_question_events (
                interview_id, question_id, skill, question_type, parent_question_id, question_text
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (interview_id, question_id, skill, question_type, parent_question_id, question_text),
        )
        return cur.lastrowid


def record_answer_and_evaluation(
    interview_id: str,
    question_id: str,
    answer_text: str,
    evaluation: Dict[str, Any],
) -> bool:
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE interview_question_events
            SET answer_text = ?, evaluation_json = ?
            WHERE interview_id = ? AND question_id = ?
            """,
            (answer_text, json.dumps(evaluation), interview_id, question_id),
        )
        return True


def get_question_events(interview_id: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cur = conn.execute(
            "SELECT * FROM interview_question_events WHERE interview_id = ? ORDER BY id ASC",
            (interview_id,),
        )
        rows = cur.fetchall()
        result = []
        for r in rows:
            data = dict(r)
            try:
                data["evaluation"] = json.loads(data.get("evaluation_json") or "{}")
            except Exception:
                data["evaluation"] = {}
            result.append(data)
        return result


def update_skill_score(
    interview_id: str,
    skill: str,
    correctness: float,
    depth: float,
    reasoning: float,
    clarity: float,
    communication: float,
) -> Dict[str, Any]:
    with get_connection() as conn:
        cur = conn.execute(
            "SELECT * FROM interview_skill_scores WHERE interview_id = ? AND skill = ?",
            (interview_id, skill),
        )
        row = cur.fetchone()
        if row:
            conn.execute(
                """
                UPDATE interview_skill_scores
                SET correctness = ?, depth = ?, reasoning = ?, clarity = ?, communication = ?, updated_at = datetime('now')
                WHERE interview_id = ? AND skill = ?
                """,
                (correctness, depth, reasoning, clarity, communication, interview_id, skill),
            )
        else:
            conn.execute(
                """
                INSERT INTO interview_skill_scores (
                    interview_id, skill, correctness, depth, reasoning, clarity, communication
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (interview_id, skill, correctness, depth, reasoning, clarity, communication),
            )
    return get_skill_score(interview_id, skill)


def get_skill_score(interview_id: str, skill: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cur = conn.execute(
            "SELECT * FROM interview_skill_scores WHERE interview_id = ? AND skill = ?",
            (interview_id, skill),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def get_all_skill_scores(interview_id: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cur = conn.execute(
            "SELECT * FROM interview_skill_scores WHERE interview_id = ? ORDER BY skill ASC",
            (interview_id,),
        )
        return [dict(r) for r in cur.fetchall()]


def update_competency_mastery(interview_id: str, skill: str, mastery_score: float) -> bool:
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE interview_competencies
            SET mastery_score = ?
            WHERE interview_id = ? AND skill = ?
            """,
            (mastery_score, interview_id, skill),
        )
        return True
