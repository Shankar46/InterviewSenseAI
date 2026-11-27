from backend.prompts import build_concept_guide_prompt, get_prompt


def test_assignment_prompt_infers_requested_help_without_writing_submission():
    prompt = get_prompt(
        task="assignment",
        topic="Help me plan my response against this brief",
    )

    assert "Academic learning and assignment coach" in prompt
    assert "Infer whether the student needs help understanding, planning, developing, or reviewing" in prompt
    assert "Ask one concise clarifying question only when a missing requirement would materially change the guidance." in prompt
    assert "do not write a complete ready-to-submit assignment" in prompt.lower()


def test_research_prompt_infers_next_step_without_inventing_sources():
    prompt = get_prompt(
        task="research",
        topic="Plan a literature search on urban heat",
    )

    assert "Research-methods tutor" in prompt
    assert "Infer the next useful step from the student's topic, sources, or draft" in prompt
    assert "do not begin with a fixed intake questionnaire" in prompt
    assert "Do not claim to have searched the live web" in prompt
    assert "Never fabricate references" in prompt
    assert "Do not generate a complete ready-to-submit research paper" in prompt


def test_exam_notes_explain_concepts_before_recall_points():
    for mode in ("2 Marks", "5 Marks", "10 Marks"):
        prompt = get_prompt(
            task="notes",
            topic="Explain how a concept works",
            mode=mode,
        )

        assert "Begin with an intuitive explanation of what problem the concept solves" in prompt
        assert "Explain how and why the parts relate" in prompt
        assert "Never substitute recall points for the explanation" in prompt

    two_mark_prompt = get_prompt(task="notes", topic="Explain a concept", mode="2 Marks")
    assert "one concrete example or use" in two_mark_prompt

    five_mark_prompt = get_prompt(task="notes", topic="Explain a concept", mode="5 Marks")
    assert "One brief worked example" in five_mark_prompt

    ten_mark_prompt = get_prompt(task="notes", topic="Explain a concept", mode="10 Marks")
    assert "## Intuition and the Problem It Solves" in ten_mark_prompt
    assert "## Worked Example" in ten_mark_prompt
    assert "## Exam Recap" in ten_mark_prompt


def test_study_plan_request_is_not_forced_into_exam_answer_format():
    prompt = get_prompt(
        task="notes",
        topic="Create a revision plan from my syllabus",
        mode="10 Marks",
    )

    assert "If the student asks for a quiz, revision plan, or help organizing notes" in prompt
    assert "Target length: 600–800 words" not in prompt


def test_concept_guide_teaches_mechanism_and_corrects_misconceptions():
    prompt = build_concept_guide_prompt(
        concept_title="Feedback loops",
        concept_content="A process where outputs influence later inputs.",
        concept_number=1,
        total_concepts=3,
    )

    assert "show why each step leads to the next" in prompt
    assert "### Common misconception" in prompt
    assert "one concrete example" in prompt.lower()
    assert "not standalone facts to memorize" in prompt
