# backend/api/learning_routes.py
import logging
from flask import Blueprint, jsonify, request
from pydantic import ValidationError

from backend.auth import check_chat_auth, login_required
from backend.repositories import learning_repository
from backend.services.learning import learning_service
from backend.services.learning.concept_schema import ConceptProgressUpdate, ConceptReviewSubmit
from backend.rate_limit import rate_limit
from backend.shared_key_quota import shared_key_daily_quota

logger = logging.getLogger(__name__)
learning_bp = Blueprint("learning_bp", __name__, url_prefix="/api/v1/learning")


@learning_bp.route("/sessions", methods=["POST"])
@login_required
@rate_limit(10, 60, scope="generate")
@shared_key_daily_quota(lazy=True)
def create_session():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Request body must be a JSON object."}}), 400

    topic_value = data.get("topic", "")
    if not isinstance(topic_value, str) or len(topic_value) > 500:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "topic must be text under 500 characters."}}), 400
    topic = topic_value.strip()
    if not topic:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "topic is required"}}), 400

    chat_value = data.get("chat_id", "")
    if not isinstance(chat_value, str) or len(chat_value) > 128:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "chat_id must be text under 128 characters."}}), 400
    chat_id = chat_value.strip()
    if not chat_id:
        return jsonify({"status": "error", "message": "A valid chat_id is required."}), 400
    err = check_chat_auth(chat_id)
    if err:
        return err

    subject_value = data.get("subject", "Computer Science")
    mode_value = data.get("mode", "10 Marks")
    if not isinstance(subject_value, str) or len(subject_value) > 120:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "subject must be text under 120 characters."}}), 400
    if not isinstance(mode_value, str) or len(mode_value) > 80:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "mode must be text under 80 characters."}}), 400
    subject = subject_value.strip() or "Computer Science"
    mode = mode_value.strip() or "10 Marks"
    source_text = data.get("source_text")
    notes_text = data.get("notes_text")
    if source_text is not None and (not isinstance(source_text, str) or len(source_text) > 200_000):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Study material must be text under 200 KB."}}), 400
    if notes_text is not None and (not isinstance(notes_text, str) or len(notes_text) > 100_000):
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Notes must be text under 100 KB."}}), 400
    user_api_key = request.headers.get("X-Groq-API-Key")
    if user_api_key is not None and len(user_api_key) > 512:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "API key header is too long."}}), 400

    try:
        session = learning_service.create_study_session(
            chat_id=chat_id,
            user_id=request.user["user_id"],
            topic=topic,
            subject=subject,
            mode=mode,
            source_text=source_text,
            notes_text=notes_text,
            api_key=user_api_key,
        )
        return jsonify(session), 201
    except Exception as exc:
        logger.exception("Failed to create learning session: %s", exc)
        return jsonify({"error": {"code": "GENERATION_FAILED", "message": "Learning session generation failed. Please try again."}}), 500


@learning_bp.route("/sessions/<session_id>", methods=["GET"])
@login_required
def get_session(session_id):
    sess = learning_service.get_learning_session(session_id, user_id=request.user["user_id"])
    if not sess:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Learning session not found"}}), 404
    return jsonify(sess), 200


@learning_bp.route("/sessions/by-chat/<chat_id>", methods=["GET"])
@login_required
def get_session_for_chat(chat_id):
    err = check_chat_auth(chat_id)
    if err:
        return err
    sess = learning_repository.get_latest_learning_session_for_chat(chat_id, request.user["user_id"])
    if not sess:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Learning session not found"}}), 404
    return jsonify(sess), 200


@learning_bp.route("/sessions/<session_id>/concepts", methods=["GET"])
@login_required
def get_session_concepts(session_id):
    sess = learning_service.get_learning_session(session_id, user_id=request.user["user_id"])
    if not sess:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Learning session not found"}}), 404
    concepts = learning_repository.get_session_concepts(session_id, user_id=request.user["user_id"])
    return jsonify({"session_id": session_id, "concepts": concepts}), 200


@learning_bp.route("/concepts/<concept_id>", methods=["GET"])
@login_required
def get_concept(concept_id):
    concept = learning_service.get_concept(concept_id, user_id=request.user["user_id"])
    if not concept:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Concept not found or access denied"}}), 404
    return jsonify(concept), 200


@learning_bp.route("/concepts/<concept_id>/progress", methods=["PATCH"])
@login_required
def update_progress(concept_id):
    concept = learning_service.get_concept(concept_id, user_id=request.user["user_id"])
    if not concept:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Concept not found or access denied"}}), 404

    payload = request.get_json(silent=True) or {}
    try:
        validated = ConceptProgressUpdate.model_validate(payload)
    except ValidationError as e:
        return jsonify({"error": {"code": "VALIDATION_ERROR", "message": str(e)}}), 422

    updated = learning_service.update_concept_progress(
        user_id=request.user["user_id"],
        concept_id=concept_id,
        status=validated.status,
    )
    return jsonify(updated), 200


@learning_bp.route("/reviews/due", methods=["GET"])
@login_required
def get_due_reviews():
    return jsonify({"reviews": learning_service.get_due_concept_reviews(request.user["user_id"])}), 200


@learning_bp.route("/concepts/<concept_id>/reviews", methods=["POST"])
@login_required
@rate_limit(20, 3600, scope="generate")
def submit_review(concept_id):
    concept = learning_service.get_concept(concept_id, user_id=request.user["user_id"])
    if not concept:
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Concept not found or access denied"}}), 404
    payload = request.get_json(silent=True) or {}
    try:
        validated = ConceptReviewSubmit.model_validate(payload)
    except ValidationError as exc:
        return jsonify({"error": {"code": "VALIDATION_ERROR", "message": str(exc)}}), 422
    answer_text = validated.answer_text.strip()
    if len(answer_text) < 8:
        return jsonify({"error": {"code": "INVALID_INPUT", "message": "Write at least 8 characters from memory before saving this review."}}), 400
    review = learning_service.submit_concept_review(
        user_id=request.user["user_id"],
        concept_id=concept_id,
        answer_text=answer_text,
        recall_rating=validated.recall_rating,
    )
    return jsonify({"review": review}), 201
