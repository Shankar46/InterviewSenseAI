# backend/services/learning/video_service.py
import abc
import json
import logging
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)


class VideoProvider(abc.ABC):
    @abc.abstractmethod
    def create_job(self, storyboard: List[Dict[str, Any]], narration_script: str, options: Dict[str, Any]) -> str:
        raise NotImplementedError

    @abc.abstractmethod
    def get_job_status(self, provider_job_id: str) -> Dict[str, Any]:
        raise NotImplementedError

    @abc.abstractmethod
    def get_result(self, provider_job_id: str) -> Dict[str, Any]:
        raise NotImplementedError


class NarratedExplainerVideoProvider(VideoProvider):
    """
    Local narrated-slide package provider with a synchronized text script and WebVTT captions.
    It does not synthesize or store audio; browsers may read each scene using speech synthesis.
    """
    def __init__(self):
        self._jobs: Dict[str, Dict[str, Any]] = {}

    def create_job(self, storyboard: List[Dict[str, Any]], narration_script: str, options: Dict[str, Any]) -> str:
        provider_id = f"prov_{uuid.uuid4().hex[:12]}"
        total_seconds = sum(scene.get("duration_seconds", 15) for scene in storyboard)
        self._jobs[provider_id] = {
            "status": "processing",
            "progress": 20,
            "stage": "generating_visuals",
            "storyboard": storyboard,
            "narration": narration_script,
            "options": options,
            "total_seconds": total_seconds,
            "created_at": time.time(),
        }
        return provider_id

    def get_job_status(self, provider_job_id: str) -> Dict[str, Any]:
        job = self._jobs.get(provider_job_id)
        if not job:
            return {"status": "failed", "progress": 0, "error": "Job not found"}
        elapsed = time.time() - job["created_at"]
        if elapsed < 1.0:
            job["progress"] = 35
            job["stage"] = "generating_visuals"
        elif elapsed < 2.0:
            job["progress"] = 70
            job["stage"] = "generating_narration"
        else:
            job["progress"] = 100
            job["stage"] = "assembled"
            job["status"] = "completed"
        return job

    def get_result(self, provider_job_id: str) -> Dict[str, Any]:
        job = self._jobs.get(provider_job_id)
        if not job or job.get("status") != "completed":
            return {}
        vtt = _generate_vtt_captions(job["storyboard"])
        return {
            "format": "video",
            "playback_type": "narrated_slides",
            "duration_seconds": job["total_seconds"],
            "captions_vtt": vtt,
            "captions_enabled": bool(job["options"].get("captions", True)),
            "voiceover_enabled": bool(job["options"].get("voiceover", True)),
            "language": job["options"].get("language", "en"),
            "scenes": job["storyboard"],
            "narration_script": job["narration"],
            "playback_url": f"/api/v1/visuals/playback/{provider_job_id}",
        }


def _generate_vtt_captions(storyboard: List[Dict[str, Any]]) -> str:
    lines = ["WEBVTT", ""]
    current_time = 0.0
    for idx, scene in enumerate(storyboard, start=1):
        duration = float(scene.get("duration_seconds", 15))
        end_time = current_time + duration
        start_str = _format_vtt_timestamp(current_time)
        end_str = _format_vtt_timestamp(end_time)
        narration = scene.get("narration", "")
        lines.append(f"{idx}")
        lines.append(f"{start_str} --> {end_str}")
        lines.append(narration)
        lines.append("")
        current_time = end_time
    return "\n".join(lines)


def _format_vtt_timestamp(seconds: float) -> str:
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    millis = int((seconds - int(seconds)) * 1000)
    return f"{mins:02d}:{secs:02d}.{millis:03d}"


def build_storyboard_and_script(concept: Dict[str, Any], options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Decompose a concept into a 3-to-4 scene educational video storyboard with narration scripts.
    """
    title = concept.get("title", "Concept")
    definition = concept.get("definition", "")
    explanation = concept.get("explanation", "")
    key_points = concept.get("key_points", []) or ["Core Logic", "Application", "Summary"]
    example = concept.get("example", "")

    scenes = [
        {
            "scene_number": 1,
            "title": f"Introduction to {title}",
            "visual_type": "title_card",
            "heading": title,
            "subheading": definition,
            "narration": f"Welcome to this breakdown of {title}. At its core, {definition}",
            "duration_seconds": 15,
        },
        {
            "scene_number": 2,
            "title": "Mechanisms & Architecture",
            "visual_type": "diagram_flow",
            "heading": "How It Works",
            "subheading": explanation[:150],
            "key_takeaways": key_points[:3],
            "narration": f"Let us examine how {title} operates in practice. {explanation}",
            "duration_seconds": 30,
        },
        {
            "scene_number": 3,
            "title": "Real-World Application & Invariants",
            "visual_type": "example_card",
            "heading": "Production Case Study",
            "subheading": example or f"Practical deployment of {title}",
            "narration": f"In real-world engineering, {example or f'we apply {title} to achieve high reliability and clear architectural separation.'}",
            "duration_seconds": 25,
        },
        {
            "scene_number": 4,
            "title": "Summary & Next Steps",
            "visual_type": "summary_recap",
            "heading": "Mastery Checkpoint",
            "subheading": "Key takeaways successfully reviewed.",
            "narration": f"To recap: {title} requires understanding its fundamental invariants and practical constraints. You are ready to apply this concept.",
            "duration_seconds": 15,
        },
    ]

    requested_duration = int((options or {}).get("duration_seconds", 90))
    requested_duration = max(30, min(180, requested_duration))
    base_durations = [scene["duration_seconds"] for scene in scenes]
    base_total = sum(base_durations)
    allocated = [max(5, round(requested_duration * value / base_total)) for value in base_durations]
    allocated[-1] += requested_duration - sum(allocated)
    for scene, duration in zip(scenes, allocated):
        scene["duration_seconds"] = duration

    full_narration = " ".join(s["narration"] for s in scenes)
    return {"storyboard": scenes, "narration_script": full_narration}
