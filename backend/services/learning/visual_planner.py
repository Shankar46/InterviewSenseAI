# backend/services/learning/visual_planner.py
import re
from typing import Any, Dict, List
from backend.services.learning.concept_schema import VisualRecommendation

_HIERARCHY_KEYWORDS = {
    "hierarchy", "taxonom", "classification", "architecture", "relationship",
    "structure", "component", "entity", "schema", "model", "tree", "layer",
    "categories", "types", "comparison", "properties", "attribute"
}

_PROCESS_KEYWORDS = {
    "process", "algorithm", "flow", "lifecycle", "state", "step", "traversal",
    "loop", "execution", "pipeline", "sorting", "searching", "queue", "stack",
    "event", "transition", "transform", "pointer", "iteration", "recursion"
}

_COMPLEX_VIDEO_KEYWORDS = {
    "real-world", "case study", "spatial", "multi-stage", "distributed",
    "consensus", "neural network", "backpropagation", "quantum", "assembly",
    "end-to-end", "orchestration", "streaming", "concurrency", "tradeoff",
    "deep dive", "simulation", "mechanics", "hardware"
}


def plan_visual(concept_title: str, definition: str, explanation: str, key_points: List[str]) -> VisualRecommendation:
    """
    Deterministically classify concept characteristics and plan the recommended visual modalities.
    Checks whether video is genuinely worthwhile to avoid wasting generation resources.
    """
    text = f"{concept_title} {definition} {explanation} {' '.join(key_points)}".lower()

    has_hierarchy = any(kw in text for kw in _HIERARCHY_KEYWORDS)
    has_process = any(kw in text for kw in _PROCESS_KEYWORDS)
    has_complex = any(kw in text for kw in _COMPLEX_VIDEO_KEYWORDS)

    # Word count / depth estimation
    word_count = len(text.split())

    recommended = []
    video_worthwhile = False
    reason = ""
    estimated_seconds = 75
    generation_priority = "medium"

    if has_complex or (has_process and word_count > 120):
        video_worthwhile = True
        recommended = ["video", "animation", "diagram"]
        reason = (
            "This concept involves a multi-stage mechanism or comprehensive system architecture "
            "that benefits significantly from narrated audio and visual scene pacing."
        )
        estimated_seconds = min(180, max(90, word_count // 2))
        generation_priority = "high"
    elif has_process:
        video_worthwhile = False
        recommended = ["animation", "diagram"]
        reason = (
            "The ordered state transitions and step-by-step logic are explained most clearly "
            "through an interactive browser animation with step controls."
        )
        estimated_seconds = 60
        generation_priority = "medium"
    elif has_hierarchy:
        video_worthwhile = False
        recommended = ["diagram", "animation"]
        reason = (
            "The structural relationships, component boundaries, and hierarchies are "
            "ideal for a structured flow diagram or labelled mindmap."
        )
        estimated_seconds = 45
        generation_priority = "low"
    else:
        video_worthwhile = False
        recommended = ["diagram"]
        reason = (
            "A concise concept definition and labelled visual card provide instant clarity "
            "without requiring video overhead."
        )
        estimated_seconds = 40
        generation_priority = "low"

    return VisualRecommendation(
        recommended=recommended,
        video_worthwhile=video_worthwhile,
        reason=reason,
        estimated_video_seconds=estimated_seconds,
        generation_priority=generation_priority,
    )
