"""Consent-controlled student profile and private account export endpoints."""
from flask import Blueprint, jsonify, request, send_file
from io import BytesIO
import json
from datetime import date, datetime

from backend.auth import login_required
from backend.rate_limit import rate_limit
from backend.services.shared import student_profile
from backend.services.shared import student_goals
from backend.services.learning.concept_schema import StudentGoalCreate, StudentGoalUpdate
from pydantic import ValidationError

profile_bp = Blueprint("profile_bp", __name__, url_prefix="/api/v1/profile")


def _json_default(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"Unsupported value in personal data export: {type(value).__name__}")


@profile_bp.route("", methods=["GET"])
@login_required
def get_profile():
    profile = student_profile.get_student_profile(request.user["user_id"])
    if not profile:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Profile not found."}}), 404
    return jsonify(profile), 200


@profile_bp.route("/consent", methods=["PUT"])
@login_required
@rate_limit(10, 60, scope="account")
def update_profile_consent():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or type(data.get("enabled")) is not bool:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "enabled must be true or false."}}), 400
    enabled = student_profile.set_profile_consent(request.user["user_id"], data["enabled"])
    return jsonify({"evidence_profile_enabled": enabled}), 200


@profile_bp.route("/evidence", methods=["DELETE"])
@login_required
@rate_limit(3, 300, scope="account")
def clear_profile_evidence():
    deleted = student_profile.clear_student_evidence(request.user["user_id"])
    return jsonify({"evidence_profile_enabled": False, "deleted": deleted}), 200


@profile_bp.route("/goals", methods=["GET"])
@login_required
def get_learning_goals():
    return jsonify({"goals": student_goals.list_goals(request.user["user_id"])}), 200


@profile_bp.route("/goals", methods=["POST"])
@login_required
@rate_limit(20, 3600, scope="account")
def create_learning_goal():
    payload = request.get_json(silent=True)
    try:
        goal = StudentGoalCreate.model_validate(payload)
    except ValidationError as exc:
        return jsonify({"error": {"code": "VALIDATION_ERROR", "message": str(exc)}}), 422
    title = goal.title.strip()
    if len(title) < 3:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Goal title must contain at least 3 characters."}}), 400
    created = student_goals.create_goal(request.user["user_id"], title, goal.target_date)
    return jsonify({"goal": created}), 201


@profile_bp.route("/goals/<goal_id>", methods=["PATCH"])
@login_required
@rate_limit(30, 3600, scope="account")
def update_learning_goal(goal_id):
    payload = request.get_json(silent=True)
    try:
        goal = StudentGoalUpdate.model_validate(payload)
    except ValidationError as exc:
        return jsonify({"error": {"code": "VALIDATION_ERROR", "message": str(exc)}}), 422
    if not goal.model_fields_set or not (
        goal.status is not None or goal.title is not None or "target_date" in goal.model_fields_set
    ):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Provide a goal field to update."}}), 400
    title = goal.title.strip() if goal.title is not None else None
    if title is not None and len(title) < 3:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Goal title must contain at least 3 characters."}}), 400
    updated = student_goals.update_goal(
        request.user["user_id"], goal_id, title=title, status=goal.status,
        target_date=goal.target_date, update_target_date="target_date" in goal.model_fields_set,
    )
    if not updated:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Goal not found."}}), 404
    return jsonify({"goal": updated}), 200


@profile_bp.route("/goals/<goal_id>", methods=["DELETE"])
@login_required
@rate_limit(20, 3600, scope="account")
def delete_learning_goal(goal_id):
    if not student_goals.delete_goal(request.user["user_id"], goal_id):
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Goal not found."}}), 404
    return jsonify({"deleted": True, "goal_id": goal_id}), 200


@profile_bp.route("/export", methods=["GET"])
@login_required
@rate_limit(5, 300, scope="account")
def export_profile_data():
    payload = student_profile.export_user_data(request.user["user_id"])
    if not payload:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Profile not found."}}), 404
    content = json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default).encode("utf-8")
    return send_file(
        BytesIO(content), mimetype="application/json", as_attachment=True,
        download_name="zora-personal-data.json", max_age=0,
    )
