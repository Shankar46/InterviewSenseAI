# backend/repositories/resource_repository.py
import json
import logging
import uuid
from typing import Any, Dict, List, Optional
from backend.db import get_connection

logger = logging.getLogger(__name__)


def upsert_learning_resource(
    canonical_url: str,
    title: str,
    provider: str,
    resource_type: str = "documentation",
    cost_type: str = "free",
    availability_status: str = "available",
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
                quality_score = ?, topic_tags = ?, metadata_json = ?,
                access_verified_at = datetime('now')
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
                    cost_type=res.get("cost", "free"),
                    level=res.get("level", level),
                    duration_minutes=res.get("duration_minutes", 30),
                    quality_score=res.get("quality_score", 0.9),
                    topic_tags=[topic],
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
            try:
                d_dict["content"] = json.loads(d_dict.get("content_json") or "{}")
            except Exception:
                d_dict["content"] = {}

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
                r_dict["is_primary"] = bool(r_dict.get("is_primary"))
                if user_id is not None:
                    prog = get_resource_progress(user_id, r_dict["id"], d_dict["id"])
                    r_dict["progress"] = prog
                res_list.append(r_dict)

            d_dict["resources"] = res_list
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
