# backend/services/shared/job_queue.py
import concurrent.futures
import logging
import os
import threading
import threading
import time
import uuid
from typing import Any, Callable, Dict, Optional

from backend.repositories import visual_repository
from backend.services.learning.diagram_service import generate_diagram
from backend.services.learning.animation_service import generate_animation
from backend.services.learning.video_service import (
    NarratedExplainerVideoProvider,
    build_storyboard_and_script,
)

logger = logging.getLogger(__name__)

_executor = concurrent.futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="VisualJobWorker")
_video_provider = NarratedExplainerVideoProvider()
_MAX_OUTSTANDING_JOBS = max(4, int(os.getenv("VISUAL_MAX_OUTSTANDING_JOBS", "20")))
_job_slots = threading.BoundedSemaphore(_MAX_OUTSTANDING_JOBS)


class VisualQueueFull(Exception):
    """Raised when the bounded visual worker queue has no capacity."""


def enqueue_visual_job(
    user_id: int,
    concept: Dict[str, Any],
    visual_format: str,
    options: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Enqueue an asynchronous visual generation job.
    Returns the created visual_job record.
    """
    concept_id = concept["concept_id"]
    job_id = f"visualjob_{uuid.uuid4().hex[:12]}"

    if not _job_slots.acquire(blocking=False):
        raise VisualQueueFull("Visual generation is busy; retry shortly.")

    try:
        job = visual_repository.create_visual_job(
            job_id=job_id,
            user_id=user_id,
            concept_id=concept_id,
            visual_format=visual_format,
            provider="internal",
            options=options or {},
        )
        # Release only when the running or queued future finishes.
        future = _executor.submit(_process_visual_job, job_id, user_id, concept, visual_format, options or {})
        future.add_done_callback(lambda _future: _job_slots.release())
        return job
    except Exception:
        _job_slots.release()
        raise


def _process_visual_job(
    job_id: str,
    user_id: int,
    concept: Dict[str, Any],
    visual_format: str,
    options: Dict[str, Any],
):
    try:
        concept_id = concept["concept_id"]
        visual_repository.update_visual_job(job_id, status="processing", progress=15, stage="initializing")

        if visual_format == "diagram":
            visual_repository.update_visual_job(job_id, status="processing", progress=50, stage="rendering_diagram")
            diagram_data = generate_diagram(concept, diagram_type=options.get("diagram_type"))
            visual_id = f"visual_{uuid.uuid4().hex[:12]}"
            visual_asset = visual_repository.create_visual_asset(
                visual_id=visual_id,
                concept_id=concept_id,
                visual_format="diagram",
                asset_url=f"/api/v1/visuals/{visual_id}",
                metadata=diagram_data,
            )
            visual_repository.update_visual_job(
                job_id, status="completed", progress=100, stage="completed", result_visual_id=visual_id
            )

        elif visual_format == "animation":
            visual_repository.update_visual_job(job_id, status="processing", progress=50, stage="generating_animation_states")
            anim_data = generate_animation(concept, animation_type=options.get("animation_type"))
            visual_id = f"visual_{uuid.uuid4().hex[:12]}"
            visual_asset = visual_repository.create_visual_asset(
                visual_id=visual_id,
                concept_id=concept_id,
                visual_format="animation",
                asset_url=f"/api/v1/visuals/{visual_id}",
                metadata=anim_data,
            )
            visual_repository.update_visual_job(
                job_id, status="completed", progress=100, stage="completed", result_visual_id=visual_id
            )

        elif visual_format == "video":
            visual_repository.update_visual_job(job_id, status="processing", progress=25, stage="generating_storyboard")
            storyboard_pkg = build_storyboard_and_script(concept, options)
            time.sleep(0.5)

            visual_repository.update_visual_job(job_id, status="processing", progress=60, stage="generating_narration")
            prov_job_id = _video_provider.create_job(
                storyboard_pkg["storyboard"], storyboard_pkg["narration_script"], options
            )
            time.sleep(1.0)

            visual_repository.update_visual_job(job_id, status="processing", progress=85, stage="assembling_video")
            result = _video_provider.get_result(prov_job_id)

            visual_id = f"visual_{uuid.uuid4().hex[:12]}"
            visual_asset = visual_repository.create_visual_asset(
                visual_id=visual_id,
                concept_id=concept_id,
                visual_format="video",
                asset_url=result.get("playback_url", f"/api/v1/visuals/{visual_id}"),
                metadata=result,
            )
            visual_repository.update_visual_job(
                job_id, status="completed", progress=100, stage="completed", result_visual_id=visual_id
            )
        else:
            raise ValueError(f"Unknown visual format: {visual_format}")

    except Exception as exc:
        logger.exception("Failed to execute visual job %s: %s", job_id, exc)
        visual_repository.update_visual_job(
            job_id, status="failed", progress=0, stage="failed", error_code="GENERATION_FAILED"
        )
