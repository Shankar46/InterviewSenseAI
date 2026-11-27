# backend/services/learning/concept_extractor.py
import logging
import re
from typing import Any, Dict, List, Optional

from backend.generator import ask_json
from backend.llm_errors import LLMError
from backend.services.learning.concept_schema import ConceptSchema, LearningSessionSchema
from backend.services.learning.visual_planner import plan_visual
from backend.utils import wrap_untrusted

logger = logging.getLogger(__name__)


def extract_concepts(
    topic: str,
    subject: str,
    notes: str,
    source_text: Optional[str] = None,
    api_key: Optional[str] = None,
) -> LearningSessionSchema:
    """
    Extract structured educational concepts with learning objectives,
    explanations, and visual recommendations from generated notes and source material.
    """
    notes_clean = (notes or "").strip()
    source_clean = (source_text or "")[:4000].strip()

    prompt = (
        "You are an expert curriculum designer and EdTech architect.\n"
        "Your task is to decompose the following study material into 3 to 8 distinct, "
        "foundational concepts that a student needs to master.\n\n"
        f"{wrap_untrusted(topic, 'TOPIC')}\n"
        f"{wrap_untrusted(subject or 'Computer Science', 'SUBJECT')}\n"
        f"{wrap_untrusted(notes_clean[:5000], 'STUDY_NOTES')}\n"
    )
    if source_clean:
        prompt += f"{wrap_untrusted(source_clean, 'SOURCE_TEXT')}\n"

    prompt += (
        "\nReturn ONLY a JSON object strictly matching this schema:\n"
        "{\n"
        '  "topic": string,\n'
        '  "subject": string,\n'
        '  "concepts": [\n'
        "    {\n"
        '      "concept_id": "concept_001",\n'
        '      "title": string,\n'
        '      "order": integer (1-indexed),\n'
        '      "definition": string (crisp 1-2 sentence core definition),\n'
        '      "explanation": string (clear conceptual mechanism),\n'
        '      "key_points": [string, ...],\n'
        '      "example": string (concrete practical example),\n'
        '      "prerequisites": [string, ...],\n'
        '      "learning_objective": string,\n'
        '      "difficulty": "beginner" | "intermediate" | "advanced",\n'
        '      "estimated_minutes": integer (5 to 30),\n'
        '      "visual_recommendation": {\n'
        '        "recommended": ["diagram" | "animation" | "video"],\n'
        '        "video_worthwhile": boolean,\n'
        '        "reason": string,\n'
        '        "estimated_video_seconds": integer,\n'
        '        "generation_priority": "low" | "medium" | "high"\n'
        "      }\n"
        "    }\n"
        "  ]\n"
        "}\n"
    )

    try:
        session_schema = ask_json(
            [{"role": "user", "content": prompt}],
            LearningSessionSchema,
            max_tokens=2500,
            temperature=0.2,
            api_key=api_key,
        )
        # Refine recommendations with deterministic planner to enforce consistency
        for c in session_schema.concepts:
            ref_rec = plan_visual(c.title, c.definition, c.explanation, c.key_points)
            if not c.visual_recommendation.reason:
                c.visual_recommendation = ref_rec
            else:
                # Keep LLM reasoning if valid, but ensure valid recommended types
                if not c.visual_recommendation.recommended:
                    c.visual_recommendation.recommended = ref_rec.recommended
        return session_schema

    except Exception as exc:
        logger.warning("LLM concept extraction unavailable or failed (%s). Using deterministic extractor.", exc)
        return _extract_concepts_fallback(topic, subject, notes_clean)


def _extract_concepts_fallback(topic: str, subject: str, notes: str) -> LearningSessionSchema:
    """
    High-reliability deterministic concept extraction from notes markdown.
    Ensures students never hit a dead end if LLM call is throttled.
    """
    raw_sections = re.split(r"\n#{1,3}\s+", notes)
    concepts: List[ConceptSchema] = []
    order = 1

    for section in raw_sections:
        lines = [ln.strip() for ln in section.split("\n") if ln.strip()]
        if not lines:
            continue
        header = lines[0]
        # Ignore meta headers like Introduction or Conclusion if other content exists
        body_lines = lines[1:]
        body = " ".join(body_lines)
        if len(body) < 20:
            continue

        bullets = [ln.lstrip("*-•123456789. ") for ln in body_lines if ln.startswith(("-", "*", "•", "1.", "2."))]
        definition = bullets[0] if bullets else (body[:150] + "...")
        explanation = body[:400]
        key_points = bullets[:4] if bullets else ["Core principle of " + header, "Applied in technical implementations"]

        rec = plan_visual(header, definition, explanation, key_points)

        concepts.append(
            ConceptSchema(
                concept_id=f"concept_{order:03d}",
                title=header[:60],
                order=order,
                definition=definition[:300],
                explanation=explanation[:800],
                key_points=key_points,
                example=f"Applying {header} in production environments.",
                prerequisites=[topic] if order > 1 else ["Fundamental understanding"],
                learning_objective=f"Master the mechanics and practical application of {header}.",
                difficulty="beginner" if order <= 2 else ("intermediate" if order <= 4 else "advanced"),
                estimated_minutes=max(5, min(25, len(body.split()) // 20)),
                visual_recommendation=rec,
            )
        )
        order += 1
        if len(concepts) >= 8:
            break

    # If markdown headers didn't yield at least 2 concepts, create structured concepts from topic
    if len(concepts) < 2:
        concepts = [
            ConceptSchema(
                concept_id="concept_001",
                title=f"{topic} Fundamentals",
                order=1,
                definition=f"Core definition and governing mechanisms of {topic}.",
                explanation=f"{topic} forms a foundational principle in {subject}. It enables systematic problem solving and efficient computation.",
                key_points=[f"Primary architecture of {topic}", f"Operational constraints and invariants", f"Real-world utility in {subject}"],
                example=f"Standard implementation of {topic} in modern software systems.",
                prerequisites=["Foundational domain knowledge"],
                learning_objective=f"Understand the theoretical and practical basis of {topic}.",
                difficulty="beginner",
                estimated_minutes=8,
                visual_recommendation=plan_visual(f"{topic} Fundamentals", "Core definition", "Explanation", []),
            ),
            ConceptSchema(
                concept_id="concept_002",
                title=f"{topic} Architecture & Workflow",
                order=2,
                definition=f"The structured execution pipeline and state transitions of {topic}.",
                explanation=f"A step-by-step breakdown of how {topic} operates under standard workflows.",
                key_points=["Initialization and input ingestion", "State processing and transformations", "Output delivery and boundary validation"],
                example=f"Tracing an end-to-end request through {topic}.",
                prerequisites=[f"{topic} Fundamentals"],
                learning_objective=f"Trace and execute processes utilizing {topic}.",
                difficulty="intermediate",
                estimated_minutes=12,
                visual_recommendation=plan_visual(f"{topic} Architecture", "Process flow", "Step-by-step workflow", ["process"]),
            ),
            ConceptSchema(
                concept_id="concept_003",
                title=f"{topic} Optimization & Trade-offs",
                order=3,
                definition=f"Performance characteristics, edge cases, and architectural trade-offs in {topic}.",
                explanation=f"Analyzing space-time complexity, scalability bottlenecks, and engineering best practices for {topic}.",
                key_points=["Time and space complexity bounds", "Concurrency and scaling considerations", "Failure modes and mitigation strategies"],
                example=f"Refactoring a high-load service using {topic} patterns.",
                prerequisites=[f"{topic} Architecture & Workflow"],
                learning_objective=f"Evaluate trade-offs and diagnose bottlenecks when applying {topic}.",
                difficulty="advanced",
                estimated_minutes=15,
                visual_recommendation=plan_visual(f"{topic} Optimization", "Complex analysis", "Scalability trade-offs", ["complex", "architecture"]),
            ),
        ]

    return LearningSessionSchema(topic=topic, subject=subject or "Computer Science", concepts=concepts)
