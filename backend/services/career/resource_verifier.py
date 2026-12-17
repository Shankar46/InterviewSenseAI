# backend/services/career/resource_verifier.py
import logging
import re
import ipaddress
from typing import Any, Dict
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# Trusted educational publishers. Trusting a publisher does not verify a page's
# reachability, account requirement, regional access, or price.
_TRUSTED_FREE_DOMAINS = {
    "docs.python.org",
    "docs.jupyter.org",
    "developer.mozilla.org",
    "freecodecamp.org",
    "www.freecodecamp.org",
    "ocw.mit.edu",
    "cs50.harvard.edu",
    "kaggle.com",
    "www.kaggle.com",
    "react.dev",
    "fastapi.tiangolo.com",
    "flask.palletsprojects.com",
    "www.postgresql.org",
    "docs.docker.com",
    "github.com",
    "youtube.com",
    "www.youtube.com",
    "realpython.com",
    "geeksforgeeks.org",
    "www.geeksforgeeks.org",
    "khanacademy.org",
    "www.khanacademy.org",
    "openlearning.mit.edu",
    "scikit-learn.org",
    "pytorch.org",
    "developers.google.com",
}

# Commercial learning platforms where price varies by course, subscription,
# region, and account status. This list is a signal, not a page-level verdict.
_PAID_OR_PAYWALLED_DOMAINS = {
    "coursera.org/specializations",
    "udemy.com",
    "pluralsight.com",
    "linkedin.com/learning",
    "educative.io/courses",
    "oreilly.com",
}


def verify_resource_url(url: str) -> Dict[str, Any]:
    """
    Validate URL shape and recognize trusted publishers. This does not inspect
    page availability or pricing; those claims remain unknown.
    """
    clean_url = (url or "").strip()
    if not clean_url or len(clean_url) > 2048:
        return {
            "valid": False,
            "url": clean_url[:2048],
            "cost_type": "unknown",
            "availability_status": "unchecked",
            "reason": "URL must be present and no longer than 2048 characters.",
        }
    if any(ord(character) < 32 or ord(character) == 127 for character in clean_url):
        return {
            "valid": False,
            "url": clean_url[:2048],
            "cost_type": "unknown",
            "availability_status": "unchecked",
            "reason": "URL contains control characters.",
        }

    try:
        parsed = urlparse(clean_url)
        domain = (parsed.hostname or "").rstrip(".").encode("idna").decode("ascii").lower()
        port = parsed.port
    except (TypeError, ValueError):
        return {
            "valid": False,
            "url": clean_url[:2048],
            "cost_type": "unknown",
            "availability_status": "unchecked",
            "reason": "URL is malformed.",
        }

    invalid_host = (
        not domain
        or "." not in domain
        or len(domain) > 253
        or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in domain.split("."))
    )
    local_host = domain == "localhost" or domain.endswith((".localhost", ".local", ".internal", ".test"))
    ip_literal = False
    try:
        ipaddress.ip_address(domain.strip("[]"))
        ip_literal = True
    except ValueError:
        pass
    if (
        parsed.scheme.lower() not in {"http", "https"}
        or parsed.username is not None
        or parsed.password is not None
        or invalid_host
        or local_host
        or ip_literal
        or (port is not None and port != (80 if parsed.scheme.lower() == "http" else 443))
    ):
        return {
            "valid": False,
            "url": clean_url[:2048],
            "cost_type": "unknown",
            "availability_status": "unchecked",
            "reason": "Only public HTTP or HTTPS URLs without credentials or custom ports are accepted.",
        }

    # Verify domain
    is_trusted = domain in _TRUSTED_FREE_DOMAINS or any(domain.endswith("." + td) for td in _TRUSTED_FREE_DOMAINS)
    commercial_platform = any(
        domain == item.split("/")[0] or domain.endswith("." + item.split("/")[0])
        for item in _PAID_OR_PAYWALLED_DOMAINS
    )
    # A trusted publisher and a syntactically valid URL do not prove that a
    # specific page is reachable or free. Keep those claims explicitly unknown.
    cost_type = "unknown"
    status = "unchecked"

    return {
        "valid": True,
        "validation_scope": "url_syntax_and_domain_only",
        "url": clean_url,
        "domain": domain,
        "cost_type": cost_type,
        "availability_status": status,
        "is_trusted_provider": is_trusted,
        "trusted_domain": is_trusted,
        "commercial_platform": commercial_platform,
        "reachable": None,
        "free_claim_verified": False,
        "last_checked": None,
        "reason": "URL syntax checked only; page availability and pricing were not verified.",
    }
