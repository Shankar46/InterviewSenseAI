import logging
import re
from functools import wraps

from flask import jsonify, request

from backend.db import check_or_register_chat, get_user_by_token

logger = logging.getLogger(__name__)
_CHAT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def _bearer_token() -> str | None:
    """Extract the token from 'Authorization: Bearer <token>' (None if absent/malformed)."""
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        return None
    return token


def get_current_user():
    return get_user_by_token(_bearer_token())


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"status": "error", "message": "Unauthorized"}), 401
        request.user = user
        return f(*args, **kwargs)
    return decorated_function


def check_chat_auth(chat_id):
    """Return None if the logged-in user may use chat_id, else an error response."""
    user_id = request.user["user_id"]
    if not chat_id or chat_id == "default" or not _CHAT_ID_RE.match(chat_id):
        return jsonify({"status": "error", "message": "A valid chat_id is required."}), 400
    if not check_or_register_chat(chat_id, user_id):
        logger.warning("check_chat_auth FORBIDDEN: user_id=%d tried a chat they do not own", user_id)
        return jsonify({"status": "error", "message": "Forbidden: You do not own this session."}), 403
    return None
