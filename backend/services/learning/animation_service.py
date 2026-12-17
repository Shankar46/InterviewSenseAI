# backend/services/learning/animation_service.py
import re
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
    example = concept.get("example", "")
    key_points = concept.get("key_points", []) or [explanation or definition or title]

    if "binary search" in f"{title} {definition} {explanation}".lower():
        demo = _binary_search_demo(title, definition, explanation, key_points, example)
        if demo:
            return demo

    stages = []

    # Step 1: Input / Initialization
    stages.append({
        "step": 1,
        "title": "Initialization & Input State",
            "description": f"Start with {title}. {definition}".strip(),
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
            "description": f"Step {idx - 1}: {kp}.",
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
        "text_alternative": (
            f"{title}. {definition} Steps: "
            + "; ".join(stage["description"] for stage in stages)
        ),
        "default_interval_ms": 2000,
        "stages": stages,
        "interactive_controls": ["play", "pause", "step_next", "step_prev", "reset", "speed"],
    }


def _binary_search_demo(title: str, definition: str, explanation: str, key_points: List[str], example: str):
    """Build an actual midpoint-by-midpoint trace when the concept gives an example."""
    source = " ".join([example, explanation, definition, *key_points])
    list_match = re.search(r"\[([^\]]+)\]", source)
    target_match = re.search(
        r"\b(?:find|locate|search(?:ing)?\s+for|target(?:\s+value)?(?:\s+is|\s*=)?)\s*(-?\d+)\b",
        source,
        re.IGNORECASE,
    )
    if not list_match or not target_match:
        return None
    try:
        values = [int(value.strip()) for value in list_match.group(1).split(",")]
    except ValueError:
        return None
    if not values or len(values) > 50 or values != sorted(values):
        return None

    target = int(target_match.group(1))
    low, high = 0, len(values) - 1
    stages = []

    def add_stage(stage_title, description, badge, mid=None, found=None):
        stage_number = len(stages) + 1
        stages.append({
            "step": stage_number,
            "title": stage_title,
            "description": description,
            "active_element": "binary-search-array",
            "state_badge": badge,
            "color": "#38bdf8" if found is None else "#34d399",
            "visual_state": {
                "kind": "binary_search",
                "values": values,
                "target": target,
                "low": low,
                "high": high,
                "mid": mid,
                "found_index": found,
                "status_text": description,
            },
        })

    add_stage(
        "Set the search range",
        f"Search for {target} in {values}. Start with indices 0 through {high}.",
        "Start",
    )
    found = None
    while low <= high:
        mid = (low + high) // 2
        value = values[mid]
        if value == target:
            low = high = mid
            found = mid
            description = f"Midpoint index {mid} contains {value}, which matches the target {target}. Found it."
            badge = "Found"
        elif target > value:
            old_low = low
            low = mid + 1
            description = (
                f"Midpoint index {mid} is {value}. Since {target} is greater than {value}, "
                f"discard indices {old_low} through {mid}. Search indices {low} through {high} next."
            )
            badge = "Discard lower half"
        else:
            old_high = high
            high = mid - 1
            description = (
                f"Midpoint index {mid} is {value}. Since {target} is less than {value}, "
                f"discard indices {mid} through {old_high}. Search indices {low} through {high} next."
            )
            badge = "Discard upper half"
        add_stage("Check the midpoint", description, badge, mid=mid, found=found)
        if found is not None:
            break

    if found is None:
        add_stage("Target not found", f"The search range is empty, so {target} is not in the sorted list.", "Not found")

    return {
        "format": "animation",
        "animation_type": "binary_search",
        "title": title,
        "total_steps": len(stages),
        "text_alternative": f"{title}. {definition} " + " ".join(stage["description"] for stage in stages),
        "default_interval_ms": 2200,
        "stages": stages,
        "interactive_controls": ["play", "pause", "step_next", "step_prev", "reset", "speed"],
    }
