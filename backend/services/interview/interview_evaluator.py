# backend/services/interview/interview_evaluator.py
import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator

from backend.generator import ask_json
from backend.utils import wrap_untrusted

class EvaluationSchema(BaseModel):
    score: int = Field(ge=0, le=10)
    correctness: int = Field(ge=0, le=10)
    depth: int = Field(ge=0, le=10)
    reasoning: int = Field(ge=0, le=10)
    clarity: int = Field(ge=0, le=10)
    communication: int = Field(ge=0, le=10)
    strengths: List[str] = Field(default_factory=list)
    gaps: List[str] = Field(default_factory=list)
    follow_up_needed: bool = False
    follow_up_reason: str = ""
    recommended_next_action: str = "CORE_QUESTION"
    mastery_delta: float = Field(default=0.0, ge=-0.5, le=0.5)

    @field_validator("score", "correctness", "depth", "reasoning", "clarity", "communication", mode="before")
    @classmethod
    def _coerce_int_score(cls, v):
        if isinstance(v, str):
            m = re.match(r"\s*(\d+(?:\.\d+)?)", v)
            if m:
                v = float(m.group(1))
        try:
            return max(0, min(10, round(float(v))))
        except Exception:
            return 6


def evaluate_candidate_answer(
    question_text: str,
    skill: str,
    answer_text: str,
    target_depth: str = "intermediate",
    api_key: Optional[str] = None,
    role: str = "Professional",
    company: str = "",
    domain: str = "it",
    round_type: str = "tech",
) -> Dict[str, Any]:
    """
    Evaluate candidate technical response across correctness, depth, reasoning, clarity, and communication.
    Returns structured evaluation with strengths, gaps, and mastery update delta.
    """
    clean_ans = (answer_text or "").strip()
    if not clean_ans or len(clean_ans) < 5:
        return {
            "score": 0,
            "correctness": 0,
            "depth": 0,
            "reasoning": 0,
            "clarity": 0,
            "communication": 0,
            "strengths": [],
            "gaps": ["No substantive response provided."],
            "follow_up_needed": True,
            "follow_up_reason": "Provide a basic definition or approach.",
            "recommended_next_action": "CLARIFY",
            "mastery_update": {"skill": skill, "delta": -0.1},
        }

    if round_type == "hr":
        criteria = (
            "Evaluate relevance and credibility of the example, depth of context/actions/impact, "
            "reasoning about choices and learning, clarity, and professional communication. "
            "Do not penalize the candidate for not using technical jargon."
        )
    elif domain == "non-it":
        criteria = (
            "Evaluate role-specific accuracy, depth of practical understanding, reasoning and trade-offs, "
            "clarity, and professional communication. Do not expect software-engineering details."
        )
    else:
        criteria = (
            "Evaluate technical accuracy, depth of mechanisms and edge cases, reasoning and trade-offs, "
            "clarity, and professional communication."
        )
    prompt = (
        "You are a fair, conversational interviewer. Evaluate only what the candidate said, not assumptions "
        "about them or knowledge of a company's private interview process.\n"
        f"Target role: {wrap_untrusted(role, 'ROLE')}\n"
        f"Company context: {wrap_untrusted(company or 'Not specified', 'COMPANY')}\n"
        f"Interview round: {'HR / managerial' if round_type == 'hr' else 'technical / functional'}\n"
        f"Domain: {domain}\n"
        f"Skill being evaluated: {skill} (Target Depth: {target_depth})\n"
        f"Evaluation focus: {criteria}\n\n"
        f"{wrap_untrusted(question_text, 'INTERVIEWER_QUESTION')}\n"
        f"{wrap_untrusted(clean_ans[:3000], 'CANDIDATE_ANSWER')}\n\n"
        "Evaluate the candidate's answer strictly and objectively on a 0-10 scale for correctness/relevance, "
        "depth, reasoning, clarity, and communication.\n"
        "Overall score is a weighted composite (0-10).\n"
        "Identify specific technical strengths and gaps.\n"
        "If score < 6 or if an important gap exists, set follow_up_needed=true with follow_up_reason.\n\n"
        "Respond with ONLY a JSON object in this format:\n"
        "{\n"
        '  "score": integer,\n'
        '  "correctness": integer,\n'
        '  "depth": integer,\n'
        '  "reasoning": integer,\n'
        '  "clarity": integer,\n'
        '  "communication": integer,\n'
        '  "strengths": [string, ...],\n'
        '  "gaps": [string, ...],\n'
        '  "follow_up_needed": boolean,\n'
        '  "follow_up_reason": string,\n'
        '  "recommended_next_action": "FOLLOW_UP" | "DEEP_DIVE" | "PRACTICAL_SCENARIO" | "MOVE_TO_NEXT_SKILL",\n'
        '  "mastery_delta": float (-0.2 to +0.2)\n'
        "}\n"
    )

    verdict = ask_json(
        [{"role": "user", "content": prompt}],
        EvaluationSchema,
        max_tokens=800,
        temperature=0.1,
        api_key=api_key,
    )
    data = verdict.model_dump()
    data["mastery_update"] = {"skill": skill, "delta": data.pop("mastery_delta", 0.05)}
    return data


def compute_updated_mastery(current_mastery: Optional[float], score_out_of_10: float, delta: float) -> float:
    """
    Deterministic scoring and progression policy.
    Combines prior mastery with new score and bounded delta.
    """
    normalized_score = max(0.0, min(1.0, score_out_of_10 / 10.0))
    if current_mastery is None:
        return max(0.0, min(1.0, round(normalized_score + delta, 2)))
    # Exponential moving average with alpha=0.6 for recent performance
    new_mastery = (0.4 * current_mastery) + (0.6 * normalized_score) + delta
    return max(0.0, min(1.0, round(new_mastery, 2)))
