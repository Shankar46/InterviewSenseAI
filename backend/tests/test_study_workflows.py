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


def test_study_notes_use_the_explanation_first_style_without_hidden_exam_format():
    prompt = get_prompt(
        task="notes",
        topic="Explain how a concept works",
        mode="Explain",
    )

    assert "Clear academic explainer and study-note writer" in prompt
    assert "Start with a plain-language explanation" in prompt
    assert "include one concrete example when useful" in prompt
    assert "Do not force an exam-mark format unless the student explicitly asks" in prompt
    assert "Target length: 600" not in prompt

    legacy_explainer = get_prompt(task="explainer", topic="Explain how a concept works")
    assert "Clear academic explainer and study-note writer" in legacy_explainer


def test_explicit_exam_mark_request_keeps_its_requested_answer_length():
    prompt = get_prompt(
        task="notes",
        topic="Explain binary search as a 5-mark answer",
        mode="Explain",
    )

    assert "Generate ONLY a medium university exam answer worth 5 marks" in prompt
    assert "One brief worked example" in prompt
    assert "worth 2 marks" not in prompt
    assert "worth 10 marks" not in prompt


def test_study_plan_request_is_not_forced_into_exam_answer_format():
    prompt = get_prompt(
        task="notes",
        topic="Create a revision plan from my syllabus",
        mode="Explain",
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
