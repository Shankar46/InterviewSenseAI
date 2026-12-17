# backend/services/career/resource_discovery.py
import logging
from typing import Any, Dict, List, Optional
from backend.services.career.resource_verifier import verify_resource_url

logger = logging.getLogger(__name__)

_TOPIC_STOPWORDS = {
    "a", "an", "the", "and", "or", "for", "to", "with", "from", "into", "in", "on", "of",
    "set", "up", "create", "start", "run", "write", "build", "use", "learn", "basics",
    "fundamentals", "introduction", "python", "developer", "programming",
}

# Curated repository of authoritative learning resources; access details are not live-verified.
_CURATED_RESOURCE_CATALOGUE = [
    {
        "title": "Try Jupyter - Create and Run a Notebook",
        "url": "https://docs.jupyter.org/en/stable/start/",
        "provider": "Project Jupyter Documentation",
        "resource_type": "interactive",
        "cost": "unknown",
        "level": "beginner",
        "duration_minutes": 15,
        "quality_score": 0.98,
        "practical_score": 0.98,
        "topic_tags": ["jupyter notebook", "notebook", "notebooks", "code cells", "kernel", "run python cell"],
    },
    # Python
    {
        "title": "Python Official Tutorial — Functions and Flow Control",
        "url": "https://docs.python.org/3/tutorial/controlflow.html#defining-functions",
        "provider": "Python Official Documentation",
        "resource_type": "documentation",
        "cost": "free",
        "level": "beginner",
        "duration_minutes": 25,
        "quality_score": 0.98,
        "practical_score": 0.90,
        "topic_domains": ["python"],
        "topic_tags": ["python", "functions", "basics", "syntax", "flow control", "fundamentals"],
    },
    {
        "title": "Python Data Structures Tutorial",
        "url": "https://docs.python.org/3/tutorial/datastructures.html",
        "provider": "Python Official Documentation",
        "resource_type": "documentation",
        "cost": "free",
        "level": "beginner",
        "duration_minutes": 35,
        "quality_score": 0.98,
        "practical_score": 0.92,
        "topic_domains": ["python"],
        "topic_tags": ["python", "data structures", "list", "dict", "set", "tuple"],
    },
    {
        "title": "FreeCodeCamp Scientific Computing with Python",
        "url": "https://www.freecodecamp.org/learn/scientific-computing-with-python/",
        "provider": "FreeCodeCamp",
        "resource_type": "interactive",
        "cost": "free",
        "level": "beginner",
        "duration_minutes": 60,
        "quality_score": 0.95,
        "practical_score": 0.95,
        "topic_domains": ["python"],
        "topic_tags": ["python", "programming", "algorithms", "projects", "fundamentals"],
    },
    # SQL & Databases
    {
        "title": "PostgreSQL Tutorial — SQL Syntax and Queries",
        "url": "https://www.postgresql.org/docs/current/tutorial-sql.html",
        "provider": "PostgreSQL Global Development Group",
        "resource_type": "documentation",
        "cost": "free",
        "level": "beginner",
        "duration_minutes": 30,
        "quality_score": 0.96,
        "practical_score": 0.92,
        "topic_domains": ["sql"],
        "topic_tags": ["sql", "postgresql", "database", "queries", "crud", "joins"],
    },
    {
        "title": "Kaggle Learn — Intro to SQL & BigQuery",
        "url": "https://www.kaggle.com/learn/intro-to-sql",
        "provider": "Kaggle",
        "resource_type": "interactive",
        "cost": "free",
        "level": "intermediate",
        "duration_minutes": 45,
        "quality_score": 0.94,
        "practical_score": 0.96,
        "topic_domains": ["sql"],
        "topic_tags": ["sql", "database", "analytics", "group by", "aggregations"],
    },
    # Algorithms & DSA
    {
        "title": "MIT OpenCourseWare — Introduction to Algorithms (6.006)",
        "url": "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/",
        "provider": "MIT OpenCourseWare",
        "resource_type": "course_notes",
        "cost": "free",
        "level": "intermediate",
        "duration_minutes": 90,
        "quality_score": 0.99,
        "practical_score": 0.88,
        "topic_tags": ["algorithms", "dsa", "data structures", "sorting", "complexity", "trees", "graphs"],
    },
    {
        "title": "Harvard CS50 — Data Structures and Memory Layout",
        "url": "https://cs50.harvard.edu/x/2024/weeks/5/",
        "provider": "Harvard University",
        "resource_type": "lecture_video",
        "cost": "free",
        "level": "intermediate",
        "duration_minutes": 60,
        "quality_score": 0.99,
        "practical_score": 0.94,
        "topic_tags": ["data structures", "pointers", "memory", "linked lists", "hash tables", "trie"],
    },
    # Web & APIs
    {
        "title": "MDN Web Docs — HTTP and REST APIs Guide",
        "url": "https://developer.mozilla.org/en-US/docs/Web/HTTP/Overview",
        "provider": "Mozilla Developer Network",
        "resource_type": "documentation",
        "cost": "free",
        "level": "beginner",
        "duration_minutes": 30,
        "quality_score": 0.98,
        "practical_score": 0.90,
        "topic_tags": ["http", "api", "rest", "web", "methods", "headers", "status codes"],
    },
    {
        "title": "FastAPI Official Tutorial — First Steps & Path Parameters",
        "url": "https://fastapi.tiangolo.com/tutorial/first-steps/",
        "provider": "FastAPI Documentation",
        "resource_type": "documentation",
        "cost": "free",
        "level": "intermediate",
        "duration_minutes": 30,
        "quality_score": 0.97,
        "practical_score": 0.95,
        "topic_tags": ["fastapi", "python", "backend", "rest", "async", "pydantic"],
    },
    # System Design & DevOps
    {
        "title": "Docker Getting Started Guide",
        "url": "https://docs.docker.com/get-started/",
        "provider": "Docker Official Docs",
        "resource_type": "documentation",
        "cost": "free",
        "level": "beginner",
        "duration_minutes": 40,
        "quality_score": 0.95,
        "practical_score": 0.96,
        "topic_tags": ["docker", "containers", "devops", "deployment", "linux"],
    },
    {
        "title": "Scikit-learn User Guide",
        "url": "https://scikit-learn.org/stable/user_guide.html",
        "provider": "Scikit-learn",
        "resource_type": "documentation",
        "cost": "unknown",
        "level": "intermediate",
        "duration_minutes": 45,
        "quality_score": 0.98,
        "practical_score": 0.96,
        "topic_tags": ["machine learning", "supervised learning", "classification", "regression", "model evaluation", "overfitting", "cross validation", "clustering", "pca"],
    },
    {
        "title": "Google Machine Learning Crash Course",
        "url": "https://developers.google.com/machine-learning/crash-course",
        "provider": "Google for Developers",
        "resource_type": "course",
        "cost": "unknown",
        "level": "beginner",
        "duration_minutes": 60,
        "quality_score": 0.96,
        "practical_score": 0.94,
        "topic_tags": ["machine learning", "supervised learning", "linear regression", "classification", "neural networks", "model evaluation", "gradient descent"],
    },
]


def discover_free_resources(
    topic: str,
    level: str = "beginner",
    max_count: int = 3,
) -> List[Dict[str, Any]]:
    """Rank relevant items from a small publisher catalogue.

    URL syntax and publisher domain are checked, but page availability and
    individual course pricing are not. Returned cost is therefore unknown.
    """
    topic_keywords = [
        w.strip().lower()
        for w in topic.replace("-", " ").replace("/", " ").split()
        if len(w) > 2 and w.strip().lower() not in _TOPIC_STOPWORDS
    ]
    if not topic_keywords:
        return []
    topic_text = f" {topic.lower().replace('-', ' ').replace('/', ' ')} "
    candidates = []

    for entry in _CURATED_RESOURCE_CATALOGUE:
        # Generic terms such as "syntax" are shared by many subjects. A
        # resource tagged for a particular language/domain must also match the
        # student's stated domain before it can be recommended.
        required_domains = entry.get("topic_domains", [])
        if required_domains and not any(
            f" {domain} " in topic_text for domain in required_domains
        ):
            continue
        # Step 1: Verification check
        ver_check = verify_resource_url(entry["url"])
        if not ver_check["valid"] or not ver_check.get("trusted_domain"):
            continue

        # Step 2: Compute relevance (R)
        tags = set(entry.get("topic_tags", []))
        title_lower = entry["title"].lower()
        matched_kw = sum(1 for kw in topic_keywords if kw in tags or kw in title_lower)
        relevance = min(1.0, (matched_kw / max(1, len(topic_keywords))) * 1.2) if topic_keywords else 0.5

        # Step 3: Compute level suitability (L)
        res_level = entry.get("level", "beginner").lower()
        req_level = level.lower()
        if res_level == req_level:
            level_score = 1.0
        elif (res_level == "intermediate" and req_level == "beginner") or (res_level == "beginner" and req_level == "intermediate"):
            level_score = 0.75
        else:
            level_score = 0.50

        # Step 4: Quality (Q), Practicality (P), Accessibility (A)
        quality = entry.get("quality_score", 0.90)
        practical = entry.get("practical_score", 0.88)
        accessibility = 1.0  # Open web access without sign-in barriers

        # Formula: Score = 0.30R + 0.25L + 0.20Q + 0.15P + 0.10A
        rank_score = round(
            (0.30 * relevance) +
            (0.25 * level_score) +
            (0.20 * quality) +
            (0.15 * practical) +
            (0.10 * accessibility),
            3
        )

        candidates.append({
            "title": entry["title"],
            "url": entry["url"],
            "provider": entry["provider"],
            "resource_type": entry["resource_type"],
            "cost": "unknown",
            "availability_status": ver_check["availability_status"],
            "validation_scope": ver_check["validation_scope"],
            "last_checked": ver_check["last_checked"],
            "free_claim_verified": ver_check["free_claim_verified"],
            "duration_minutes": entry["duration_minutes"],
            "level": entry["level"],
            "topic_tags": entry.get("topic_tags", []),
            "score": rank_score,
            "_relevance": relevance,
            "is_primary": False,
        })

    # Sort by score descending
    candidates.sort(key=lambda x: x["score"], reverse=True)
    # Require an actual topic match; quality alone must not produce unrelated
    # Python recommendations for an unsupported topic.
    selected = [c for c in candidates if c["_relevance"] >= 0.25][:max_count]

    # An empty result is more honest than a fabricated universal fallback.
    if not selected:
        return []
    else:
        # Mark top-ranked candidate as primary
        selected[0]["is_primary"] = True

    for candidate in selected:
        candidate.pop("_relevance", None)

    return selected
