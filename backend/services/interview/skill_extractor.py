# backend/services/interview/skill_extractor.py
import re
from typing import Any, Dict, List, Set

_COMMON_TECH_SKILLS = [
    "Python", "JavaScript", "TypeScript", "Java", "C++", "Go", "Rust", "SQL",
    "PostgreSQL", "MySQL", "MongoDB", "Redis", "Docker", "Kubernetes", "AWS",
    "GCP", "Azure", "Machine Learning", "Deep Learning", "NLP", "Computer Vision",
    "PyTorch", "TensorFlow", "FastAPI", "Flask", "Django", "React", "Node.js",
    "REST APIs", "GraphQL", "System Design", "Microservices", "Data Structures",
    "Algorithms", "Git", "CI/CD", "Linux", "Distributed Systems", "Data Engineering"
]


def extract_skills_from_context(
    role: str,
    job_description: str,
    resume_text: str,
    domain: str = "it",
) -> Dict[str, Any]:
    """
    Extract technical and professional skills prioritized by JD requirements and Resume claims.
    """
    combined_jd = f"{role} {job_description}".lower()
    combined_resume = (resume_text or "").lower()

    jd_skills: Set[str] = set()
    resume_skills: Set[str] = set()

    for skill in _COMMON_TECH_SKILLS:
        pattern = r"\b" + re.escape(skill.lower()) + r"\b"
        if re.search(pattern, combined_jd):
            jd_skills.add(skill)
        if re.search(pattern, combined_resume):
            resume_skills.add(skill)

    # Fallback if no specific skills matched
    if not jd_skills and not resume_skills:
        if domain == "it":
            jd_skills = {"Python", "SQL", "Data Structures", "System Design"}
        else:
            jd_skills = {"Problem Solving", "Communication", "Data Analysis"}

    return {
        "jd_skills": list(jd_skills),
        "resume_skills": list(resume_skills),
        "all_skills": list(jd_skills.union(resume_skills)),
    }
