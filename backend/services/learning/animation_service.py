# backend/services/learning/animation_service.py
from typing import Any, Dict, List, Optional


def generate_animation(
    concept: Dict[str, Any],
    animation_type: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Generate an interactive, step-by-step browser animation specification for the given concept.
    The frontend renders this with interactive controls (play, pause, step, speed, reset).
    """
    title = concept.get("title", "Concept")
    definition = concept.get("definition", "")
    explanation = concept.get("explanation", "")
    key_points = concept.get("key_points", []) or ["Input Data", "Transformation", "Target Output"]
    example = concept.get("example", "")

    stages = []

    # Step 1: Input / Initialization
    stages.append({
        "step": 1,
        "title": "Initialization & Input State",
        "description": f"The system ingests initial parameters and prerequisites for {title}.",
        "active_element": "node-input",
        "state_badge": "Ingesting",
        "color": "#38bdf8",
        "visual_state": {
            "input_active": True,
            "processing_active": False,
            "output_active": False,
            "data_packets": [{"id": "p1", "label": "Params", "position": 10}],
            "status_text": "Parameters loaded into working memory.",
        },
    })

    # Step 2..N: Processing Key Points / Mechanics
    for idx, kp in enumerate(key_points[:3], start=2):
        stages.append({
            "step": idx,
            "title": f"Processing: {kp[:30]}",
            "description": f"Executing core transformational logic: {kp}. {explanation[:120]}...",
            "active_element": f"node-proc-{idx}",
            "state_badge": "Transforming",
            "color": "#818cf8",
            "visual_state": {
                "input_active": False,
                "processing_active": True,
                "output_active": False,
                "data_packets": [{"id": f"p{idx}", "label": f"State {idx-1}", "position": 30 + (idx * 20)}],
                "status_text": f"Applying {kp}",
            },
        })

    # Final Step: Resolution & Output
    final_step = len(stages) + 1
    stages.append({
        "step": final_step,
        "title": "Stabilized Result & Invariant Check",
        "description": f"Process completes with validated output. {example or 'Result confirmed.'}",
        "active_element": "node-output",
        "state_badge": "Completed",
        "color": "#34d399",
        "visual_state": {
            "input_active": False,
            "processing_active": False,
            "output_active": True,
            "data_packets": [{"id": "p_done", "label": "Verified Output", "position": 90}],
            "status_text": "Execution complete. Result ready.",
        },
    })

    return {
        "format": "animation",
        "animation_type": animation_type or "step_process",
        "title": title,
        "total_steps": len(stages),
        "default_interval_ms": 2000,
        "stages": stages,
        "interactive_controls": ["play", "pause", "step_next", "step_prev", "reset", "speed"],
    }
