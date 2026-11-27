# backend/services/career/resource_verifier.py
import logging
import re
from typing import Any, Dict
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# Trusted free educational domains
_TRUSTED_FREE_DOMAINS = {
    "docs.python.org",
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
    Verify whether a resource URL is canonical, accessible, and strictly free.
    Checks URL shape and publisher domain only. Pricing and reachability require
    fetching and inspecting the specific page, so they are reported as unknown.
    """
    clean_url = (url or "").strip()
    if not clean_url.startswith(("http://", "https://")):
        return {
            "valid": False,
            "url": clean_url,
            "cost_type": "unknown",
            "availability_status": "broken",
            "reason": "Invalid URL protocol (must be http/https).",
        }

    try:
        parsed = urlparse(clean_url)
        domain = parsed.netloc.lower()
    except Exception as exc:
        return {
            "valid": False,
            "url": clean_url,
            "cost_type": "unknown",
            "availability_status": "broken",
            "reason": f"Malformed URL: {exc}",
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
