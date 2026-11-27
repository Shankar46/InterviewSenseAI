# backend/api/resource_routes.py
import logging
from flask import Blueprint, jsonify, request

from backend.auth import check_chat_auth, login_required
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
