# backend/tests/test_blueprint_learning.py
import time
import pytest
from backend.services.learning.concept_schema import ConceptSchema, LearningSessionSchema, VisualRecommendation
from backend.services.learning.visual_planner import plan_visual
from backend.services.learning.diagram_service import generate_diagram
from backend.services.learning.animation_service import generate_animation
from backend.services.learning.video_service import build_storyboard_and_script, NarratedExplainerVideoProvider
from backend.services.learning.concept_extractor import _extract_concepts_fallback
from backend.services.learning import learning_service


def test_visual_planner_recommends_diagram_for_hierarchies():
    rec = plan_visual(
        concept_title="Database Taxonomy",
        definition="Classification of relational versus non-relational database architectures.",
        explanation="Analyzing hierarchical tree structures and entity schema relationships.",
        key_points=["Relational schema", "Document stores", "Graph databases"],
    )
    assert not rec.video_worthwhile
    assert "diagram" in rec.recommended
    assert "diagram or labelled mindmap" in rec.reason.lower() or "diagram" in rec.reason.lower()


def test_visual_planner_recommends_animation_for_algorithms():
    rec = plan_visual(
        concept_title="Quicksort Partitioning",
        definition="An ordered algorithm that rearranges elements around a pivot value.",
        explanation="The process executes step-by-step through a loop, shifting pointers and swapping state.",
        key_points=["Choose pivot", "Partition step", "Recursive divide"],
    )
    assert not rec.video_worthwhile
    assert "animation" in rec.recommended
    assert "animation" in rec.reason.lower()


def test_visual_planner_identifies_video_worthwhile_for_complex_systems():
    rec = plan_visual(
        concept_title="Distributed Consensus via Raft",
        definition="A multi-stage fault-tolerant consensus algorithm across distributed nodes.",
        explanation=(
            "Nodes transition through leader election, log replication, and heartbeat states. "
            "In real-world networks, network partitions create split-brain challenges that require "
            "term numbers and quorum acknowledgments across an end-to-end distributed topology."
        ),
        key_points=["Leader election", "Log replication", "Split-brain invariants", "Heartbeat checks"],
    )
    assert rec.video_worthwhile
    assert "video" in rec.recommended
    assert rec.generation_priority == "high"


def test_diagram_service_generates_mermaid_and_svg():
    concept = {
        "title": "Supervised Learning",
        "definition": "Learning a mapping from labelled examples.",
        "key_points": ["Labelled dataset", "Cost function optimization", "Generalization"],
        "example": "Housing price prediction model",
    }
    diagram = generate_diagram(concept)
    assert diagram["format"] == "diagram"
    assert "graph TD" in diagram["mermaid_code"] or "mindmap" in diagram["mermaid_code"]
    assert "<svg" in diagram["svg"]
    assert "Supervised Learning" in diagram["svg"]


def test_animation_service_generates_interactive_stages():
    concept = {
        "title": "Binary Search",
        "definition": "Locating a target value within a sorted array.",
        "explanation": "Calculates midpoint and discards the irrelevant half.",
        "key_points": ["Calculate mid", "Compare target", "Shrink boundary"],
        "example": "Searching in sorted integers.",
    }
    anim = generate_animation(concept)
    assert anim["format"] == "animation"
    assert anim["total_steps"] >= 3
    assert len(anim["stages"]) >= 3
    assert "play" in anim["interactive_controls"]
    assert anim["stages"][0]["active_element"] == "node-input"
    assert anim["stages"][-1]["state_badge"] == "Completed"


def test_video_storyboard_and_provider_assembly():
    concept = {
        "title": "Neural Network Backpropagation",
        "definition": "Computing error gradients using the chain rule.",
        "explanation": "Propagates partial derivatives backward from output layer to update weights.",
        "key_points": ["Forward pass", "Loss computation", "Gradient calculation", "Weight update"],
        "example": "Training an image classification model.",
    }
    pkg = build_storyboard_and_script(concept)
    assert len(pkg["storyboard"]) == 4
    assert "Backpropagation" in pkg["narration_script"]

    provider = NarratedExplainerVideoProvider()
    job_id = provider.create_job(pkg["storyboard"], pkg["narration_script"], {})
    assert job_id.startswith("prov_")

    status = provider.get_job_status(job_id)
    assert status["status"] in ("processing", "completed")

    # Fast forward time to trigger completion
    time.sleep(2.1)
    status_done = provider.get_job_status(job_id)
    assert status_done["status"] == "completed"

    result = provider.get_result(job_id)
    assert result["format"] == "video"
    assert "WEBVTT" in result["captions_vtt"]
    assert len(result["scenes"]) == 4


def test_concept_extractor_fallback_creates_valid_schema():
    notes = """
## Introduction to Cloud Computing
Cloud computing delivers computing services over the internet.

## Virtualization and Containers
- Hypervisors abstract physical hardware.
- Containers package code and dependencies together.
- Offers fast startup and portability.

## High Availability and Auto-Scaling
- Load balancers distribute incoming traffic.
- Auto-scalers dynamically adjust replica counts based on metrics.
- Prevents cascading service degradation.
"""
    schema = _extract_concepts_fallback("Cloud Computing", "Infrastructure", notes)
    assert isinstance(schema, LearningSessionSchema)
    assert schema.topic == "Cloud Computing"
    assert len(schema.concepts) >= 2
    for c in schema.concepts:
        assert isinstance(c, ConceptSchema)
        assert c.visual_recommendation.reason


def test_learning_session_requires_valid_chat_id(client, make_user):
    headers, username = make_user()
    res = client.post(
        "/api/v1/learning/sessions",
        json={"topic": "Neural Networks", "subject": "Machine Learning", "mode": "5 Marks"},
        headers=headers,
    )
    assert res.status_code == 400
    assert "A valid chat_id is required" in res.get_json()["message"]


def test_learning_and_visual_api_flow(client, make_user, monkeypatch):
    headers, username = make_user()
    monkeypatch.setattr(
        "backend.services.learning.learning_service.generate_notes",
        lambda **kw: "## Supervised Learning\nLearning from labelled data.\n- Minimizes cost function\n- Predicts unseen targets",
    )
    chat_id = "test_chat_001"

    # Step 1: Create session
    res = client.post(
        "/api/v1/learning/sessions",
        json={"chat_id": chat_id, "topic": "Supervised Learning", "subject": "Machine Learning", "mode": "5 Marks"},
        headers=headers,
    )
    assert res.status_code == 201
    data = res.get_json()
    assert "session_id" in data
    assert len(data["concepts"]) >= 1
    session_id = data["session_id"]
    concept_id = data["concepts"][0]["concept_id"]

    # Step 2: Retrieve concept
    c_res = client.get(f"/api/v1/learning/concepts/{concept_id}", headers=headers)
    assert c_res.status_code == 200
    concept_data = c_res.get_json()
    assert concept_data["concept_id"] == concept_id

    # Step 3: Update progress
    p_res = client.patch(
        f"/api/v1/learning/concepts/{concept_id}/progress",
        json={"status": "in_progress", "mastery_score": 0.75},
        headers=headers,
    )
    assert p_res.status_code == 200
    assert p_res.get_json()["status"] == "in_progress"
    assert p_res.get_json()["mastery_score"] == 0.75

    # Step 4: Request visual (Diagram)
    v_res = client.post(
        f"/api/v1/concepts/{concept_id}/visuals",
        json={"format": "diagram"},
        headers=headers,
    )
    assert v_res.status_code in (200, 202)
    job_info = v_res.get_json()
    assert "job_id" in job_info

    # Poll status until completed (it executes asynchronously in thread pool)
    time.sleep(1.0)
    job_res = client.get(f"/api/v1/visual-jobs/{job_info['job_id']}", headers=headers)
    assert job_res.status_code == 200
    job_status = job_res.get_json()
    assert job_status["status"] in ("processing", "completed")

    # Step 5: Video confirmation policy check
    vid_res = client.post(
        f"/api/v1/concepts/{concept_id}/visuals",
        json={"format": "video", "force_generation": False},
        headers=headers,
    )
    assert vid_res.status_code == 200
    vid_data = vid_res.get_json()
    if vid_data.get("status") == "confirmation_required":
        assert "A diagram or animation explains" in vid_data["message"]
        # Now force generation
        vid_forced = client.post(
            f"/api/v1/concepts/{concept_id}/visuals",
            json={"format": "video", "force_generation": True},
            headers=headers,
        )
        assert vid_forced.status_code in (200, 202)
