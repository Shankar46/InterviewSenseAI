# backend/tests/test_blueprint_interview.py
import json
from io import BytesIO

from backend.tests.llm_fakes import ProviderError
from backend.services.interview.skill_extractor import extract_skills_from_context
from backend.services.interview.competency_mapper import build_competency_profile
from backend.services.interview.adaptive_engine import (
    AdaptiveEngine,
    DECISION_FOLLOW_UP,
    DECISION_DEEP_DIVE,
    DECISION_PRACTICAL_SCENARIO,
    DECISION_MOVE_TO_NEXT_SKILL,
)
from backend.services.interview.interview_evaluator import (
    compute_updated_mastery,
    evaluate_candidate_answer,
)


def test_skill_extractor_finds_required_and_claimed_skills():
    jd = "Looking for a backend engineer experienced in Python, Docker, and PostgreSQL databases."
    resume = "Built microservices using Python, Redis, and Docker on AWS."
    extracted = extract_skills_from_context("Backend Engineer", jd, resume)

    assert "Python" in extracted["jd_skills"]
    assert "PostgreSQL" in extracted["jd_skills"]
    assert "Docker" in extracted["all_skills"]
    assert "Redis" in extracted["resume_skills"]


def test_competency_mapper_prioritizes_overlap_and_sets_depth():
    jd = "Requirements: Python, SQL, System Design."
    resume = "Experience: 4 years with Python and SQL."
    profile = build_competency_profile("Senior Engineer", jd, resume, difficulty="challenging")

    assert len(profile) >= 2
    # Skills in both JD and resume should have higher importance
    python_comp = next((c for c in profile if c["skill"] == "Python"), None)
    assert python_comp is not None
    assert python_comp["importance"] >= 0.9
    assert python_comp["target_depth"] == "advanced"
    assert "resume" in python_comp["source"]
    assert "job_description" in python_comp["source"]


def test_adaptive_engine_strong_answer_leads_to_deep_dive():
    engine = AdaptiveEngine()
    competencies = [
        {"skill": "Python", "importance": 1.0, "target_depth": "advanced"},
        {"skill": "SQL", "importance": 0.8, "target_depth": "intermediate"},
    ]

    events = [
        {
            "question_id": "q1",
            "skill": "Python",
            "type": "fundamental",
            "question_text": "Explain mutable vs immutable objects in Python.",
            "answer_text": "Mutable objects can change in place while immutable objects create a new reference.",
        }
    ]

    last_eval = {
        "score": 8,
        "depth": 8,
        "gaps": [],
        "follow_up_needed": False,
    }

    decision = engine.decide_next_action(competencies, events, last_eval)
    assert decision["action"] in (DECISION_PRACTICAL_SCENARIO, DECISION_DEEP_DIVE)
    assert decision["next_question"]["skill"] == "Python"
    assert decision["next_question"]["type"] in ("practical", "deep_dive")


def test_adaptive_engine_weak_answer_probes_gap():
    engine = AdaptiveEngine()
    competencies = [
        {"skill": "Python", "importance": 1.0, "target_depth": "advanced"},
    ]

    events = [
        {
            "question_id": "q1",
            "skill": "Python",
            "type": "fundamental",
            "question_text": "Explain mutable vs immutable objects in Python.",
            "answer_text": "They are variables in Python.",
        }
    ]

    last_eval = {
        "score": 4,
        "depth": 3,
        "gaps": ["Did not explain memory reference sharing or in-place modification."],
        "follow_up_needed": True,
        "follow_up_reason": "Candidate provided vague non-technical answer.",
    }

    decision = engine.decide_next_action(competencies, events, last_eval)
    assert decision["action"] == DECISION_FOLLOW_UP
    assert decision["next_question"]["type"] == "follow_up"
    assert "elaborate" in decision["next_question"]["text"].lower() or "following up" in decision["next_question"]["text"].lower()


def test_adaptive_engine_switches_competency_after_coverage():
    engine = AdaptiveEngine()
    competencies = [
        {"skill": "Python", "importance": 1.0},
        {"skill": "SQL", "importance": 0.8},
    ]

    # Python has 3 events already
    events = [
        {"question_id": f"q{i}", "skill": "Python", "type": "stage", "question_text": "...", "answer_text": "..."}
        for i in range(1, 4)
    ]

    last_eval = {"score": 8, "depth": 8, "gaps": []}
    decision = engine.decide_next_action(competencies, events, last_eval)
    assert decision["action"] == DECISION_MOVE_TO_NEXT_SKILL
    assert decision["next_question"]["skill"] == "SQL"


def test_deterministic_mastery_calculation():
    # Fresh candidate (None)
    m1 = compute_updated_mastery(None, score_out_of_10=8, delta=0.05)
    assert m1 == 0.85

    # Second answer with score 9/10
    m2 = compute_updated_mastery(m1, score_out_of_10=9, delta=0.05)
    assert m2 > m1
    assert m2 <= 1.0


def test_interview_evaluator_returns_structured_model_result(provider):
    provider.push(json.dumps({
        "score": 8, "correctness": 8, "depth": 7, "reasoning": 8,
        "clarity": 8, "communication": 8, "strengths": ["Accurate distinction."],
        "gaps": [], "follow_up_needed": False, "follow_up_reason": "",
        "recommended_next_action": "DEEP_DIVE", "mastery_delta": 0.1,
    }))
    res = evaluate_candidate_answer(
        "Explain mutable and immutable objects in Python.",
        "Python",
        "Lists and dictionaries can be modified in place; tuples cannot be changed after creation.",
    )
    assert res["score"] == 8
    assert all(k in res for k in ("correctness", "depth", "reasoning", "clarity", "communication"))
    assert "strengths" in res
    assert "gaps" in res
    assert "mastery_update" in res


def test_interview_creation_requires_valid_chat_id(client, make_user):
    headers, _ = make_user()
    res = client.post(
        "/api/v1/interviews",
        json={
            "role": "Machine Learning Engineer",
            "company": "Anthropic",
            "job_description": "We require Python and SQL.",
            "resume_text": "Built ML pipelines with Python and SQL.",
            "domain": "it",
            "difficulty": "challenging",
        },
        headers=headers,
    )
    assert res.status_code == 400
    assert "A valid chat_id is required" in res.get_json()["message"]


def test_adaptive_interview_api_lifecycle(client, make_user, provider):
    headers, _ = make_user()
    chat_id = "test_iv_001"
    provider.push(json.dumps({
        "question": "How would you design a reliable Python service for the requirements in this role?"
    }))

    # Step 1: Create interview
    res = client.post(
        "/api/v1/interviews",
        data={
            "chat_id": chat_id,
            "role": "Machine Learning Engineer",
            "company": "Anthropic",
            "job_description": "We require solid Python, SQL, and Machine Learning engineering.",
            "domain": "it",
            "difficulty": "challenging",
            "resume_file": (BytesIO(b"Built deep learning pipelines with Python and SQL."), "resume.txt"),
        },
        headers=headers,
    )
    assert res.status_code == 201
    data = res.get_json()
    assert data["interview_id"] == chat_id
    assert len(data["competencies"]) >= 2
    assert "current_question" in data
    assert "Anthropic" in provider.last_prompt
    assert any("Python" in item["skill"] for item in data["competencies"])
    first_q = data["current_question"]

    # Failed AI evaluation must leave the question unanswered and allow a safe retry.
    provider.push(ProviderError(503))
    failed_res = client.post(
        f"/api/v1/interviews/{chat_id}/answers",
        json={"question_id": first_q["question_id"], "answer_text": "A substantive answer about the design."},
        headers=headers,
    )
    assert failed_res.status_code == 503
    events = client.get(f"/api/v1/interviews/{chat_id}", headers=headers).get_json()["events"]
    assert events[0]["answer_text"] is None

    evaluation_json = json.dumps({
        "score": 8, "correctness": 8, "depth": 8, "reasoning": 8,
        "clarity": 8, "communication": 8,
        "strengths": ["Clear explanation."], "gaps": [],
        "follow_up_needed": False, "follow_up_reason": "",
        "recommended_next_action": "PRACTICAL_SCENARIO", "mastery_delta": 0.1,
    })
    provider.push(evaluation_json, ProviderError(503))
    generation_failed_res = client.post(
        f"/api/v1/interviews/{chat_id}/answers",
        json={"question_id": first_q["question_id"], "answer_text": "A substantive answer about the design."},
        headers=headers,
    )
    assert generation_failed_res.status_code == 503
    events = client.get(f"/api/v1/interviews/{chat_id}", headers=headers).get_json()["events"]
    assert events[0]["answer_text"] is None

    provider.push(evaluation_json)
    provider.push(json.dumps({
        "question": "How would you apply that design to a production machine learning pipeline?"
    }))

    # Step 2: Answer question
    ans_res = client.post(
        f"/api/v1/interviews/{chat_id}/answers",
        json={
            "question_id": first_q["question_id"],
            "answer_text": "In Python, mutable objects like lists and dicts mutate in memory, whereas immutable objects like ints and strings assign a new memory address upon modification.",
        },
        headers=headers,
    )
    assert ans_res.status_code == 200
    ans_data = ans_res.get_json()
    assert "evaluation" in ans_data
    assert ans_data["evaluation"]["score"] >= 5
    assert ans_data["next_question"]["text"].startswith("How would you apply")
    call_count = provider.calls
    replay_res = client.post(
        f"/api/v1/interviews/{chat_id}/answers",
        json={
            "question_id": first_q["question_id"],
            "answer_text": "A substantive answer about the design.",
        },
        headers=headers,
    )
    assert replay_res.status_code == 200
    assert replay_res.get_json()["next_question"]["question_id"] == ans_data["next_question"]["question_id"]
    assert provider.calls == call_count

    # Step 3: Fetch report
    rep_res = client.get(f"/api/v1/interviews/{chat_id}/report", headers=headers)
    assert rep_res.status_code == 200
    rep_data = rep_res.get_json()
    assert rep_data["overall_score"] >= 5
    assert "recommendation" in rep_data
    assert rep_data["breakdown"][0]["question"] == first_q["text"]
    history = client.get("/api/v1/interviews/history", headers=headers)
    assert history.status_code == 200
    assert any(item["interview_id"] == chat_id and item["answer_count"] == 1 for item in history.get_json())

    # Starting again in this chat removes the prior adaptive state.
    provider.push(json.dumps({"question": "What is your approach to validating a model in production?"}))
    restart_res = client.post(
        "/api/v1/interviews",
        json={"chat_id": chat_id, "role": "ML Engineer", "company": "Anthropic"},
        headers=headers,
    )
    assert restart_res.status_code == 201
    restarted_events = client.get(f"/api/v1/interviews/{chat_id}", headers=headers).get_json()["events"]
    assert len(restarted_events) == 1
    assert restarted_events[0]["answer_text"] is None


def test_hr_interview_starts_with_behavioral_competencies(client, make_user, provider, chat_id):
    headers, _ = make_user()
    provider.push(json.dumps({"question": "Tell me about a time you handled a disagreement on a team."}))
    response = client.post(
        "/api/v1/interviews",
        json={"chat_id": chat_id, "role": "Machine Learning Engineer", "round_type": "hr"},
        headers=headers,
    )
    assert response.status_code == 201, response.get_json()
    data = response.get_json()
    assert {item["skill"] for item in data["competencies"]} == {"Behavioral Judgment", "Communication", "Ownership"}
    assert data["current_question"]["skill"] == "Behavioral Judgment"
