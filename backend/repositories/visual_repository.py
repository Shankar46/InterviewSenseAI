# backend/repositories/visual_repository.py
import json
import logging
from typing import Any, Dict, List, Optional
from backend.db import get_connection

logger = logging.getLogger(__name__)


def create_visual_job(
    job_id: str,
    user_id: int,
    concept_id: str,
    visual_format: str,
    provider: str = "internal",
    options: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO visual_jobs (
                id, user_id, concept_id, format, provider, status, progress, stage, options_json
            ) VALUES (?, ?, ?, ?, ?, 'queued', 0, 'queued', ?)
            """,
            (job_id, user_id, concept_id, visual_format, provider, json.dumps(options or {})),
        )
    return get_visual_job(job_id, user_id=user_id)


def get_visual_job(job_id: str, user_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        if user_id is not None:
            cur = conn.execute("SELECT * FROM visual_jobs WHERE id = ? AND user_id = ?", (job_id, user_id))
        else:
            cur = conn.execute("SELECT * FROM visual_jobs WHERE id = ?", (job_id,))
        row = cur.fetchone()
        if not row:
            return None
        data = dict(row)
        try:
            data["options"] = json.loads(data.get("options_json") or "{}")
        except Exception:
            data["options"] = {}
        if data.get("result_visual_id"):
            data["asset"] = get_visual_asset(data["result_visual_id"])
        return data


def update_visual_job(
    job_id: str,
    status: str,
    progress: int,
    stage: str,
    error_code: Optional[str] = None,
    result_visual_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE visual_jobs
            SET status = ?, progress = ?, stage = ?, error_code = ?, result_visual_id = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (status, progress, stage, error_code, result_visual_id, job_id),
        )
    return get_visual_job(job_id)


def find_active_job(concept_id: str, visual_format: str, user_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        cur = conn.execute(
            """
            SELECT * FROM visual_jobs
            WHERE concept_id = ? AND format = ? AND user_id = ?
              AND status IN ('queued', 'processing')
            ORDER BY created_at DESC LIMIT 1
            """,
            (concept_id, visual_format, user_id),
        )
        row = cur.fetchone()
        if not row:
            return None
        data = dict(row)
        try:
            data["options"] = json.loads(data.get("options_json") or "{}")
        except Exception:
            data["options"] = {}
        return data


def create_visual_asset(
    visual_id: str,
    concept_id: str,
    visual_format: str,
    asset_url: str,
    metadata: Optional[Dict[str, Any]] = None,
    status: str = "ready",
) -> Dict[str, Any]:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO visual_assets (id, concept_id, format, asset_url, metadata_json, status)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (visual_id, concept_id, visual_format, asset_url, json.dumps(metadata or {}), status),
        )
    return get_visual_asset(visual_id)


def get_visual_asset(visual_id: str, user_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        if user_id is not None:
            cur = conn.execute(
                """
                SELECT v.*, s.user_id
                FROM visual_assets v
                JOIN learning_concepts c ON v.concept_id = c.id
                JOIN learning_sessions s ON c.session_id = s.id
                WHERE v.id = ? AND s.user_id = ?
                """,
                (visual_id, user_id),
            )
        else:
            cur = conn.execute("SELECT * FROM visual_assets WHERE id = ?", (visual_id,))
        row = cur.fetchone()
        if not row:
            return None
        data = dict(row)
        try:
            data["metadata"] = json.loads(data.get("metadata_json") or "{}")
        except Exception:
            data["metadata"] = {}
        return data


def get_concept_visuals(concept_id: str, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        if user_id is not None:
            cur = conn.execute(
                """
                SELECT v.*, s.user_id
                FROM visual_assets v
                JOIN learning_concepts c ON v.concept_id = c.id
                JOIN learning_sessions s ON c.session_id = s.id
                WHERE v.concept_id = ? AND s.user_id = ?
                ORDER BY v.created_at DESC
                """,
                (concept_id, user_id),
            )
        else:
            cur = conn.execute(
                "SELECT * FROM visual_assets WHERE concept_id = ? ORDER BY created_at DESC",
                (concept_id,),
            )
        rows = cur.fetchall()
        result = []
        for r in rows:
            data = dict(r)
            try:
                data["metadata"] = json.loads(data.get("metadata_json") or "{}")
            except Exception:
                data["metadata"] = {}
            result.append(data)
        return result


def delete_visual_asset(visual_id: str, user_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute(
            """
            SELECT v.id FROM visual_assets v
            JOIN learning_concepts c ON v.concept_id = c.id
            JOIN learning_sessions s ON c.session_id = s.id
            WHERE v.id = ? AND s.user_id = ?
            """,
            (visual_id, user_id),
        )
        if not cur.fetchone():
            return False
        conn.execute("DELETE FROM visual_assets WHERE id = ?", (visual_id,))
        return True


def fail_stale_visual_jobs(max_age_minutes: int = 30) -> int:
    """Expose abandoned worker jobs as failed after a worker restart."""
    age = max(5, min(int(max_age_minutes), 24 * 60))
    with get_connection() as conn:
        cur = conn.execute(
            """UPDATE visual_jobs
               SET status = 'failed', progress = 0, stage = 'worker_restarted',
                   error_code = 'WORKER_RESTARTED', updated_at = datetime('now')
               WHERE status IN ('queued', 'processing')
                 AND updated_at < datetime('now', ?)""",
            (f"-{age} minutes",),
        )
        return cur.rowcount
