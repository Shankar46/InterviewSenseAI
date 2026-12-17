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
            hours_per_day=hours_per_day,
        )

    # Step 2: Enrich each day
    enriched_days: List[Dict[str, Any]] = []
    for day_idx, p_day in enumerate(raw_plan, start=1):
        topic = p_day.get("topic") or f"Topic {day_idx}"
        focus = p_day.get("focus") or f"Core competencies of {topic}"

        # Discover verified free resources
        try:
            # One high-confidence primary recommendation is easier to trust
            # than a long list containing weak keyword matches.
            resources = discover_free_resources(topic, level=level, max_count=1)
        except Exception as e:
            logger.warning("Resource discovery failed for %s: %s", topic, e)
            resources = []

        objective = p_day.get("outcome") or f"By the end of this lesson, explain and apply: {topic}."
        practice_task = p_day.get("practice_task") or f"Complete one short exercise: {focus}"
        quiz_question = p_day.get("quiz_question") or (
            f"For {topic}, explain the core idea behind this task: {practice_task} "
            "What result would show your approach worked?"
        )
        assessment = {
            "type": "short_answer",
            "version": 1,
            "question_count": 1,
            "pass_score": 6,
            "questions": [{
                "id": f"day-{day_idx}-v1-q1",
                "prompt": quiz_question,
                "skill_tags": [topic],
                "expected_evidence": objective,
            }],
            "milestone": (day_idx % 7 == 0),
        }
        completion_rule = "Submit practice evidence, complete the recommended resource if one is provided, and pass the day quiz."
        practice = {
            "prompt": practice_task,
            "skill_tags": [topic],
            "difficulty": level,
            "expected_evidence": objective,
            "hints": [
                "Break the task into one small step you can demonstrate.",
                "Explain why your result meets the learning objective.",
            ],
            "rubric": [
                {"criterion": "Addresses the practice prompt", "points": 1},
                {"criterion": "Shows evidence of the learning objective", "points": 1},
                {"criterion": "Explains the reasoning or result clearly", "points": 1},
            ],
        }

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
            "content": {"practice": practice},
        })

    # Step 3: Persist roadmap and return
    config = {
        "cost_policy": "free_only",
        "max_resources_per_topic": 1,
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
