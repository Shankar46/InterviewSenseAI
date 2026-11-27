# backend/services/career/roadmap_enrichment.py
import logging
import uuid
from typing import Any, Dict, List, Optional

from backend.career_assistant import _generate_plan
from backend.db import load_session_state
from backend.repositories import resource_repository
from backend.services.career.resource_discovery import discover_free_resources

logger = logging.getLogger(__name__)


def enrich_and_create_roadmap(
    user_id: int,
    role: str,
    level: str = "beginner",
    duration_days: int = 30,
    hours_per_day: str = "2",
    dsa_track: bool = True,
    chat_id: Optional[str] = None,
    api_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Generate curriculum days using existing AI planner, then enrich each day
    with verified free learning resources, concrete practice tasks, and assessments.
    """
    roadmap_id = f"roadmap_{uuid.uuid4().hex[:12]}"

    # Reuse the career chat's plan when its settings match, so the chat,
    # roadmap, and day assessments stay aligned.
    session_state = load_session_state(chat_id) if chat_id else None
    can_reuse_session_plan = (
        session_state
        and session_state.get("role") == role
        and session_state.get("level") == level
        and session_state.get("duration_days") == duration_days
        and session_state.get("dsa_track") == dsa_track
        and len(session_state.get("day_plan", [])) >= duration_days
    )

    # Step 1: Base plan generation. Fail clearly rather than persisting a
    # generic curriculum that looks like a successful personalized plan.
    if can_reuse_session_plan:
        raw_plan = session_state["day_plan"][:duration_days]
    else:
        raw_plan = _generate_plan(
            role=role,
            level=level,
            duration_days=duration_days,
            dsa_track=dsa_track,
            api_key=api_key,
        )

    # Step 2: Enrich each day
    enriched_days: List[Dict[str, Any]] = []
    for day_idx, p_day in enumerate(raw_plan, start=1):
        topic = p_day.get("topic") or f"Topic {day_idx}"
        focus = p_day.get("focus") or f"Core competencies of {topic}"

        # Discover verified free resources
        try:
            resources = discover_free_resources(topic, level=level, max_count=3)
        except Exception as e:
            logger.warning("Resource discovery failed for %s: %s", topic, e)
            resources = []

        objective = f"Master {topic}: {focus}"
        practice_task = f"Implement a complete, tested exercise demonstrating {topic} in an isolated environment."
        assessment = {
            "type": "quiz",
            "question_count": 5,
            "pass_score": 4,
            "milestone": (day_idx % 7 == 0),
        }
        completion_rule = "Review primary free resource, complete practice task, and pass the day quiz."

        enriched_days.append({
            "day": day_idx,
            "day_number": day_idx,
            "topic": topic,
            "objective": objective,
            "estimated_minutes": round(float(hours_per_day) * 60),
            "resources": resources,
            "practice_task": practice_task,
            "assessment": assessment,
            "completion_rule": completion_rule,
        })

    # Step 3: Persist roadmap and return
    config = {
        "cost_policy": "free_only",
        "max_resources_per_topic": 3,
        "hours_per_day": hours_per_day,
        "dsa_track": dsa_track,
    }

    created = resource_repository.create_roadmap(
        roadmap_id=roadmap_id,
        user_id=user_id,
        chat_id=chat_id,
        role=role,
        level=level,
        duration_days=duration_days,
        hours_per_day=hours_per_day,
        dsa_track="yes" if dsa_track else "no",
        config=config,
        days=enriched_days,
    )

    return created


def _build_default_plan(role: str, duration_days: int, dsa_track: bool) -> List[Dict[str, str]]:
    topics = [
        {"topic": f"{role} Environment & Core Syntax", "focus": "Tooling, setup, and language idioms"},
        {"topic": f"Data Structures & Collections in {role}", "focus": "Lists, dicts, memory layout, and hashing"},
        {"topic": "Control Flow, Functions & Scope", "focus": "Clean code, recursion, and argument passing"},
        {"topic": "Object-Oriented Design & Protocols", "focus": "Classes, polymorphism, and composition"},
        {"topic": "Algorithms: Searching & Sorting", "focus": "Binary search, quicksort, and Big-O analysis"},
        {"topic": "File I/O, Serialization & JSON", "focus": "Streaming, parsing, and data validation"},
        {"topic": "Weekly Milestone: Mock Technical Assessment", "focus": "Review and comprehensive coding evaluation"},
    ]
    plan = []
    for day in range(1, duration_days + 1):
        t = topics[(day - 1) % len(topics)]
        plan.append({
            "topic": f"Day {day}: {t['topic']}",
            "focus": t["focus"],
        })
    return plan
