# backend/services/interview/competency_mapper.py
from typing import Any, Dict, List
from backend.services.interview.skill_extractor import extract_skills_from_context


def build_competency_profile(
    role: str,
    job_description: str,
    resume_text: str,
    domain: str = "it",
    difficulty: str = "challenging",
    round_type: str = "tech",
) -> List[Dict[str, Any]]:
    """
    Build a prioritized competency profile mapping required and claimed skills
    with relative importance and target depth.
    """
    if round_type == "hr":
        return [
            {"skill": skill, "importance": weight, "source": ["behavioral_interview"],
             "target_depth": "intermediate", "mastery_score": None}
            for skill, weight in (("Behavioral Judgment", 1.0), ("Communication", 0.9), ("Ownership", 0.8))
        ]

    extracted = extract_skills_from_context(role, job_description, resume_text, domain)
    jd_skills = set(extracted["jd_skills"])
    resume_skills = set(extracted["resume_skills"])
    all_skills = sorted(list(jd_skills.union(resume_skills)))

    # Determine default target depth based on requested difficulty
    base_depth = "advanced" if difficulty in {"challenging", "hard"} else "intermediate"

    competencies = []
    for skill in all_skills:
        source = []
        importance = 0.6
        if skill in jd_skills:
            source.append("job_description")
            importance += 0.3
        if skill in resume_skills:
            source.append("resume")
            importance += 0.2
        importance = min(1.0, round(importance, 2))

        # Target depth
        if importance >= 0.9:
            target_depth = base_depth
        elif importance >= 0.7:
            target_depth = "intermediate"
        else:
            target_depth = "beginner"

        competencies.append({
            "skill": skill,
            "importance": importance,
            "source": source,
            "target_depth": target_depth,
            "mastery_score": None,
        })

    # Sort descending by importance
    competencies.sort(key=lambda c: c["importance"], reverse=True)
    return competencies[:6]  # Focus on top 6 core competencies
