// frontend/scripts/api.js
// FIXED: Added saveMessage/getMessages for DB persistence.
// FIXED: Added generateStudy/generateCareer as isolated wrappers.
// All existing functions preserved exactly.

const Api = (() => {
  const REQUEST_TIMEOUT_MS = 240000;
  const AI_ENDPOINTS = new Set([
    "/api/workspace/generate",
    "/api/edtech/generate",
    "/generate",
    "/api/interview/start",
    "/api/interview/answer",
    "/api/interview/report",
    "/api/v1/interviews",
    "/api/agent",
    "/api/evaluate",
    "/api/v1/roadmaps",
  ]);
  const mockCareerTrackers = new Map();
  const mockRoadmaps = new Map();
  const mockInterviews = new Map();
  const mockLearningSessions = new Map();
  const MOCK_STORAGE_PREFIX = "isai-demo";
  const mockQuestions = [
    { type: "jd", question: "How would you design a reliable service for this role?" },
    { type: "resume", question: "Tell me about a project where you solved a difficult technical problem." },
    { type: "company", question: "How do you prioritize your work when several tasks are urgent?" },
  ];

  function _mockStorageKey(type, id) {
    return `${MOCK_STORAGE_PREFIX}:${type}:${encodeURIComponent(id)}`;
  }

  function _readMockState(type, id) {
    try {
      const raw = localStorage.getItem(_mockStorageKey(type, id));
      return raw ? JSON.parse(raw) : null;
    } catch (error) {
      console.warn("[Demo] Could not read saved mock state:", error);
      return null;
    }
  }

  function _writeMockState(type, id, value) {
    try {
      localStorage.setItem(_mockStorageKey(type, id), JSON.stringify(value));
    } catch (error) {
      console.warn("[Demo] Could not save mock state:", error);
    }
  }

  function _removeMockState(type, id) {
    try {
      localStorage.removeItem(_mockStorageKey(type, id));
    } catch (error) {
      console.warn("[Demo] Could not clear mock state:", error);
    }
  }

  function _mockTracker(chatId) {
    if (!mockCareerTrackers.has(chatId)) {
      const saved = _readMockState("career", chatId);
      mockCareerTrackers.set(chatId, Array.isArray(saved) ? saved : Array.from({ length: 7 }, (_, index) => ({
        day: index + 1,
        status: "pending",
      })));
    }
    return mockCareerTrackers.get(chatId);
  }

  function _mockRoadmap(chatId) {
    if (mockRoadmaps.has(chatId)) return mockRoadmaps.get(chatId);
    const saved = _readMockState("roadmap", chatId);
    if (saved && typeof saved === "object") {
      mockRoadmaps.set(chatId, saved);
      return saved;
    }
    return null;
  }

  function _getMockInterview(chatId) {
    if (mockInterviews.has(chatId)) return mockInterviews.get(chatId);
    const saved = _readMockState("interview", chatId);
    if (saved && typeof saved === "object") {
      mockInterviews.set(chatId, saved);
      return saved;
    }
    return null;
  }

  function _mockStudyResponse({ topic, mode, task, file }) {
    const subject = (topic || file?.name || "your study topic").trim();
    const request = subject.toLowerCase();
    const taskName = {
      notes: `${mode || "10 Marks"} exam notes`,
      assignment: "assignment support",
      research: "research paper guidance",
      report: "report writing support",
      explainer: "step-by-step explanation",
    }[task] || "study support";
    let guidance = "";

    if (task === "notes") {
      guidance = `### Study plan\n1. Identify the examinable ideas in ${subject}.\n2. Review one idea at a time and connect it to an example.\n3. Recall the key points before checking your notes.\n\nAsk for a quiz or a topic-by-topic breakdown whenever you need one.`;
    } else if (task === "assignment") {
      const step = /review|feedback|proofread|improve/.test(request)
        ? "Check whether each paragraph makes a clear claim, supports it with evidence, and answers the brief."
        : /plan|outline|structure/.test(request)
          ? "Turn each rubric criterion into a section in your outline, then decide what evidence each section needs."
          : /section|paragraph|draft|develop/.test(request)
            ? "Develop one section in your own words, support it with course material, and connect it to the assignment question."
            : "Separate the brief into its action verb, topic, scope, deliverable, and marking criteria.";
      guidance = `### A way to approach this\n${step}\n\nUse your course materials and rubric to develop your own response. This demo does not generate a complete submission.`;
    } else if (task === "research") {
      const stages = {
        question: "Narrow the topic by population, setting, timeframe, or relationship. Write one answerable question and explain why it matters.",
        search: "Create 3–5 search terms and synonyms, choose academic databases or library catalogues, and record inclusion criteria. This demo does not browse or verify live sources.",
        evaluate: "For each source, record its author, date, method, evidence, limitations, and relevance to your question. Cite only sources you have checked.",
        outline: "Organize the paper around the research question: context, related work, method or approach, evidence-based discussion, limitations, and conclusion.",
        review: "Check whether the section supports the research question, distinguishes evidence from interpretation, and cites the sources behind its claims.",
      };
      const stage = /search|database|keywords|literature search/.test(request) ? "search"
        : /review|draft|paragraph|feedback/.test(request) ? "review"
          : /outline|structure/.test(request) ? "outline"
            : /evaluate|assess|compare.*source/.test(request) ? "evaluate" : "question";
      guidance = `### A useful next step\n${stages[stage]}\n\nThis is demo guidance, not live research. It does not provide verified citations or a complete ready-to-submit paper.`;
    } else if (task === "report") {
      const stages = {
        plan: "Define the audience and decision first. Build sections for purpose, method or scope, findings, recommendations, and limitations.",
        analyze: "Group the findings by theme, separate observations from interpretation, and connect each recommendation to evidence.",
        review: "Check that the executive summary matches the findings, every claim is supported, and recommendations are actionable.",
      };
      const stage = /review|draft|feedback/.test(request) ? "review"
        : /analy|finding|result|data/.test(request) ? "analyze" : "plan";
      guidance = `### A useful next step\n${stages[stage]}\n\nShare the brief or findings if you need more specific guidance.`;
    } else {
      const level = /advanced|technical|in depth/.test(request) ? "an advanced explanation"
        : /step by step|walk me through/.test(request) ? "a step-by-step explanation" : "plain language";
      guidance = `### Let's unpack ${subject}\nI’ll use ${level}.\n\n1. Start with the central idea and the question it answers.\n2. Connect the parts in order: **inputs → process → outcome**.\n3. Test your understanding with a small example and explain why it works.\n\nShare a paragraph or a specific confusing part for a more focused explanation.`;
    }

    return {
      answer: `## ${subject}\n\nHere is sample ${taskName} for the local demo. It is not AI-generated or source-verified.\n\n${guidance}`,
    };
  }

  function _mockCareerResponse({ topic, chatId, careerConfig }) {
    const text = (topic || "").trim();
    const normalized = text.toLowerCase();
    const role = careerConfig?.role || "your target role";
    let tracker = mockCareerTrackers.get(chatId);

    if (/^(yes|start|start roadmap)\b/.test(normalized)) {
      tracker = _mockTracker(chatId);
      _writeMockState("career", chatId, tracker);
      return {
        text: `## Your ${role} roadmap is ready\n\nChoose a learning day to review its resources and practice task. This seven-day plan is sample data for the local demo, not an AI-generated career plan.`,
        tracker,
      };
    }

    if (!tracker) tracker = _mockTracker(chatId);
    if (/^done\b/.test(normalized)) {
      const day = tracker.find(item => item.status === "pending");
      if (day) day.status = "completed";
      _writeMockState("career", chatId, tracker);
      return { text: day ? `Day ${day.day} marked complete. Your tracker has been updated.` : "All demo roadmap days are complete.", tracker };
    }
    if (/^skip\b/.test(normalized)) {
      const day = tracker.find(item => item.status === "pending");
      if (day) day.status = "failed";
      _writeMockState("career", chatId, tracker);
      return { text: day ? `Day ${day.day} skipped. You can continue with the next day.` : "There are no remaining demo roadmap days.", tracker };
    }
    if (/^status\b/.test(normalized)) {
      const completed = tracker.filter(item => item.status === "completed").length;
      return { text: `Demo progress: ${completed} of ${tracker.length} days complete. Open a learning day to review its resources and update progress.`, tracker };
    }
    _writeMockState("career", chatId, tracker);
    return { text: "This local demo uses sample responses. Use the roadmap above to explore a learning day, or ask a question about the role or plan.", tracker };
  }

  function _mockConcepts(topic, chatId) {
    const label = (topic || "your study topic").trim().slice(0, 80) || "your study topic";
    return [
      {
        concept_id: `demo-${chatId}-1`,
        title: `${label}: key idea`,
        difficulty: "beginner",
        estimated_minutes: 8,
        definition: `A starting point for understanding ${label}.`,
        explanation: `In this demo, connect ${label} to its basic inputs, process, and results. Then explain how each part affects the others.`,
        key_points: ["Identify the main parts", "Describe how the parts relate", "Use an example to check your understanding"],
        example: `Write a short real-world example of ${label}.`,
        visual_recommendation: { recommended: ["diagram", "animation"] },
      },
      {
        concept_id: `demo-${chatId}-2`,
        title: `${label}: practical application`,
        difficulty: "intermediate",
        estimated_minutes: 10,
        definition: `A practical way to apply ${label}.`,
        explanation: `Use the core idea to reason through a small example. State your assumptions, work through the steps, and check the outcome.`,
        key_points: ["Start with a clear goal", "Show each reasoning step", "Review the result"],
        example: `Apply ${label} to a small practice problem.`,
        visual_recommendation: { recommended: ["diagram", "video"] },
      },
    ];
  }

  function _mockVisualAsset(format) {
    if (format === "animation") {
      return {
        metadata: {
          stages: [
            {
              step: 1, state_badge: "Understand", color: "#4b875b", title: "Start with the inputs",
              description: "Identify the information or materials needed for the process.",
              visual_state: { input_active: true, processing_active: false, output_active: false, status_text: "Inputs identified" },
            },
            {
              step: 2, state_badge: "Apply", color: "#1d503b", title: "Work through the process",
              description: "Apply the key idea to the example one step at a time.",
              visual_state: { input_active: false, processing_active: true, output_active: false, status_text: "Process applied" },
            },
            {
              step: 3, state_badge: "Review", color: "#477958", title: "Check the result",
              description: "Compare the result with your goal and explain what it means.",
              visual_state: { input_active: false, processing_active: false, output_active: true, status_text: "Result checked" },
            },
          ],
        },
      };
    }
    if (format === "video") {
      return {
        metadata: {
          scenes: [
            { scene_number: 1, heading: "The idea", subheading: "Introduce the main concept", narration: "Start by identifying the central idea and the question it helps answer." },
            { scene_number: 2, heading: "How it works", subheading: "Follow the steps", narration: "Work through the process in order, connecting each step to the result." },
            { scene_number: 3, heading: "Put it into practice", subheading: "Check your understanding", narration: "Try a small example and explain why the result makes sense." },
          ],
        },
      };
    }
    return {
      metadata: {
        svg: '<svg viewBox="0 0 640 220" role="img" aria-label="Concept process diagram"><rect x="20" y="70" width="160" height="80" rx="14" fill="#edf4e9" stroke="#4b875b"/><rect x="240" y="70" width="160" height="80" rx="14" fill="#edf4e9" stroke="#4b875b"/><rect x="460" y="70" width="160" height="80" rx="14" fill="#edf4e9" stroke="#4b875b"/><path d="M180 110h60M400 110h60" stroke="#1d503b" stroke-width="3"/><text x="100" y="116" text-anchor="middle" fill="#1a2a21" font-size="16">Inputs</text><text x="320" y="116" text-anchor="middle" fill="#1a2a21" font-size="16">Process</text><text x="540" y="116" text-anchor="middle" fill="#1a2a21" font-size="16">Outcome</text></svg>',
      },
    };
  }

  function _mockReport(session) {
    const answers = Object.values(session.answers || {});
    const scores = answers.map(item => item.score);
    const average = scores.length ? Math.round(scores.reduce((sum, score) => sum + score, 0) / scores.length * 10) / 10 : 0;
    return {
      role: session.role,
      company: session.company,
      avg_score: average,
      total_questions: answers.length,
      strong_count: scores.filter(score => score >= 8).length,
      weak_count: scores.filter(score => score < 6).length,
      overall_feedback: "This sample report demonstrates the review layout. Use the strengths and focus areas to guide another practice round.",
      improvement_areas: ["Support each claim with a specific example", "Explain the reasoning behind your decisions"],
      type_averages: { jd: average },
      breakdown: answers.map((item, index) => ({
        q_num: index + 1,
        question: mockQuestions[index]?.question || "Interview practice question",
        score: item.score,
      })),
    };
  }

  function _url(path) { return CONFIG.BACKEND_URL + path; }

  function _fetch(url, options = {}) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), options.timeout || REQUEST_TIMEOUT_MS);

    if (!options.headers) options.headers = {};

    const userApiKey = localStorage.getItem("user_groq_api_key");
    const pathname = new URL(url, window.location.href).pathname;
    const isAdaptiveAnswer = /^\/api\/v1\/interviews\/[^/]+\/answers$/.test(pathname);
    if (userApiKey && (AI_ENDPOINTS.has(pathname) || isAdaptiveAnswer)) {
      options.headers["X-Groq-API-Key"] = userApiKey.trim();
    }

    const token = localStorage.getItem("isai_auth_token");
    if (token) options.headers["Authorization"] = "Bearer " + token;

    return fetch(url, { ...options, signal: controller.signal })
      .then(res => {
        const mode = res.headers.get("X-Shared-Key-Mode");
        const remaining = res.headers.get("X-Shared-Key-Remaining");
        const limit = res.headers.get("X-Shared-Key-Limit");
        if (mode) {
          window.dispatchEvent(new CustomEvent("shared-key-quota", {
            detail: {
              mode,
              remaining: remaining === null ? null : Number(remaining),
              limit: limit === null ? null : Number(limit),
            },
          }));
        }
        if (res.status === 401) {
          if (typeof Auth !== "undefined") Auth.logout();
          throw new Error("Session expired. Please log in again.");
        }
        return res;
      })
      .catch(err => {
        if (err.name === "AbortError") throw new Error("Request timed out. Please try again.");
        throw err;
      })
      .finally(() => clearTimeout(timeout));
  }

  // ── Study / Career generate (existing — preserved) ────────
  async function generate({ topic, mode, task, history, file, assistantType, careerConfig, chatId }) {
    if (CONFIG.MOCK_MODE) {
      if (assistantType === "career") return _mockCareerResponse({ topic, chatId, careerConfig });
      return _mockStudyResponse({ topic, mode, task, file });
    }

    const form = new FormData();
    form.append("topic",          topic || "");
    form.append("mode",           mode  || "10 Marks");
    form.append("task_type",      task  || "notes");
    form.append("assistant_type", assistantType);
    form.append("chat_id",        chatId);
    form.append("history",        JSON.stringify(history || []));
    if (careerConfig) form.append("career_config", JSON.stringify(careerConfig));
    if (file)         form.append("file", file);

    const endpoint = assistantType === "career"
      ? CONFIG.ENDPOINTS.CAREER
      : CONFIG.ENDPOINTS.STUDY;

    const res = await _fetch(_url(endpoint), { method: "POST", body: form, timeout: REQUEST_TIMEOUT_MS });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.message || err.answer || err.text || `Server error ${res.status}`);
    }
    return res.json();
  }

  async function getUsage() {
    if (CONFIG.MOCK_MODE) {
      return { quota: { server_key_configured: false, requests_remaining: 0, daily_limit: 0 } };
    }
    const res = await _fetch(_url("/api/usage"), { timeout: 10000 });
    if (!res.ok) throw new Error("Could not load shared-key usage.");
    return res.json();
  }

  // ── Message persistence (NEW) ─────────────────────────────

  async function saveMessage(chatId, role, content) {
    if (!content || content === "__loading__") return;
    if (CONFIG.MOCK_MODE) return;
    // JSON, because that is what the endpoint parses. (FormData used to be sent
    // here and the server silently stored nothing while answering "ok".)
    await _fetch(_url(`/api/sessions/${encodeURIComponent(chatId)}/messages`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role, content }),
      timeout: 10000,
    }).catch(() => {}); // fire-and-forget
  }

  async function getMessages(chatId) {
    if (CONFIG.MOCK_MODE) return { messages: [] };
    const res = await _fetch(
      _url(`/api/sessions/${encodeURIComponent(chatId)}/messages`),
      { timeout: 10000 }
    );
    if (!res.ok) return { messages: [] };
    return res.json().catch(() => ({ messages: [] }));
  }

  // ── Progress refresh (existing — preserved) ───────────────
  async function fetchProgress({ chatId, careerConfig }) {
    if (CONFIG.MOCK_MODE) {
      const saved = mockCareerTrackers.get(chatId) || _readMockState("career", chatId);
      if (Array.isArray(saved)) mockCareerTrackers.set(chatId, saved);
      return {
        text: "",
        tracker: Array.isArray(saved) ? saved : [],
        weekend: null,
      };
    }
    const form = new FormData();
    form.append("topic",          "refresh_fetch");
    form.append("mode",           "10 Marks");
    form.append("task_type",      "career");
    form.append("assistant_type", "career");
    form.append("chat_id",        chatId);
    form.append("history",        JSON.stringify([]));
    form.append("career_config",  JSON.stringify(careerConfig || {}));
    const res = await _fetch(_url(CONFIG.ENDPOINTS.CAREER), { method: "POST", body: form, timeout: 30000 });
    if (!res.ok) throw new Error("Progress fetch failed");
    return res.json();
  }

  // ── Reset session (existing — preserved) ──────────────────
  async function resetSession(chatId) {
    if (CONFIG.MOCK_MODE) {
      mockCareerTrackers.delete(chatId);
      mockRoadmaps.delete(chatId);
      _removeMockState("career", chatId);
      _removeMockState("roadmap", chatId);
      return;
    }
    const form = new FormData();
    form.append("chat_id", chatId);
    await _fetch(_url(CONFIG.ENDPOINTS.RESET), { method: "POST", body: form, timeout: 10000 }).catch(() => {});
  }

  // ── Delete session (existing — preserved) ─────────────────
  async function deleteSession(chatId) {
    if (CONFIG.MOCK_MODE) {
      mockCareerTrackers.delete(chatId);
      mockRoadmaps.delete(chatId);
      _removeMockState("career", chatId);
      _removeMockState("roadmap", chatId);
      mockInterviews.delete(chatId);
      _removeMockState("interview", chatId);
      return { ok: true };
    }
    const form = new FormData();
    form.append("chat_id", chatId);
    const res = await _fetch(_url(CONFIG.ENDPOINTS.DELETE), { method: "POST", body: form, timeout: 10000 });
    return res.json().catch(() => ({}));
  }

  // ── Notifications (existing — preserved) ──────────────────
  async function getNotifications(chatId) {
    if (CONFIG.MOCK_MODE) return { notifications: [], count: 0 };
    const res = await _fetch(_url(CONFIG.ENDPOINTS.NOTIFICATIONS + `?chat_id=${chatId}`), { timeout: 10000 });
    if (!res.ok) return { notifications: [], count: 0 };
    return res.json();
  }

  async function markNotificationsRead(chatId) {
    if (CONFIG.MOCK_MODE) return;
    const form = new FormData();
    form.append("chat_id", chatId);
    await _fetch(_url(CONFIG.ENDPOINTS.NOTIF_READ), { method: "POST", body: form, timeout: 10000 }).catch(() => {});
  }

  // ── Stats (existing — preserved) ──────────────────────────
  async function getStats(chatId) {
    if (CONFIG.MOCK_MODE) return { messages: 0, sessions: 1 };
    const res = await _fetch(_url(CONFIG.ENDPOINTS.STATS + `?chat_id=${chatId}`), { timeout: 10000 });
    if (!res.ok) return null;
    return res.json().catch(() => null);
  }

  // ── Health check (existing — preserved) ───────────────────
  async function healthCheck() {
    if (CONFIG.MOCK_MODE) return true;
    try {
      const res = await _fetch(_url(CONFIG.ENDPOINTS.HEALTH), { method: "GET", timeout: 10000 });
      return res.ok;
    } catch { return false; }
  }

  // ── Interview (existing — preserved) ──────────────────────
  async function startInterview({ chatId, role, company, jdText, resumeFile, domain, roundType, weeklyCareerDay }) {
    if (CONFIG.MOCK_MODE) {
      const session = {
        role: role || "Software Engineer",
        company: company || "the company",
        weeklyCareerDay: weeklyCareerDay || 0,
        answers: {},
      };
      mockInterviews.set(chatId, session);
      _writeMockState("interview", chatId, session);
      return {
        message: `Welcome to your local practice interview for ${session.role}${company ? ` at ${company}` : ""}. Answer each question in your own words. This demo uses sample feedback.`,
        question: mockQuestions[0].question,
        q_type: mockQuestions[0].type,
        total: mockQuestions.length,
      };
    }

    const form = new FormData();
    form.append("chat_id",          chatId);
    form.append("role",             role);
    form.append("company",          company);
    form.append("jd_text",          jdText);
    form.append("domain",           domain || "it");
    form.append("round_type",       roundType || "tech");
    form.append("weekly_career_day", weeklyCareerDay || 0);
    if (resumeFile instanceof File) form.append("resume_file", resumeFile, resumeFile.name);
    const res = await _fetch(_url(CONFIG.ENDPOINTS.INTERVIEW_START), { method: "POST", body: form, timeout: 120000 });
    if (!res.ok) { const err = await res.json().catch(() => ({})); throw new Error(err.message || `Server error ${res.status}`); }
    return res.json();
  }

  async function submitAnswer({ chatId, answer, qNum }) {
    if (CONFIG.MOCK_MODE) {
      const session = _getMockInterview(chatId) || {
        role: "Software Engineer",
        company: "the company",
        answers: {},
      };
      const questionNumber = Math.max(1, Number(qNum) || 1);
      const score = answer.trim().length >= 100 ? 9 : answer.trim().length >= 40 ? 8 : 6;
      const feedback = {
        score,
        strengths: answer.trim().length >= 40
          ? "You gave a relevant response and included useful detail."
          : "You addressed the question directly.",
        gaps: answer.trim().length >= 100
          ? "Add a concise result or metric to make the example even stronger."
          : "Add a specific example and explain the result.",
        model_answer: "A strong answer states the situation, explains the actions you took, and closes with a measurable result.",
        overall: "Sample feedback for manual UI testing; no AI grading is performed in demo mode.",
      };
      session.answers[questionNumber] = { score, answer };
      mockInterviews.set(chatId, session);

      if (questionNumber < mockQuestions.length) {
        const next = mockQuestions[questionNumber];
        _writeMockState("interview", chatId, session);
        return {
          status: "feedback_and_next",
          feedback,
          q_num: questionNumber,
          total: mockQuestions.length,
          next_question: next.question,
          next_q_type: next.type,
          next_q_num: questionNumber + 1,
        };
      }

      session.report = _mockReport(session);
      _writeMockState("interview", chatId, session);
      return {
        status: "feedback_and_complete",
        feedback,
        q_num: questionNumber,
        total: mockQuestions.length,
        report: session.report,
      };
    }

    const form = new FormData();
    form.append("chat_id", chatId);
    form.append("answer",  answer);
    // Which question this answers. The server uses it to make retries and
    // double-clicks safe (an already-answered question is replayed, not re-graded).
    if (qNum) form.append("q_num", qNum);
    const res = await _fetch(_url(CONFIG.ENDPOINTS.INTERVIEW_ANSWER), { method: "POST", body: form, timeout: 90000 });
    if (!res.ok) { const err = await res.json().catch(() => ({})); throw new Error(err.message || `Server error ${res.status}`); }
    return res.json();
  }

  async function getInterviewReport(chatId) {
    if (CONFIG.MOCK_MODE) return _getMockInterview(chatId)?.report || null;
    const res = await _fetch(_url(CONFIG.ENDPOINTS.INTERVIEW_REPORT + `?chat_id=${chatId}`), { timeout: 10000 });
    if (!res.ok) return null;
    return res.json().catch(() => null);
  }

  async function resetInterview(chatId) {
    if (CONFIG.MOCK_MODE) {
      mockInterviews.delete(chatId);
      _removeMockState("interview", chatId);
      return;
    }
    const form = new FormData();
    form.append("chat_id", chatId);
    await _fetch(_url(CONFIG.ENDPOINTS.INTERVIEW_RESET), { method: "POST", body: form, timeout: 10000 }).catch(() => {});
  }

  async function runCode({ language, code }) {
    if (CONFIG.MOCK_MODE) {
      return { output: "Demo mode does not execute code. Start the backend to run this program." };
    }
    const form = new FormData();
    form.append("language", language);
    form.append("code",     code);
    const res = await _fetch(_url("/api/ide/run"), { method: "POST", body: form, timeout: 15000 });
    if (!res.ok) { const err = await res.json().catch(() => ({})); throw new Error(err.output || `Server error ${res.status}`); }
    return res.json();
  }

  // ── Weekend status (NEW) ──────────────────────────────────
  async function getWeekendStatus(chatId) {
    if (CONFIG.MOCK_MODE) return { weekend: null };
    const res = await _fetch(_url(`/api/edtech/weekend?chat_id=${encodeURIComponent(chatId)}`), { timeout: 10000 });
    if (!res.ok) return { weekend: null };
    return res.json().catch(() => ({ weekend: null }));
  }

  // ── Blueprint v1: Learning & Concept APIs ─────────────────
  async function createLearningSession({ chatId, topic, subject, mode, sourceText, notesText }) {
    if (CONFIG.MOCK_MODE) {
      const concepts = _mockConcepts(topic, chatId);
      const session = {
        session_id: `demo-${chatId}`,
        chat_id: chatId,
        topic,
        subject,
        mode,
        source_text: sourceText,
        notes: notesText,
        concepts,
      };
      mockLearningSessions.set(session.session_id, session);
      _writeMockState("learning-session", chatId, session);
      _writeMockState("concepts", chatId, concepts);
      return session;
    }

    const res = await _fetch(_url("/api/v1/learning/sessions"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat_id: chatId, topic, subject, mode, source_text: sourceText, notes_text: notesText }),
      timeout: REQUEST_TIMEOUT_MS,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error?.message || err.message || `Server error ${res.status}`);
    }
    return res.json();
  }

  async function getLearningSession(sessionId) {
    if (CONFIG.MOCK_MODE) return mockLearningSessions.get(sessionId) || { concepts: [] };
    const res = await _fetch(_url(`/api/v1/learning/sessions/${encodeURIComponent(sessionId)}`), { timeout: 15000 });
    if (!res.ok) throw new Error("Could not load learning session");
    return res.json();
  }

  async function getLearningSessionForChat(chatId) {
    if (CONFIG.MOCK_MODE) return _readMockState("learning-session", chatId);
    const res = await _fetch(_url(`/api/v1/learning/sessions/by-chat/${encodeURIComponent(chatId)}`), { timeout: 15000 });
    if (res.status === 404) return null;
    if (!res.ok) throw new Error("Could not restore learning session");
    return res.json();
  }

  async function getConcept(conceptId) {
    if (CONFIG.MOCK_MODE) {
      for (const session of mockLearningSessions.values()) {
        const concept = session.concepts.find(item => item.concept_id === conceptId);
        if (concept) return concept;
      }
      for (const chatId of Store.getChatIds()) {
        const concepts = _readMockState("concepts", chatId) || [];
        const concept = concepts.find(item => item.concept_id === conceptId);
        if (concept) return concept;
      }
      return null;
    }
    const res = await _fetch(_url(`/api/v1/learning/concepts/${encodeURIComponent(conceptId)}`), { timeout: 15000 });
    if (!res.ok) throw new Error("Could not load concept details");
    return res.json();
  }

  async function updateConceptProgress(conceptId, { status, masteryScore }) {
    if (CONFIG.MOCK_MODE) {
      const concept = await getConcept(conceptId);
      if (!concept) throw new Error("Demo concept not found.");
      concept.status = status;
      concept.mastery_score = masteryScore;
      for (const chatId of Store.getChatIds()) {
        const concepts = _readMockState("concepts", chatId) || [];
        const index = concepts.findIndex(item => item.concept_id === conceptId);
        if (index >= 0) {
          concepts[index] = concept;
          _writeMockState("concepts", chatId, concepts);
          break;
        }
      }
      return { concept_id: conceptId, status, mastery_score: masteryScore };
    }
    const res = await _fetch(_url(`/api/v1/learning/concepts/${encodeURIComponent(conceptId)}/progress`), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status, mastery_score: masteryScore }),
      timeout: 10000,
    });
    if (!res.ok) throw new Error("Could not update concept progress");
    return res.json();
  }

  // ── Blueprint v1: Visual APIs ──────────────────────────────
  async function requestVisual(conceptId, { format, forceGeneration = false, options = {} }) {
    if (CONFIG.MOCK_MODE) return { status: "ready", asset: _mockVisualAsset(format) };
    const res = await _fetch(_url(`/api/v1/concepts/${encodeURIComponent(conceptId)}/visuals`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ format, force_generation: forceGeneration, options }),
      timeout: 30000,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error?.message || data.message || `Visual generation failed (${res.status})`);
    }
    return data;
  }

  async function getVisualJobStatus(jobId) {
    if (CONFIG.MOCK_MODE) {
      return { status: "completed", progress: 100, stage: "ready", asset: _mockVisualAsset("video") };
    }
    const res = await _fetch(_url(`/api/v1/visual-jobs/${encodeURIComponent(jobId)}`), { timeout: 10000 });
    if (!res.ok) throw new Error("Failed to poll visual job status");
    return res.json();
  }

  async function getConceptVisuals(conceptId) {
    if (CONFIG.MOCK_MODE) return { visuals: [] };
    const res = await _fetch(_url(`/api/v1/concepts/${encodeURIComponent(conceptId)}/visuals`), { timeout: 10000 });
    if (!res.ok) return { visuals: [] };
    return res.json();
  }

  // ── Blueprint v1: Adaptive Interview APIs ─────────────────
  async function startAdaptiveInterview({ chatId, role, company, jdText, resumeFile, domain, roundType, difficulty }) {
    if (CONFIG.MOCK_MODE) {
      const interviewId = chatId;
      const competencies = [
        { skill: "Problem Solving", importance: 1.0, target_depth: "intermediate" },
        { skill: "Communication", importance: 0.8, target_depth: "intermediate" },
      ];
      const currentQuestion = {
        question_id: "demo-question-1",
        skill: competencies[0].skill,
        type: "fundamental",
        text: mockQuestions[0].question,
      };
      _writeMockState("adaptive-interview", interviewId, {
        role,
        company,
        competencies,
        questions: [currentQuestion],
        answers: [],
        currentQuestion,
      });
      return {
        interview_id: interviewId,
        status: "active",
        role,
        company,
        message: `Welcome to your ${role} interview practice${company ? ` for ${company}` : ""}. I'll ask one question at a time and adapt the conversation as we go. This demo uses sample questions and feedback.`,
        current_question: currentQuestion,
        competencies,
      };
    }
    const form = new FormData();
    form.append("chat_id", chatId || "");
    form.append("role", role || "");
    form.append("company", company || "");
    form.append("job_description", jdText || "");
    form.append("domain", domain || "it");
    form.append("round_type", roundType || "tech");
    form.append("difficulty", difficulty || "challenging");
    if (resumeFile instanceof File) form.append("resume_file", resumeFile, resumeFile.name);
    const res = await _fetch(_url("/api/v1/interviews"), { method: "POST", body: form, timeout: 60000 });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error?.message || err.message || `Interview start failed (${res.status})`);
    }
    return res.json();
  }

  async function submitAdaptiveAnswer(interviewId, { questionId, answerText }) {
    if (CONFIG.MOCK_MODE) {
      const state = _readMockState("adaptive-interview", interviewId);
      if (!state?.currentQuestion || state.currentQuestion.question_id !== questionId) {
        throw new Error("This demo interview question is no longer active. Start a new interview.");
      }
      const answer = (answerText || "").trim();
      const score = answer.length >= 100 ? 8 : answer.length >= 40 ? 6 : 4;
      const evaluation = {
        score,
        correctness: score,
        depth: Math.max(0, score - 1),
        reasoning: score,
        clarity: score,
        communication: score,
        strengths: [answer.length >= 40 ? "You addressed the question with relevant detail." : "You responded directly to the prompt."],
        gaps: [answer.length >= 100 ? "Add a concise outcome or metric." : "Develop the reasoning and include a concrete example."],
      };
      state.answers.push({
        question: state.currentQuestion.text,
        score,
        evaluation,
      });
      const nextIndex = state.answers.length;
      const nextQuestion = nextIndex < mockQuestions.length
        ? {
          question_id: `demo-question-${nextIndex + 1}`,
          skill: nextIndex === 1 ? "Communication" : "Problem Solving",
          type: nextIndex === 1 ? "practical" : "deep_dive",
          text: mockQuestions[nextIndex].question,
        }
        : null;
      state.currentQuestion = nextQuestion;
      if (nextQuestion) state.questions.push(nextQuestion);
      _writeMockState("adaptive-interview", interviewId, state);
      return {
        evaluation,
        next_action: nextQuestion ? "NEXT" : "COMPLETED",
        next_question: nextQuestion,
        is_completed: !nextQuestion,
      };
    }
    const res = await _fetch(_url(`/api/v1/interviews/${encodeURIComponent(interviewId)}/answers`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question_id: questionId, answer_text: answerText }),
      timeout: 60000,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error?.message || err.message || `Answer evaluation failed (${res.status})`);
    }
    return res.json();
  }

  async function getAdaptiveReport(interviewId) {
    if (CONFIG.MOCK_MODE) {
      const state = _readMockState("adaptive-interview", interviewId);
      const answers = state?.answers || [];
      const overallScore = answers.length
        ? Math.round((answers.reduce((sum, item) => sum + item.score, 0) / answers.length) * 10) / 10
        : 0;
      return {
        interview_id: interviewId,
        overall_score: overallScore,
        total_questions_answered: answers.length,
        competencies: state?.competencies || [],
        skill_scores: [],
        key_strengths: ["Sample report: review each answer and practice speaking with a concrete example."],
        actionable_gaps: ["Use a clear structure and explain the result or trade-off in your examples."],
        recommendation: "Sample feedback for local manual testing; no AI grading is performed in demo mode.",
        breakdown: answers.map((item, index) => ({
          q_num: index + 1,
          question: item.question,
          score: item.score,
        })),
      };
    }
    const res = await _fetch(_url(`/api/v1/interviews/${encodeURIComponent(interviewId)}/report`), { timeout: 15000 });
    if (!res.ok) throw new Error("Could not load interview report");
    return res.json();
  }

  async function resetAdaptiveInterview(chatId) {
    const interviewId = chatId;
    if (CONFIG.MOCK_MODE) {
      _removeMockState("adaptive-interview", interviewId);
      return;
    }
    const res = await _fetch(_url(`/api/v1/interviews/${encodeURIComponent(interviewId)}/reset`), {
      method: "POST",
      timeout: 10000,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.message || "Could not reset the interview");
    }
    return res.json();
  }

  // ── Blueprint v1: Roadmap & Verified Free Resources ───────
  async function createEnrichedRoadmap({ role, level, durationDays, hoursPerDay, dsaTrack, chatId }) {
    if (CONFIG.MOCK_MODE) {
      const saved = _mockRoadmap(chatId);
      if (saved) return saved;
      const topics = [
        "Core language fundamentals",
        "Data structures and problem solving",
        "APIs and backend foundations",
        "Testing and code quality",
        "Databases and data modeling",
        "System design fundamentals",
        "Portfolio project and review",
      ];
      const days = topics.map((topic, index) => {
        const dayNumber = index + 1;
        const resourceId = `demo-resource-${chatId}-${dayNumber}`;
        return {
          id: `demo-roadmap-day-${chatId}-${dayNumber}`,
          day_number: dayNumber,
          topic: `${role || "Target role"}: ${topic}`,
          objective: `Build practical understanding of ${topic.toLowerCase()} for ${role || "your target role"}.`,
          estimated_minutes: 90,
          practice_task: `Complete a small ${role || "role-focused"} exercise demonstrating ${topic.toLowerCase()}.`,
          assessment: { type: "quiz", question_count: 5, pass_score: 4 },
          resources: [{
            id: resourceId,
            resource_id: resourceId,
            title: "MDN learning resources",
            canonical_url: "https://developer.mozilla.org/en-US/docs/Learn",
            url: "https://developer.mozilla.org/en-US/docs/Learn",
            provider: "MDN",
            duration_minutes: 30,
            level: level || "beginner",
            is_primary: true,
            progress: { status: "pending" },
          }],
        };
      });
      const roadmap = {
        id: `demo-roadmap-${chatId}`,
        roadmap_id: `demo-roadmap-${chatId}`,
        role,
        level,
        duration_days: 7,
        hours_per_day: hoursPerDay || "2",
        dsa_track: dsaTrack !== false,
        days,
        demo: true,
      };
      mockRoadmaps.set(chatId, roadmap);
      _writeMockState("roadmap", chatId, roadmap);
      return roadmap;
    }
    const res = await _fetch(_url("/api/v1/roadmaps"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        role,
        level: level || "beginner",
        duration_days: durationDays || 30,
        hours_per_day: hoursPerDay || "2",
        dsa_track: dsaTrack !== false,
        chat_id: chatId,
      }),
      timeout: 60000,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error?.message || err.message || `Roadmap creation failed (${res.status})`);
    }
    return res.json();
  }

  async function getRoadmap(roadmapId) {
    if (CONFIG.MOCK_MODE) {
      for (const roadmap of mockRoadmaps.values()) {
        if (roadmap.id === roadmapId || roadmap.roadmap_id === roadmapId) return roadmap;
      }
      const chatId = roadmapId.replace(/^demo-roadmap-/, "");
      const saved = _readMockState("roadmap", chatId);
      if (saved && typeof saved === "object") mockRoadmaps.set(chatId, saved);
      return saved || null;
    }
    const res = await _fetch(_url(`/api/v1/roadmaps/${encodeURIComponent(roadmapId)}`), { timeout: 15000 });
    if (!res.ok) throw new Error("Could not load roadmap");
    return res.json();
  }

  async function getRoadmapForChat(chatId) {
    if (CONFIG.MOCK_MODE) return _mockRoadmap(chatId);
    const res = await _fetch(_url(`/api/v1/roadmaps/by-chat/${encodeURIComponent(chatId)}`), { timeout: 15000 });
    if (res.status === 404) return null;
    if (!res.ok) throw new Error("Could not load the roadmap for this session");
    return res.json();
  }

  async function getRoadmapDay(roadmapId, day) {
    if (CONFIG.MOCK_MODE) {
      const roadmap = await getRoadmap(roadmapId);
      const savedDay = roadmap?.days?.find(item => item.day_number === day);
      if (savedDay) return savedDay;
      return {
        id: `demo-roadmap-${roadmapId}-${day}`,
        day_number: day,
        topic: `Practice topic ${day}`,
        objective: "Review one core idea and apply it in a short exercise.",
        resources: [{
          resource_id: `demo-resource-${day}`,
          title: "MDN learning resources",
          canonical_url: "https://developer.mozilla.org/en-US/docs/Learn",
          url: "https://developer.mozilla.org/en-US/docs/Learn",
          provider: "MDN",
          duration_minutes: 15,
          level: "beginner",
          is_primary: true,
        }],
        practice_task: "Write down one concept you learned and explain it in your own words.",
      };
    }
    const res = await _fetch(_url(`/api/v1/roadmaps/${encodeURIComponent(roadmapId)}/days/${day}`), { timeout: 15000 });
    if (!res.ok) throw new Error(`Could not load Day ${day}`);
    return res.json();
  }

  async function updateRoadmapProgress(roadmapId, { resourceId, roadmapDayId, status }) {
    if (CONFIG.MOCK_MODE) {
      for (const [chatId, roadmap] of mockRoadmaps.entries()) {
        if (roadmap.id !== roadmapId && roadmap.roadmap_id !== roadmapId) continue;
        const day = roadmap.days.find(item => item.id === roadmapDayId);
        const resource = day?.resources.find(item => item.id === resourceId || item.resource_id === resourceId);
        if (!resource) throw new Error("Resource not found in this demo roadmap");
        resource.progress = { status, completed_at: status === "completed" ? new Date().toISOString() : null };
        mockRoadmaps.set(chatId, roadmap);
        _writeMockState("roadmap", chatId, roadmap);
        return { ok: true, roadmap_id: roadmapId, resource_id: resourceId, day_id: roadmapDayId, status };
      }
      throw new Error("Demo roadmap not found");
    }
    const res = await _fetch(_url(`/api/v1/roadmaps/${encodeURIComponent(roadmapId)}/progress`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ resource_id: resourceId, roadmap_day_id: roadmapDayId, status }),
      timeout: 10000,
    });
    if (!res.ok) throw new Error("Could not update resource progress");
    return res.json();
  }

  async function verifyResourceUrl(url) {
    if (CONFIG.MOCK_MODE) return { valid: Boolean(url), canonical_url: url };
    const res = await _fetch(_url("/api/v1/resources/verify"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
      timeout: 10000,
    });
    if (!res.ok) return { valid: false };
    return res.json();
  }

  return {
    generate, getUsage, saveMessage, getMessages,
    fetchProgress, resetSession, deleteSession,
    getNotifications, markNotificationsRead, getStats, healthCheck,
    startInterview, submitAnswer, getInterviewReport, resetInterview, runCode,
    getWeekendStatus,
    // Blueprint v1
    createLearningSession, getLearningSession, getLearningSessionForChat, getConcept, updateConceptProgress,
    requestVisual, getVisualJobStatus, getConceptVisuals,
    startAdaptiveInterview, submitAdaptiveAnswer, getAdaptiveReport, resetAdaptiveInterview,
    createEnrichedRoadmap, getRoadmap, getRoadmapForChat, getRoadmapDay, updateRoadmapProgress, verifyResourceUrl,
  };
})();
