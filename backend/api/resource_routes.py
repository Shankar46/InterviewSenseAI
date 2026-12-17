# backend/api/resource_routes.py
import logging
from datetime import datetime
from flask import Blueprint, jsonify, request

from backend.auth import check_chat_auth, login_required
from backend.generator import evaluate_practice_submission, evaluate_quiz_answer
from backend.repositories import resource_repository
from backend.services.career.resource_verifier import verify_resource_url
from backend.services.career.roadmap_enrichment import enrich_and_create_roadmap
from backend.rate_limit import rate_limit
from backend.shared_key_quota import shared_key_daily_quota

logger = logging.getLogger(__name__)
resource_bp = Blueprint("resource_bp", __name__, url_prefix="/api/v1")


@resource_bp.route("/roadmaps", methods=["POST"])
@login_required
@rate_limit(10, 60, scope="generate")
@shared_key_daily_quota(lazy=True)
def create_roadmap():
    data = request.get_json(silent=True) or {}
    role_value = data.get("role", "Python Developer")
    level_value = data.get("level", "beginner")
    if not isinstance(role_value, str) or not isinstance(level_value, str):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Target role and experience must be text."}}), 400
    role = role_value.strip()
    level = level_value.strip().lower()
    duration_value = data.get("duration_days", 30)
    hours_value = data.get("hours_per_day", "2")
    if duration_value is None:
        duration_value = 30
    if hours_value is None:
        hours_value = "2"
    if isinstance(duration_value, bool) or (
        isinstance(duration_value, float) and not duration_value.is_integer()
    ):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Roadmap duration must be a whole number of days."}}), 400
    try:
        duration_days = int(duration_value)
        hours_per_day_numeric = float(hours_value)
    except (TypeError, ValueError):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Duration and daily study time must be numbers."}}), 400

    if not 3 <= len(role) <= 120:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Target role must be between 3 and 120 characters."}}), 400
    if level not in {"beginner", "intermediate", "advanced"}:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Choose beginner, intermediate, or advanced experience."}}), 400
    if not 1 <= duration_days <= 120:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Roadmap duration must be between 1 and 120 days."}}), 400
    if not 0.25 <= hours_per_day_numeric <= 24:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Daily study time must be between 0.25 and 24 hours."}}), 400

    hours_per_day = str(hours_value).strip()
    dsa_value = data.get("dsa_track", True)
    if isinstance(dsa_value, bool):
        dsa_track = dsa_value
    elif isinstance(dsa_value, str) and dsa_value.lower() in {"yes", "no", "true", "false"}:
        dsa_track = dsa_value.lower() in {"yes", "true"}
    else:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "DSA track must be enabled or disabled."}}), 400
    chat_id = data.get("chat_id")
    if chat_id is not None and (not isinstance(chat_id, str) or not chat_id.strip() or len(chat_id) > 128):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Chat ID must be a non-empty string of at most 128 characters."}}), 400
    if chat_id:
        auth_error = check_chat_auth(chat_id)
        if auth_error:
            return auth_error
    user_api_key = request.headers.get("X-Groq-API-Key")

    try:
        roadmap = enrich_and_create_roadmap(
            user_id=request.user["user_id"],
            role=role,
            level=level,
            duration_days=duration_days,
            hours_per_day=hours_per_day,
            dsa_track=dsa_track,
            chat_id=chat_id,
            api_key=user_api_key,
        )
        return jsonify(roadmap), 201
    except Exception as exc:
        logger.exception("Failed to create roadmap: %s", exc)
        return jsonify({"error": {"code": "ROADMAP_GENERATION_FAILED", "message": "Roadmap generation failed. Please try again."}}), 500


@resource_bp.route("/roadmaps/by-chat/<chat_id>", methods=["GET"])
@login_required
def get_chat_roadmap(chat_id):
    roadmap = resource_repository.get_latest_roadmap_for_chat(chat_id, user_id=request.user["user_id"])
    if not roadmap:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "No roadmap found for this session"}}), 404
    return jsonify(roadmap), 200


@resource_bp.route("/roadmaps/<roadmap_id>", methods=["GET"])
@login_required
def get_roadmap(roadmap_id):
    roadmap = resource_repository.get_roadmap(roadmap_id, user_id=request.user["user_id"])
    if not roadmap:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Roadmap not found or access denied"}}), 404
    return jsonify(roadmap), 200


@resource_bp.route("/roadmaps/<roadmap_id>/days/<int:day>", methods=["GET"])
@login_required
def get_roadmap_day(roadmap_id, day):
    day_data = resource_repository.get_roadmap_day(roadmap_id, day_number=day, user_id=request.user["user_id"])
    if not day_data:
        return jsonify({"error": {"code": "NOT_FOUND", "message": f"Day {day} not found in roadmap"}}), 404
    return jsonify(day_data), 200


@resource_bp.route("/resources/verify", methods=["POST"])
@login_required
def verify_resource():
    data = request.get_json(silent=True) or {}
    url_value = data.get("url")
    if not isinstance(url_value, str):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "url must be text"}}), 400
    url = url_value.strip()
    if not url:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "url is required"}}), 400

    result = verify_resource_url(url)
    return jsonify(result), 200


@resource_bp.route("/roadmaps/<roadmap_id>/progress", methods=["POST"])
@login_required
def update_progress(roadmap_id):
    roadmap = resource_repository.get_roadmap(roadmap_id, user_id=request.user["user_id"])
    if not roadmap:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Roadmap not found or access denied"}}), 404

    data = request.get_json(silent=True) or {}
    resource_value = data.get("resource_id")
    if not isinstance(resource_value, str):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "resource_id must be text"}}), 400
    resource_id = resource_value.strip()
    roadmap_day_id = data.get("roadmap_day_id")
    status_value = data.get("status", "completed")
    if not isinstance(status_value, str):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "status must be text"}}), 400
    status = status_value.strip().lower()

    if not resource_id:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "resource_id is required"}}), 400
    if status not in {"pending", "in_progress", "completed"}:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Status must be pending, in_progress, or completed."}}), 400
    if not roadmap_day_id:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "roadmap_day_id is required."}}), 400
    linked = any(
        d.get("id") == roadmap_day_id and any(r.get("id") == resource_id for r in d.get("resources", []))
        for d in roadmap.get("days", [])
    )
    if not linked:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Resource is not linked to this roadmap day."}}), 400

    prog = resource_repository.update_resource_progress(
        user_id=request.user["user_id"],
        resource_id=resource_id,
        roadmap_day_id=roadmap_day_id,
        status=status,
    )
    return jsonify(prog), 200


@resource_bp.route("/roadmaps/<roadmap_id>/days/<int:day>/practice-attempts", methods=["POST"])
@login_required
@rate_limit(10, 60, scope="generate")
@shared_key_daily_quota(lazy=True)
def submit_practice_attempt(roadmap_id, day):
    user_id = request.user["user_id"]
    roadmap = resource_repository.get_roadmap(roadmap_id, user_id=user_id)
    if not roadmap:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Roadmap not found or access denied"}}), 404

    day_data = next((item for item in roadmap.get("days", []) if item.get("day_number") == day), None)
    if not day_data:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Roadmap day not found"}}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Request body must be a JSON object."}}), 400
    submission_value = data.get("submission_text")
    if not isinstance(submission_value, str):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "submission_text must be text."}}), 400
    submission_text = submission_value.strip()
    if not submission_text:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Write your practice evidence before submitting."}}), 400
    if len(submission_text) > 20_000:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Practice submissions must be under 20,000 characters."}}), 400
    if not day_data.get("practice_task"):
        return jsonify({"error": {"code": "PRACTICE_UNAVAILABLE", "message": "This roadmap day has no practice task."}}), 409

    practice = day_data.get("practice") or {}
    feedback, score = evaluate_practice_submission(
        topic=day_data.get("topic", ""),
        task=practice.get("prompt") or day_data.get("practice_task", ""),
        submission=submission_text,
        expected_evidence=practice.get("expected_evidence") or day_data.get("objective", ""),
        rubric=practice.get("rubric") or [],
        api_key=request.headers.get("X-Groq-API-Key"),
    )
    attempt = resource_repository.create_practice_attempt(
        user_id=user_id,
        roadmap_day_id=day_data["id"],
        submission_text=submission_text,
        feedback=feedback,
        score=score,
    )
    return jsonify({"attempt": attempt, "status": "evaluated"}), 201


@resource_bp.route("/roadmaps/<roadmap_id>/days/<int:day>/schedule", methods=["PATCH"])
@login_required
@rate_limit(30, 60, scope="account")
def schedule_roadmap_day(roadmap_id, day):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Request body must be a JSON object."}}), 400
    scheduled_date = data.get("scheduled_date")
    if scheduled_date is not None:
        if not isinstance(scheduled_date, str):
            return jsonify({"error": {"code": "INVALID_INPUT", "message": "scheduled_date must be an ISO date or null."}}), 400
        try:
            datetime.strptime(scheduled_date, "%Y-%m-%d")
        except ValueError:
            return jsonify({"error": {"code": "INVALID_INPUT", "message": "scheduled_date must use YYYY-MM-DD."}}), 400
    updated = resource_repository.update_roadmap_day_schedule(
        roadmap_id, day, request.user["user_id"], scheduled_date,
    )
    if not updated:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Roadmap day not found or access denied."}}), 404
    return jsonify(updated), 200


@resource_bp.route("/roadmaps/<roadmap_id>/days/<int:day>/quiz-attempts", methods=["POST"])
@login_required
@rate_limit(10, 60, scope="generate")
@shared_key_daily_quota(lazy=True)
def submit_quiz_attempt(roadmap_id, day):
    user_id = request.user["user_id"]
    roadmap = resource_repository.get_roadmap(roadmap_id, user_id=user_id)
    if not roadmap:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Roadmap not found or access denied"}}), 404

    day_data = next((item for item in roadmap.get("days", []) if item.get("day_number") == day), None)
    if not day_data:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Roadmap day not found"}}), 404
    assessment = day_data.get("assessment") or {}
    questions = assessment.get("questions") or []
    if not questions or assessment.get("type") != "short_answer":
        return jsonify({"error": {"code": "QUIZ_UNAVAILABLE", "message": "This roadmap day has no supported quiz."}}), 409

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Request body must be a JSON object."}}), 400
    quiz_version = data.get("quiz_version")
    question_id = data.get("question_id")
    answer_value = data.get("answer_text")
    if isinstance(quiz_version, bool) or not isinstance(quiz_version, int):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "quiz_version must be an integer."}}), 400
    if quiz_version != assessment.get("version"):
        return jsonify({"error": {"code": "QUIZ_VERSION_MISMATCH", "message": "This quiz has changed. Reload the day and try again."}}), 409
    if not isinstance(question_id, str) or not isinstance(answer_value, str):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "question_id and answer_text must be text."}}), 400
    answer_text = answer_value.strip()
    if not answer_text:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Write an answer before submitting."}}), 400
    if len(answer_text) > 6000:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Quiz answers must be under 6,000 characters."}}), 400

    question = next((item for item in questions if item.get("id") == question_id), None)
    if not question:
        return jsonify({"error": {"code": "QUIZ_VERSION_MISMATCH", "message": "This quiz question is no longer available. Reload the day."}}), 409

    feedback, passed, score = evaluate_quiz_answer(
        topic=day_data.get("topic", ""),
        user_answer=answer_text,
        api_key=request.headers.get("X-Groq-API-Key"),
        question=question.get("prompt", ""),
        expected_evidence=question.get("expected_evidence", ""),
        pass_score=int(assessment.get("pass_score", 6)),
    )
    attempt = resource_repository.create_quiz_attempt(
        user_id=user_id,
        roadmap_day_id=day_data["id"],
        quiz_version=quiz_version,
        question_id=question_id,
        answer_text=answer_text,
        feedback=feedback,
        score=score,
        passed=passed,
    )
    return jsonify({
        "attempt": attempt,
        "passed": bool(passed),
        "completion": resource_repository.get_roadmap_day(roadmap_id, day, user_id=user_id)["completion"],
    }), 201
