# backend/api/interview_routes.py
import logging
from flask import Blueprint, jsonify, request
from pydantic import BaseModel, Field

from backend.auth import check_chat_auth, login_required
from backend.generator import ask_json
from backend.rate_limit import rate_limit
from backend.repositories import competency_repository
from backend.shared_key_quota import shared_key_daily_quota
from backend.services.interview.adaptive_engine import AdaptiveEngine
from backend.services.interview.competency_mapper import build_competency_profile
from backend.services.interview.interview_evaluator import (
    compute_updated_mastery,
    evaluate_candidate_answer,
)
from backend.utils import extract_text, wrap_untrusted

logger = logging.getLogger(__name__)
interview_v1_bp = Blueprint("interview_v1_bp", __name__, url_prefix="/api/v1/interviews")
_adaptive_engine = AdaptiveEngine()
_MAX_PROFILE_CHARS = 4000
_MAX_NAME_CHARS = 120


class GeneratedQuestion(BaseModel):
    question: str = Field(min_length=12, max_length=600)


def _read_text(data, key, default=""):
    value = data.get(key, default)
    if value is None:
        return default
    return value.strip() if isinstance(value, str) else None


def _generate_contextual_question(
    question,
    *,
    role,
    company,
    round_type="tech",
    job_description="",
    resume_text="",
    previous_question="",
    answer_text="",
    evaluation=None,
    api_key=None,
):
    gaps = (evaluation or {}).get("gaps", [])
    gap_text = "; ".join(gaps) if isinstance(gaps, list) else str(gaps)
    prompt = (
        "You are a warm, rigorous conversational interviewer. Generate exactly one short, spoken interview question. "
        "Use natural language, ask one thing at a time, and avoid multi-part checklists. "
        "Tailor it to the target role and supplied job description. Use the company name only as context; "
        "do not claim knowledge of internal interview processes or invent company-specific facts. "
        "Do not repeat the prior question. Return JSON with one string field named question.\n\n"
        f"Target role: {wrap_untrusted(role, 'ROLE')}\n"
        f"Company: {wrap_untrusted(company or 'Not specified', 'COMPANY')}\n"
        f"Interview round: {'HR / managerial' if round_type == 'hr' else 'technical / functional'}\n"
        f"Competency: {wrap_untrusted(question.get('skill', 'General'), 'COMPETENCY')}\n"
        f"Question stage: {question.get('type', 'fundamental')}\n"
        f"Adaptive interviewer guidance: {wrap_untrusted(question.get('text', ''), 'QUESTION_GUIDANCE')}\n"
        f"Job description:\n{wrap_untrusted(job_description[:_MAX_PROFILE_CHARS], 'JOB_DESCRIPTION')}\n"
    )
    if resume_text:
        prompt += f"Candidate profile (use only to make the question relevant):\n{wrap_untrusted(resume_text[:3000], 'CANDIDATE_PROFILE')}\n"
    if previous_question:
        prompt += (
            f"Previous question:\n{wrap_untrusted(previous_question, 'PREVIOUS_QUESTION')}\n"
            f"Candidate's answer:\n{wrap_untrusted(answer_text, 'CANDIDATE_ANSWER')}\n"
            f"Evaluation gaps to probe if relevant:\n{wrap_untrusted(gap_text, 'ANSWER_GAPS')}\n"
        )
    result = ask_json(
        [{"role": "user", "content": prompt}],
        GeneratedQuestion,
        max_tokens=300,
        temperature=0.4,
        api_key=api_key,
    )
    question["text"] = result.question
    return question


@interview_v1_bp.route("", methods=["POST"])
@login_required
@rate_limit(20, 60, scope="generate")
@shared_key_daily_quota(lazy=True)
def create_interview():
    if request.mimetype == "multipart/form-data":
        data = request.form
    else:
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return jsonify({"status": "error", "message": "Interview details must be an object."}), 400

    chat_id = _read_text(data, "chat_id")
    if chat_id is None:
        return jsonify({"status": "error", "message": "chat_id must be text."}), 400
    if not chat_id:
        return jsonify({"status": "error", "message": "A valid chat_id is required."}), 400
    err = check_chat_auth(chat_id)
    if err:
        return err

    values = (
        _read_text(data, "role", "Software Engineer"),
        _read_text(data, "company"),
        _read_text(data, "job_description"),
        _read_text(data, "resume_text"),
        _read_text(data, "domain", "it"),
        _read_text(data, "round_type", "tech"),
        _read_text(data, "difficulty", "challenging"),
    )
    if any(value is None for value in values):
        return jsonify({"status": "error", "message": "Interview details must be text."}), 400
    role, company, jd_text, resume_text, domain, round_type, difficulty = values
    role = role or "Software Engineer"
    company = company or ""
    jd_text = jd_text or ""
    resume_text = resume_text or ""
    domain = (domain or "it").lower()
    round_type = (round_type or "tech").lower()
    difficulty = (difficulty or "challenging").lower()
    if len(role) > _MAX_NAME_CHARS or len(company) > _MAX_NAME_CHARS:
        return jsonify({"status": "error", "message": f"Role and company must be at most {_MAX_NAME_CHARS} characters."}), 400
    if len(jd_text) > _MAX_PROFILE_CHARS or len(resume_text) > 3000:
        return jsonify({"status": "error", "message": "The job description or resume is too long."}), 400
    if domain not in ("it", "non-it"):
        return jsonify({"status": "error", "message": "domain must be 'it' or 'non-it'."}), 400
    if round_type not in ("tech", "hr"):
        return jsonify({"status": "error", "message": "round_type must be 'tech' or 'hr'."}), 400
    if difficulty not in ("foundational", "intermediate", "challenging"):
        return jsonify({"status": "error", "message": "difficulty must be foundational, intermediate, or challenging."}), 400

    resume_file = request.files.get("resume_file")
    if resume_file and resume_file.filename:
        filename = resume_file.filename.lower()
        if not filename.endswith((".pdf", ".docx", ".txt")):
            return jsonify({"status": "error", "message": "Resume must be a PDF, DOCX, or TXT file."}), 400
        resume_text = extract_text(resume_file)[:3000] or resume_text
        if not resume_text:
            return jsonify({"status": "error", "message": "We couldn't read text from that resume. Try a text-based PDF, DOCX, or TXT file."}), 400

    user_api_key = request.headers.get("X-Groq-API-Key")
    competencies = build_competency_profile(
        role=role,
        job_description=jd_text,
        resume_text=resume_text,
        domain=domain,
        difficulty=difficulty,
        round_type=round_type,
    )
    initial_q = _adaptive_engine.get_initial_question(competencies)
    initial_q = _generate_contextual_question(
        initial_q,
        role=role,
        company=company,
        round_type=round_type,
        job_description=jd_text,
        resume_text=resume_text,
        api_key=user_api_key,
    )

    competency_repository.reset_interview(chat_id)
    saved_competencies = competency_repository.save_competencies(chat_id, competencies)
    competency_repository.save_interview_profile(
        chat_id,
        role,
        company,
        jd_text,
        domain,
        round_type,
        difficulty,
    )
    competency_repository.record_question_event(
        interview_id=chat_id,
        question_id=initial_q["question_id"],
        skill=initial_q["skill"],
        question_type=initial_q["type"],
        question_text=initial_q["text"],
    )

    return jsonify({
        "interview_id": chat_id,
        "status": "active",
        "role": role,
        "company": company,
        "message": (
            f"Welcome to your {role} interview practice"
            f"{f' for {company}' if company else ''}. I'll ask one question at a time "
            "and adapt the conversation as we go."
        ),
        "competencies": saved_competencies,
        "current_question": initial_q,
    }), 201


@interview_v1_bp.route("/history", methods=["GET"])
@login_required
def get_interview_history():
    return jsonify(competency_repository.get_user_interview_history(request.user["user_id"])), 200


@interview_v1_bp.route("/<interview_id>", methods=["GET"])
@login_required
def get_interview(interview_id):
    err = check_chat_auth(interview_id)
    if err:
        return err
    competencies = competency_repository.get_competencies(interview_id)
    events = competency_repository.get_question_events(interview_id)
    scores = competency_repository.get_all_skill_scores(interview_id)
    profile = competency_repository.get_interview_profile(interview_id) or {}
    return jsonify({
        "interview_id": interview_id,
        "role": profile.get("role", ""),
        "company": profile.get("company", ""),
        "competencies": competencies,
        "events": events,
        "skill_scores": scores,
    }), 200


@interview_v1_bp.route("/<interview_id>/reset", methods=["POST"])
@login_required
@rate_limit(20, 60, scope="generate")
def reset_interview(interview_id):
    err = check_chat_auth(interview_id)
    if err:
        return err
    competency_repository.reset_interview(interview_id)
    return jsonify({"status": "ok", "interview_id": interview_id}), 200


@interview_v1_bp.route("/<interview_id>/competencies", methods=["GET"])
@login_required
def get_interview_competencies(interview_id):
    err = check_chat_auth(interview_id)
    if err:
        return err
    competencies = competency_repository.get_competencies(interview_id)
    return jsonify({"interview_id": interview_id, "competencies": competencies}), 200


@interview_v1_bp.route("/<interview_id>/answers", methods=["POST"])
@login_required
@rate_limit(20, 60, scope="generate")
@shared_key_daily_quota(lazy=True)
def submit_answer(interview_id):
    err = check_chat_auth(interview_id)
    if err:
        return err

    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": "Answer details must be an object."}), 400
    question_id = _read_text(data, "question_id")
    answer_text = _read_text(data, "answer_text")
    user_api_key = request.headers.get("X-Groq-API-Key")

    if question_id is None or answer_text is None:
        return jsonify({"status": "error", "message": "question_id and answer_text must be text."}), 400
    if not question_id:
        return jsonify({"status": "error", "message": "question_id is required."}), 400
    if not answer_text:
        return jsonify({"status": "error", "message": "Please provide an answer before submitting."}), 400
    if len(answer_text) > 3000:
        return jsonify({"status": "error", "message": "Answers must be 3000 characters or fewer."}), 400

    events = competency_repository.get_question_events(interview_id)
    target_event = next((e for e in events if e.get("question_id") == question_id), None)
    if not target_event:
        return jsonify({"status": "error", "message": "Question event not found."}), 404
    if target_event.get("answer_text"):
        evaluation = target_event.get("evaluation") or {}
        next_event = next(
            (event for event in events if event.get("parent_question_id") == question_id),
            None,
        )
        return jsonify({
            "evaluation": evaluation,
            "next_action": "REPLAY",
            "next_question": {
                "question_id": next_event["question_id"],
                "skill": next_event["skill"],
                "type": next_event["question_type"],
                "text": next_event["question_text"],
            } if next_event else None,
            "is_completed": next_event is None,
        }), 200

    latest_unanswered = next((event for event in reversed(events) if not event.get("answer_text")), None)
    if latest_unanswered is None or latest_unanswered.get("question_id") != question_id:
        return jsonify({"status": "error", "message": "That question is no longer active."}), 409

    skill = target_event.get("skill", "General")
    question_text = target_event.get("question_text", "")
    competencies = competency_repository.get_competencies(interview_id)
    matching_comp = next((c for c in competencies if c["skill"] == skill), None)
    target_depth = matching_comp.get("target_depth", "intermediate") if matching_comp else "intermediate"
    profile = competency_repository.get_interview_profile(interview_id) or {}

    # Evaluate candidate response
    eval_result = evaluate_candidate_answer(
        question_text=question_text,
        skill=skill,
        answer_text=answer_text,
        target_depth=target_depth,
        api_key=user_api_key,
        role=profile.get("role", "Professional"),
        company=profile.get("company", ""),
        domain=profile.get("domain", "it"),
        round_type=profile.get("round_type", "tech"),
    )

    # Update competency mastery score
    curr_mastery = matching_comp.get("mastery_score") if matching_comp else None
    delta = eval_result.get("mastery_update", {}).get("delta", 0.05)
    new_mastery = compute_updated_mastery(curr_mastery, eval_result["score"], delta)

    working_events = [dict(event) for event in events]
    working_target = next(event for event in working_events if event.get("question_id") == question_id)
    working_target["answer_text"] = answer_text
    working_target["evaluation"] = eval_result
    decision = _adaptive_engine.decide_next_action(
        competencies=competencies,
        question_events=working_events,
        last_eval=eval_result,
    )

    next_q = decision.get("next_question")
    if next_q:
        next_q = _generate_contextual_question(
            next_q,
            role=profile.get("role", "Professional"),
            company=profile.get("company", ""),
            round_type=profile.get("round_type", "tech"),
            job_description=profile.get("job_description", ""),
            previous_question=question_text,
            answer_text=answer_text,
            evaluation=eval_result,
            api_key=user_api_key,
        )

    # Persist only after the next turn is ready, so an AI failure leaves the
    # current question unanswered and safe to retry.
    competency_repository.record_answer_and_evaluation(
        interview_id=interview_id,
        question_id=question_id,
        answer_text=answer_text,
        evaluation=eval_result,
    )
    competency_repository.update_skill_score(
        interview_id=interview_id,
        skill=skill,
        correctness=eval_result["correctness"],
        depth=eval_result["depth"],
        reasoning=eval_result["reasoning"],
        clarity=eval_result["clarity"],
        communication=eval_result["communication"],
    )
    competency_repository.update_competency_mastery(interview_id, skill, new_mastery)

    if next_q:
        competency_repository.record_question_event(
            interview_id=interview_id,
            question_id=next_q["question_id"],
            skill=next_q["skill"],
            question_type=next_q.get("type", "adaptive"),
            question_text=next_q["text"],
            parent_question_id=question_id,
        )

    return jsonify({
        "evaluation": {
            "score": eval_result["score"],
            "correctness": eval_result["correctness"],
            "depth": eval_result["depth"],
            "reasoning": eval_result["reasoning"],
            "clarity": eval_result["clarity"],
            "communication": eval_result["communication"],
            "strengths": eval_result["strengths"],
            "gaps": eval_result["gaps"],
        },
        "next_action": decision.get("action", "NEXT"),
        "next_question": next_q,
        "is_completed": next_q is None,
        "mastery_update": {"skill": skill, "new_mastery": new_mastery},
    }), 200


@interview_v1_bp.route("/<interview_id>/report", methods=["GET"])
@login_required
def get_report(interview_id):
    err = check_chat_auth(interview_id)
    if err:
        return err

    competencies = competency_repository.get_competencies(interview_id)
    scores = competency_repository.get_all_skill_scores(interview_id)
    events = competency_repository.get_question_events(interview_id)
    profile = competency_repository.get_interview_profile(interview_id) or {}

    total_score = 0.0
    strengths_all = []
    gaps_all = []

    for ev in events:
        eval_data = ev.get("evaluation") or {}
        if eval_data:
            total_score += eval_data.get("score", 0)
            strengths_all.extend(eval_data.get("strengths", []))
            gaps_all.extend(eval_data.get("gaps", []))

    num_evals = max(1, sum(1 for ev in events if ev.get("evaluation")))
    avg_score = round(total_score / num_evals, 1)

    return jsonify({
        "interview_id": interview_id,
        "role": profile.get("role", ""),
        "company": profile.get("company", ""),
        "overall_score": avg_score,
        "total_questions_answered": sum(1 for e in events if e.get("answer_text")),
        "competencies": competencies,
        "skill_scores": scores,
        "key_strengths": list(dict.fromkeys(strengths_all))[:5],
        "actionable_gaps": list(dict.fromkeys(gaps_all))[:5],
        "recommendation": "Pass" if avg_score >= 7.0 else "Needs Targeted Revision",
        "breakdown": [
            {
                "q_num": index,
                "question": event.get("question_text", ""),
                "score": (event.get("evaluation") or {}).get("score", 0),
            }
            for index, event in enumerate(
                (event for event in events if event.get("evaluation")),
                start=1,
            )
        ],
    }), 200
