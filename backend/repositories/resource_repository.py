# backend/repositories/resource_repository.py
import json
import logging
import re
import uuid
from urllib.parse import urlparse
from typing import Any, Dict, List, Optional
from backend.db import get_connection

logger = logging.getLogger(__name__)


def _resource_conflicts_with_day_topic(resource: Dict[str, Any], topic: str, role: str = "") -> bool:
    """Hide legacy persisted links that clearly belong to another subject."""
    topic_lower = f"{topic or ''} {role or ''}".lower()
    host = urlparse(resource.get("canonical_url") or "").hostname or ""
    provider = (resource.get("provider") or "").lower()
    title = (resource.get("title") or "").lower()
    searchable = f"{host} {provider} {title}"
    domains = {
        "python": ("python.org", "python"),
        "sql": ("postgresql.org", "kaggle.com/learn/sql", "postgresql", " sql"),
        "javascript": ("developer.mozilla.org", "javascript"),
        "java": ("dev.java", " java "),
        "c++": ("isocpp.org", "c++"),
    }
    topic_words = f" {re.sub(r'[^a-z0-9+#]+', ' ', topic_lower).strip()} "
    requested = [name for name in domains if f" {name} " in topic_words]
    for domain, indicators in domains.items():
        resource_is_domain = any(indicator in searchable for indicator in indicators)
        if resource_is_domain and (not requested or domain not in requested):
            return True
    return False


def upsert_learning_resource(
    canonical_url: str,
    title: str,
    provider: str,
    resource_type: str = "documentation",
    cost_type: str = "unknown",
    availability_status: str = "unchecked",
    level: str = "beginner",
    duration_minutes: int = 30,
    quality_score: float = 0.8,
    topic_tags: Optional[List[str]] = None,
    metadata: Optional[Dict[str, Any]] = None,
    conn: Optional[Any] = None,
) -> Dict[str, Any]:
    if conn is not None:
        return _upsert_resource_on_conn(
            conn, canonical_url, title, provider, resource_type, cost_type,
            availability_status, level, duration_minutes, quality_score, topic_tags, metadata
        )
    with get_connection() as c:
        return _upsert_resource_on_conn(
            c, canonical_url, title, provider, resource_type, cost_type,
            availability_status, level, duration_minutes, quality_score, topic_tags, metadata
        )


def _upsert_resource_on_conn(
    conn, canonical_url, title, provider, resource_type, cost_type,
    availability_status, level, duration_minutes, quality_score, topic_tags, metadata
) -> Dict[str, Any]:
    cur = conn.execute("SELECT * FROM learning_resources WHERE canonical_url = ?", (canonical_url,))
    existing = cur.fetchone()
    if existing:
        res_id = existing["id"]
        conn.execute(
            """
            UPDATE learning_resources
            SET title = ?, provider = ?, resource_type = ?, cost_type = ?,
                availability_status = ?, level = ?, duration_minutes = ?,
                quality_score = ?, topic_tags = ?, metadata_json = ?
            WHERE id = ?
            """,
            (
                title,
                provider,
                resource_type,
                cost_type,
                availability_status,
                level,
                duration_minutes,
                quality_score,
                json.dumps(topic_tags or []),
                json.dumps(metadata or {}),
                res_id,
            ),
        )
    else:
        res_id = f"res_{uuid.uuid4().hex[:12]}"
        conn.execute(
            """
            INSERT INTO learning_resources (
                id, canonical_url, title, provider, resource_type, cost_type,
                availability_status, level, duration_minutes, quality_score,
                topic_tags, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                res_id,
                canonical_url,
                title,
                provider,
                resource_type,
                cost_type,
                availability_status,
                level,
                duration_minutes,
                quality_score,
                json.dumps(topic_tags or []),
                json.dumps(metadata or {}),
            ),
        )
    return get_resource_by_id(res_id, conn=conn)


def get_resource_by_id(resource_id: str, conn: Optional[Any] = None) -> Optional[Dict[str, Any]]:
    if conn is not None:
        cur = conn.execute("SELECT * FROM learning_resources WHERE id = ?", (resource_id,))
        row = cur.fetchone()
        if not row:
            return None
        data = dict(row)
        try:
            data["topic_tags"] = json.loads(data.get("topic_tags") or "[]")
        except Exception:
            data["topic_tags"] = []
        try:
            data["metadata"] = json.loads(data.get("metadata_json") or "{}")
        except Exception:
            data["metadata"] = {}
        return data

    with get_connection() as c:
        return get_resource_by_id(resource_id, conn=c)


def find_resources(
    topic_keywords: List[str],
    level: Optional[str] = None,
    cost_type: str = "free",
    availability_status: str = "available",
    limit: int = 5,
) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        cur = conn.execute(
            """
            SELECT * FROM learning_resources
            WHERE cost_type = ? AND availability_status = ?
            ORDER BY quality_score DESC
            """,
            (cost_type, availability_status),
        )
        rows = cur.fetchall()
        matched = []
        kw_set = {k.strip().lower() for k in topic_keywords if k.strip()}

        for r in rows:
            data = dict(r)
            try:
                tags = json.loads(data.get("topic_tags") or "[]")
            except Exception:
                tags = []
            title_lower = data.get("title", "").lower()
            tag_lower = {t.lower() for t in tags}
            # Match if any keyword is in tags or title
            is_match = any(k in title_lower or any(k in t for t in tag_lower) for k in kw_set)
            if not kw_set or is_match:
                if level and data.get("level") and data["level"].lower() != level.lower():
                    continue
                try:
                    data["topic_tags"] = tags
                    data["metadata"] = json.loads(data.get("metadata_json") or "{}")
                except Exception:
                    data["metadata"] = {}
                matched.append(data)
                if len(matched) >= limit:
                    break

        return matched


def create_roadmap(
    roadmap_id: str,
    user_id: int,
    chat_id: Optional[str],
    role: str,
    level: str,
    duration_days: int,
    hours_per_day: str,
    dsa_track: str,
    config: Dict[str, Any],
    days: List[Dict[str, Any]],
) -> Dict[str, Any]:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO roadmaps (
                id, user_id, chat_id, role, level, duration_days, hours_per_day, dsa_track, config_json, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'completed')
            """,
            (roadmap_id, user_id, chat_id, role, level, duration_days, hours_per_day, dsa_track, json.dumps(config)),
        )

        for d in days:
            day_id = f"day_{uuid.uuid4().hex[:12]}"
            day_num = d.get("day") or d.get("day_number", 1)
            topic = d.get("topic", "")
            objective = d.get("objective", "")
            estimated_minutes = d.get("estimated_minutes", 90)
            practice_task = d.get("practice_task", "")
            assessment = json.dumps(d.get("assessment", {}))
            content = json.dumps(d.get("content", {}))

            conn.execute(
                """
                INSERT INTO roadmap_days (
                    id, roadmap_id, day_number, topic, objective, estimated_minutes, practice_task, assessment_json, content_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (day_id, roadmap_id, day_num, topic, objective, estimated_minutes, practice_task, assessment, content),
            )

            # Link resources
            resources = d.get("resources", [])
            for rank_idx, res in enumerate(resources, start=1):
                res_obj = upsert_learning_resource(
                    canonical_url=res["url"],
                    title=res.get("title", topic),
                    provider=res.get("provider", "Official"),
                    resource_type=res.get("resource_type", "documentation"),
                    cost_type=res.get("cost", "unknown"),
                    availability_status=res.get("availability_status", "unchecked"),
                    level=res.get("level", level),
                    duration_minutes=res.get("duration_minutes", 30),
                    quality_score=res.get("quality_score", 0.9),
                    topic_tags=res.get("topic_tags", [topic]),
                    metadata={
                        "validation_scope": res.get("validation_scope", "url_syntax_and_domain_only"),
                        "last_checked": res.get("last_checked"),
                        "free_claim_verified": res.get("free_claim_verified", False),
                    },
                    conn=conn,
                )
                conn.execute(
                    """
                    INSERT INTO roadmap_day_resources (roadmap_day_id, resource_id, rank, is_primary)
                    VALUES (?, ?, ?, ?)
                    """,
                    (day_id, res_obj["id"], rank_idx, 1 if res.get("is_primary") else 0),
                )

    return get_roadmap(roadmap_id, user_id=user_id)


def get_roadmap(roadmap_id: str, user_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        if user_id is not None:
            cur = conn.execute("SELECT * FROM roadmaps WHERE id = ? AND user_id = ?", (roadmap_id, user_id))
        else:
            cur = conn.execute("SELECT * FROM roadmaps WHERE id = ?", (roadmap_id,))
        row = cur.fetchone()
        if not row:
            return None
        data = dict(row)
        try:
            data["config"] = json.loads(data.get("config_json") or "{}")
        except Exception:
            data["config"] = {}

        # Fetch days
        cur_days = conn.execute(
            "SELECT * FROM roadmap_days WHERE roadmap_id = ? ORDER BY day_number ASC",
            (roadmap_id,),
        )
        days = []
        for dr in cur_days.fetchall():
            d_dict = dict(dr)
            try:
                d_dict["assessment"] = json.loads(d_dict.get("assessment_json") or "{}")
            except Exception:
                d_dict["assessment"] = {}
            if not isinstance(d_dict["assessment"], dict):
                d_dict["assessment"] = {}
            if not d_dict["assessment"].get("questions"):
                # Upgrade roadmaps saved before versioned day quizzes existed.
                topic = d_dict.get("topic", "this lesson")
                objective = d_dict.get("objective", "")
                d_dict["assessment"] = {
                    "type": "short_answer",
                    "version": 1,
                    "question_count": 1,
                    "pass_score": 6,
                    "questions": [{
                        "id": f"day-{d_dict['day_number']}-v1-q1",
                        "prompt": f"Explain one key idea in {topic} and how you would apply it.",
                        "skill_tags": [topic],
                        "expected_evidence": objective,
                    }],
                    "milestone": False,
                }
                conn.execute(
                    "UPDATE roadmap_days SET assessment_json = ? WHERE id = ?",
                    (json.dumps(d_dict["assessment"]), d_dict["id"]),
                )
            try:
                d_dict["content"] = json.loads(d_dict.get("content_json") or "{}")
            except Exception:
                d_dict["content"] = {}
            d_dict["practice"] = d_dict["content"].get("practice", {
                "prompt": d_dict.get("practice_task", ""),
                "skill_tags": [d_dict.get("topic", "")],
                "difficulty": data.get("level", "beginner"),
                "expected_evidence": d_dict.get("objective", ""),
                "hints": [],
                "rubric": [],
            })
            d_dict["practice_attempts"] = _list_practice_attempts(
                conn, user_id, d_dict["id"]
            ) if user_id is not None else []

            # Fetch resources for this day
            cur_res = conn.execute(
                """
                SELECT r.*, rdr.rank, rdr.is_primary
                FROM learning_resources r
                JOIN roadmap_day_resources rdr ON r.id = rdr.resource_id
                WHERE rdr.roadmap_day_id = ?
                ORDER BY rdr.rank ASC
                """,
                (d_dict["id"],),
            )
            res_list = []
            for rr in cur_res.fetchall():
                r_dict = dict(rr)
                try:
                    r_dict["topic_tags"] = json.loads(r_dict.get("topic_tags") or "[]")
                except Exception:
                    r_dict["topic_tags"] = []
                try:
                    metadata = json.loads(r_dict.get("metadata_json") or "{}")
                except Exception:
                    metadata = {}
                if not isinstance(metadata, dict):
                    metadata = {}
                r_dict["metadata"] = metadata
                if not metadata.get("page_availability_checked"):
                    r_dict["availability_status"] = "unchecked"
                if not metadata.get("price_checked"):
                    r_dict["cost_type"] = "unknown"
                r_dict["is_primary"] = bool(r_dict.get("is_primary"))
                if _resource_conflicts_with_day_topic(r_dict, d_dict.get("topic", ""), data.get("role", "")):
                    continue
                # Older schemas assigned this timestamp on insert regardless of
                # whether a page was checked; do not expose that misleading value.
                r_dict.pop("access_verified_at", None)
                if user_id is not None:
                    prog = get_resource_progress(user_id, r_dict["id"], d_dict["id"])
                    r_dict["progress"] = prog
                res_list.append(r_dict)

            # Older saved roadmaps can contain several loosely matched links.
            # Keep the highest ranked non-conflicting resource as the one clear
            # recommendation; never let a stale unrelated link leak into the UI.
            res_list = res_list[:1]
            d_dict["resources"] = res_list
            d_dict["quiz_attempts"] = _list_quiz_attempts(
                conn, user_id, d_dict["id"]
            ) if user_id is not None else []
            if user_id is not None:
                required_resources = [r for r in res_list if r.get("is_primary")]
                practice_done = bool(d_dict["practice_attempts"])
                resource_done = all(r.get("progress", {}).get("status") == "completed" for r in required_resources)
                quiz_passed = any(attempt["passed"] for attempt in d_dict["quiz_attempts"])
                d_dict["completion"] = {
                    "practice_submitted": practice_done,
                    "required_resource_completed": resource_done,
                    "quiz_passed": quiz_passed,
                    "completed": practice_done and resource_done and quiz_passed,
                }
                d_dict["completion_rule"] = (
                    "Submit practice evidence, complete the recommended resource if one is provided, "
                    "and pass the day quiz."
                )
                d_dict["status"] = "completed" if d_dict["completion"]["completed"] else (
                    "in_progress" if practice_done or d_dict["quiz_attempts"] or any(
                        r.get("progress", {}).get("status") != "pending" for r in res_list
                    ) else "pending"
                )
            days.append(d_dict)

        data["days"] = days
        data["total_days"] = len(days)
        return data


def get_latest_roadmap_for_chat(chat_id: str, user_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id FROM roadmaps
            WHERE chat_id = ? AND user_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (chat_id, user_id),
        ).fetchone()
    if not row:
        return None
    return get_roadmap(row["id"], user_id=user_id)


def get_roadmap_day(roadmap_id: str, day_number: int, user_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    roadmap = get_roadmap(roadmap_id, user_id=user_id)
    if not roadmap:
        return None
    for d in roadmap.get("days", []):
        if d.get("day_number") == day_number:
            return d
    return None


def update_roadmap_day_schedule(
    roadmap_id: str, day_number: int, user_id: int, scheduled_date: Optional[str]
) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        updated = conn.execute(
            """UPDATE roadmap_days SET scheduled_date = ?
               WHERE roadmap_id = ? AND day_number = ?
                 AND roadmap_id IN (SELECT id FROM roadmaps WHERE user_id = ?)""",
            (scheduled_date, roadmap_id, day_number, user_id),
        )
        if updated.rowcount != 1:
            return None
    return get_roadmap_day(roadmap_id, day_number, user_id=user_id)


def _list_practice_attempts(conn, user_id: int, roadmap_day_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, submission_text, feedback, score, evaluation_status, created_at
        FROM roadmap_practice_attempts
        WHERE user_id = ? AND roadmap_day_id = ?
        ORDER BY id ASC
        """,
        (user_id, roadmap_day_id),
    ).fetchall()
    return [
        {
            "attempt_id": row["id"],
            "attempt_number": number,
            "submission_text": row["submission_text"],
            "feedback": row["feedback"],
            "score": row["score"],
            "created_at": row["created_at"],
            "status": row["evaluation_status"],
        }
        for number, row in enumerate(rows, start=1)
    ]


def create_practice_attempt(
    user_id: int, roadmap_day_id: str, submission_text: str, feedback: str, score: int
) -> Dict[str, Any]:
    with get_connection() as conn:
        inserted = conn.execute(
            """
            INSERT INTO roadmap_practice_attempts (
                user_id, roadmap_day_id, submission_text, feedback, score, evaluation_status
            ) VALUES (?, ?, ?, ?, ?, 'evaluated')
            RETURNING id
            """,
            (user_id, roadmap_day_id, submission_text, feedback, score),
        ).fetchone()
        attempt_id = inserted["id"]
        attempts = _list_practice_attempts(conn, user_id, roadmap_day_id)
    return next(attempt for attempt in attempts if attempt["attempt_id"] == attempt_id)


def _list_quiz_attempts(conn, user_id: int, roadmap_day_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, quiz_version, question_id, answer_text, feedback, score, passed, created_at
        FROM roadmap_quiz_attempts
        WHERE user_id = ? AND roadmap_day_id = ?
        ORDER BY id ASC
        """,
        (user_id, roadmap_day_id),
    ).fetchall()
    return [
        {
            "attempt_id": row["id"],
            "attempt_number": number,
            "quiz_version": row["quiz_version"],
            "question_id": row["question_id"],
            "answer_text": row["answer_text"],
            "feedback": row["feedback"],
            "score": row["score"],
            "passed": bool(row["passed"]),
            "created_at": row["created_at"],
        }
        for number, row in enumerate(rows, start=1)
    ]


def create_quiz_attempt(
    user_id: int,
    roadmap_day_id: str,
    quiz_version: int,
    question_id: str,
    answer_text: str,
    feedback: str,
    score: int,
    passed: bool,
) -> Dict[str, Any]:
    with get_connection() as conn:
        inserted = conn.execute(
            """
            INSERT INTO roadmap_quiz_attempts (
                user_id, roadmap_day_id, quiz_version, question_id,
                answer_text, feedback, score, passed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            RETURNING id
            """,
            (user_id, roadmap_day_id, quiz_version, question_id, answer_text, feedback, score, int(passed)),
        ).fetchone()
        attempt_id = inserted["id"]
        attempts = _list_quiz_attempts(conn, user_id, roadmap_day_id)
    return next(attempt for attempt in attempts if attempt["attempt_id"] == attempt_id)


def update_resource_progress(
    user_id: int, resource_id: str, roadmap_day_id: Optional[str], status: str
) -> Dict[str, Any]:
    with get_connection() as conn:
        cur = conn.execute(
            """
            SELECT * FROM resource_progress
            WHERE user_id = ? AND resource_id = ? AND (roadmap_day_id = ? OR (roadmap_day_id IS NULL AND ? IS NULL))
            """,
            (user_id, resource_id, roadmap_day_id, roadmap_day_id),
        )
        row = cur.fetchone()
        completed_at = "datetime('now')" if status == "completed" else "NULL"
        if row:
            if status == "completed":
                conn.execute(
                    """
                    UPDATE resource_progress
                    SET status = ?, completed_at = datetime('now')
                    WHERE id = ?
                    """,
                    (status, row["id"]),
                )
            else:
                conn.execute(
                    """
                    UPDATE resource_progress
                    SET status = ?, completed_at = NULL
                    WHERE id = ?
                    """,
                    (status, row["id"]),
                )
        else:
            if status == "completed":
                conn.execute(
                    """
                    INSERT INTO resource_progress (user_id, resource_id, roadmap_day_id, status, completed_at)
                    VALUES (?, ?, ?, ?, datetime('now'))
                    """,
                    (user_id, resource_id, roadmap_day_id, status),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO resource_progress (user_id, resource_id, roadmap_day_id, status)
                    VALUES (?, ?, ?, ?)
                    """,
                    (user_id, resource_id, roadmap_day_id, status),
                )
    return get_resource_progress(user_id, resource_id, roadmap_day_id)


def get_resource_progress(user_id: int, resource_id: str, roadmap_day_id: Optional[str]) -> Dict[str, Any]:
    with get_connection() as conn:
        cur = conn.execute(
            """
            SELECT * FROM resource_progress
            WHERE user_id = ? AND resource_id = ? AND (roadmap_day_id = ? OR (roadmap_day_id IS NULL AND ? IS NULL))
            """,
            (user_id, resource_id, roadmap_day_id, roadmap_day_id),
        )
        row = cur.fetchone()
        if row:
            return dict(row)
        return {"status": "pending", "completed_at": None}
