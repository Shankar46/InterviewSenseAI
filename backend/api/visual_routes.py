# backend/api/visual_routes.py
import logging
from flask import Blueprint, jsonify, request
from pydantic import ValidationError

from backend.auth import login_required
from backend.repositories import visual_repository
from backend.services.learning import learning_service
from backend.services.shared.job_queue import VisualQueueFull
from backend.services.learning.concept_schema import VisualRequest
from backend.rate_limit import rate_limit

logger = logging.getLogger(__name__)
visual_bp = Blueprint("visual_bp", __name__, url_prefix="/api/v1")


@visual_bp.route("/concepts/<concept_id>/visuals", methods=["POST"])
@login_required
@rate_limit(20, 60, scope="visual")
def create_visual(concept_id):
    payload = request.get_json(silent=True) or {}
    try:
        req = VisualRequest.model_validate(payload)
    except ValidationError as e:
        return jsonify({"error": {"code": "VALIDATION_ERROR", "message": str(e)}}), 422

    try:
        result = learning_service.request_visual(
            user_id=request.user["user_id"],
            concept_id=concept_id,
            visual_format=req.format,
            force_generation=req.force_generation,
            options=req.options.model_dump(),
        )
        status_code = 202 if result.get("status") == "queued" else 200
        return jsonify(result), status_code
    except ValueError as ve:
        return jsonify({"error": {"code": "INVALID_REQUEST", "message": str(ve)}}), 400
    except VisualQueueFull:
        return jsonify({"error": {"code": "VISUAL_QUEUE_FULL", "message": "Visual generation is busy. Please retry shortly."}}), 503
    except Exception as exc:
        logger.exception("Failed to request visual: %s", exc)
        return jsonify({"error": {"code": "VISUAL_GENERATION_FAILED", "message": "Visual generation failed. Please try again."}}), 500


@visual_bp.route("/visual-jobs/<job_id>", methods=["GET"])
@login_required
def get_job_status(job_id):
    # Check if this is a cached pseudo-job
    if job_id.startswith("cached_"):
        v_id = job_id.replace("cached_", "")
        asset = visual_repository.get_visual_asset(v_id, user_id=request.user["user_id"])
        if asset:
            return jsonify({
                "job_id": job_id,
                "status": "completed",
                "progress": 100,
                "stage": "completed",
                "visual_id": asset["id"],
                "asset": asset,
            }), 200

    job = visual_repository.get_visual_job(job_id, user_id=request.user["user_id"])
    if not job:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Visual generation job not found"}}), 404
    return jsonify(job), 200


@visual_bp.route("/concepts/<concept_id>/visuals", methods=["GET"])
@login_required
def list_concept_visuals(concept_id):
    concept = learning_service.get_concept(concept_id, user_id=request.user["user_id"])
    if not concept:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Concept not found or access denied"}}), 404
    visuals = visual_repository.get_concept_visuals(concept_id, user_id=request.user["user_id"])
    return jsonify({"concept_id": concept_id, "visuals": visuals}), 200


@visual_bp.route("/visuals/<visual_id>", methods=["GET"])
@login_required
def get_visual(visual_id):
    asset = visual_repository.get_visual_asset(visual_id, user_id=request.user["user_id"])
    if not asset:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Visual asset not found"}}), 404
    return jsonify(asset), 200


@visual_bp.route("/visuals/<visual_id>", methods=["DELETE"])
@login_required
def delete_visual(visual_id):
    deleted = visual_repository.delete_visual_asset(visual_id, user_id=request.user["user_id"])
    if not deleted:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Visual asset not found or not owned"}}), 404
    return jsonify({"status": "success", "message": "Visual asset removed"}), 200
