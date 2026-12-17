# backend/services/learning/learning_service.py
import logging
import uuid
from typing import Any, Dict, List, Optional

from backend.generator import generate_notes
from backend.repositories import learning_repository, visual_repository
from backend.services.learning.concept_extractor import extract_concepts
from backend.services.shared.job_queue import enqueue_visual_job

logger = logging.getLogger(__name__)


def create_study_session(
    chat_id: str,
    user_id: int,
    topic: str,
    subject: str = "Computer Science",
    mode: str = "10 Marks",
    source_text: Optional[str] = None,
    notes_text: Optional[str] = None,
    api_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Generate exam-oriented notes, decompose into structured concepts with visual recommendations,
    and persist the session.
    """
    session_id = f"learn_{uuid.uuid4().hex[:12]}"

    # Step 1: Generate study notes
    notes = notes_text or generate_notes(
        user_input=topic,
        mode=mode,
        task="notes",
        file_text=source_text or "",
        api_key=api_key,
    )

    # Step 2: Extract concepts and visual planning
    session_schema = extract_concepts(
        topic=topic,
        subject=subject,
        notes=notes,
        source_text=source_text,
        api_key=api_key,
    )

    # Step 3: Persist session and concepts
    concepts_dicts = [c.model_dump() for c in session_schema.concepts]
    created = learning_repository.create_learning_session(
        session_id=session_id,
        chat_id=chat_id,
        user_id=user_id,
        topic=topic,
        subject=subject,
        mode=mode,
        notes=notes,
        source_text=source_text or "",
        concepts=concepts_dicts,
    )

    return {
        "session_id": session_id,
        "status": "completed",
        "notes": notes,
        "concept_count": len(created.get("concepts", [])),
        "concepts": created.get("concepts", []),
    }


def get_learning_session(session_id: str, user_id: int) -> Optional[Dict[str, Any]]:
    return learning_repository.get_learning_session(session_id, user_id=user_id)


def get_concept(concept_id: str, user_id: int) -> Optional[Dict[str, Any]]:
    return learning_repository.get_concept(concept_id, user_id=user_id)


def update_concept_progress(user_id: int, concept_id: str, status: str) -> Dict[str, Any]:
    return learning_repository.update_concept_progress(user_id, concept_id, status)


def submit_concept_review(user_id: int, concept_id: str, answer_text: str, recall_rating: str) -> Dict[str, Any]:
    return learning_repository.create_concept_review(user_id, concept_id, answer_text, recall_rating)


def get_due_concept_reviews(user_id: int) -> List[Dict[str, Any]]:
    return learning_repository.list_due_concept_reviews(user_id)


def request_visual(
    user_id: int,
    concept_id: str,
    visual_format: str,
    force_generation: bool = False,
    options: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Request a visual asset generation (diagram, animation, video).
    Enforces product policy: video requires confirmation if not recommended unless forced.
    """
    concept = learning_repository.get_concept(concept_id, user_id=user_id)
    if not concept:
        raise ValueError("Concept not found or access denied.")

    valid_formats = {"diagram", "animation", "video"}
    if visual_format not in valid_formats:
        raise ValueError(f"Invalid visual format '{visual_format}'. Must be one of {valid_formats}.")

    # Check existing completed visual asset for instant retrieval
    existing_assets = visual_repository.get_concept_visuals(concept_id, user_id=user_id)
    for a in existing_assets:
        if a.get("format") == visual_format and a.get("status") == "ready":
            return {
                "job_id": f"cached_{a['id']}",
                "concept_id": concept_id,
                "format": visual_format,
                "status": "completed",
                "message": "Asset ready from cache.",
                "visual_id": a["id"],
                "asset": a,
            }

    # Check recommendation policy
    rec = concept.get("visual_recommendation", {})
    if visual_format == "video" and not rec.get("video_worthwhile") and not force_generation:
        return {
            "status": "confirmation_required",
            "concept_id": concept_id,
            "format": "video",
            "message": "A diagram or animation may explain this concept more clearly. Create narrated slides anyway?",
            "recommendation_reason": rec.get("reason", "Video is not primary recommendation."),
        }

    # Idempotency check: see if an active job is already in flight
    active_job = visual_repository.find_active_job(concept_id, visual_format, user_id=user_id)
    if active_job:
        return {
            "job_id": active_job["id"],
            "concept_id": concept_id,
            "format": visual_format,
            "status": active_job["status"],
            "message": "Generation job already in progress.",
            "progress": active_job["progress"],
            "stage": active_job["stage"],
        }

    # Enqueue job
    job = enqueue_visual_job(
        user_id=user_id,
        concept=concept,
        visual_format=visual_format,
        options=options or {},
    )

    return {
        "job_id": job["id"],
        "concept_id": concept_id,
        "format": visual_format,
        "status": job["status"],
        "message": f"Your {visual_format} generation job has been queued.",
        "progress": 0,
        "stage": "queued",
    }
