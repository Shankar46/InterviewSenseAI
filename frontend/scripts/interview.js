// frontend/scripts/interview.js
// Interview Assistant — full UI controller.
// Manages setup, question rendering, feedback cards, and final report.

const Interview = (() => {
  // ── Internal state ─────────────────────────────────────────
  let _isActive    = false;
  let _isSubmitting = false;
  let _currentQNum = 0;
  let _totalQ      = 0;
  let _currentQuestionId = "";
  let _interviewMode = "legacy";
  let _scores      = [];
  let _resumeFile  = null;   // File object from upload zone
  let _cameraStream = null;
  let _faceLandmarker = null;
  let _eyeAnalysisTimer = null;
  let _eyeSamples = 0;
  let _screenFacingSamples = 0;
  let _lastFaceTimestamp = 0;
  let _voiceMuted = false;
  let _recognition = null;
  let _isListening = false;
  let _speechBaseText = "";
  let _speechTranscript = "";

  // ── Getters ───────────────────────────────────────────────
  function _getConfig() {
    const weeklyCareerDay = sessionStorage.getItem("weekly_interview_career_day");
    if (weeklyCareerDay !== null) {
      sessionStorage.removeItem("weekly_interview_career_day");
    }
    return {
      role:       (document.getElementById("ic-role")?.value    || "").trim(),
      company:    (document.getElementById("ic-company")?.value || "").trim(),
      jdText:     (document.getElementById("ic-jd")?.value      || "").trim(),
      resumeFile: _resumeFile,   // File object (may be null)
      domain:     document.getElementById("ic-domain")?.value || "it",
      roundType:  document.getElementById("ic-round")?.value || "tech",
      difficulty: document.getElementById("ic-difficulty")?.value || "intermediate",
      weeklyCareerDay: weeklyCareerDay ? parseInt(weeklyCareerDay, 10) : 0,
    };
  }

  // ── Upload zone wiring ──────────────────────────────────────────
  function initUploadZone() {
    const zone      = document.getElementById("ic-upload-zone");
    const fileInput = document.getElementById("ic-resume-file");
    const browseBtn = document.getElementById("ic-browse-btn");
    const clearBtn  = document.getElementById("ic-file-clear");
    if (!zone || !fileInput) return;

    // Click zone or browse button to open picker
    zone.addEventListener("click", e => {
      if (e.target === clearBtn || clearBtn?.contains(e.target)) return;
      fileInput.click();
    });
    if (browseBtn) browseBtn.addEventListener("click", e => { e.stopPropagation(); fileInput.click(); });

    // File selected via picker
    fileInput.addEventListener("change", () => {
      if (fileInput.files[0]) _setResumeFile(fileInput.files[0]);
    });

    // Clear button
    if (clearBtn) clearBtn.addEventListener("click", e => {
      e.stopPropagation();
      _clearResumeFile();
      fileInput.value = "";
    });

    // Drag-and-drop
    zone.addEventListener("dragover",  e => { e.preventDefault(); zone.classList.add("drag-over"); });
    zone.addEventListener("dragleave", ()  => zone.classList.remove("drag-over"));
    zone.addEventListener("drop", e => {
      e.preventDefault();
      zone.classList.remove("drag-over");
      const f = e.dataTransfer?.files[0];
      if (f) { _setResumeFile(f); fileInput.value = ""; }
    });
  }

  function _setResumeFile(file) {
    _resumeFile = file;
    const prompt   = document.getElementById("ic-upload-prompt");
    const selected = document.getElementById("ic-file-selected");
    const nameEl   = document.getElementById("ic-file-name");
    if (prompt)   prompt.style.display   = "none";
    if (selected) selected.style.display = "flex";
    if (nameEl)   nameEl.textContent     = file.name;
  }

  function _clearResumeFile() {
    _resumeFile = null;
    const prompt   = document.getElementById("ic-upload-prompt");
    const selected = document.getElementById("ic-file-selected");
    if (prompt)   prompt.style.display   = "flex";
    if (selected) selected.style.display = "none";
  }

  // ── Start interview ────────────────────────────────────────
  async function start() {
    const config  = _getConfig();
    const chatId  = Store.currentId;
    const startBtn = document.getElementById("ic-start-btn");

    if (!config.role) {
      UI.showToast("Please enter a target role.", "warning");
      return;
    }

    _isActive = true;
    _isSubmitting = true;
    _setInterviewStage(true);
    const stageStatus = document.getElementById("iw-stage-status");
    const stageQuestion = document.getElementById("iw-stage-question");
    if (stageStatus) stageStatus.textContent = "Preparing your interview";
    if (stageQuestion) stageQuestion.textContent = "Your interviewer is preparing the first question.";

    const userApiKey = localStorage.getItem("user_groq_api_key");
    if (CONFIG.MOCK_MODE) {
      UI.showToast("Demo mode uses sample questions and feedback; no AI request is sent.", "info");
    } else if (!userApiKey) {
      UI.showToast("Using the shared Groq key. You have up to 5 AI questions per UTC day; add your own key to use your account instead.", "info");
    }

    // Disable button, show loading
    if (startBtn) { startBtn.disabled = true; startBtn.textContent = "Preparing questions..."; }

    // Show loading placeholder
    Store.clearMessages(chatId);
    const answerInput = document.getElementById("iw-answer-input");
    if (answerInput) answerInput.value = "";
    Store.addMessage(chatId, "assistant", "__loading__");
    _renderInterviewMessages(Store.getMessages(chatId));

    try {
      _interviewMode = config.weeklyCareerDay
        ? "legacy"
        : "adaptive";
      const data = _interviewMode === "legacy"
        ? await Api.startInterview({
          chatId,
          role: config.role,
          company: config.company,
          jdText: config.jdText,
          resumeFile: config.resumeFile,
          domain: config.domain,
          roundType: config.roundType,
          weeklyCareerDay: config.weeklyCareerDay,
        })
        : await Api.startAdaptiveInterview({
          chatId,
          role: config.role,
          company: config.company,
          jdText: config.jdText,
          resumeFile: config.resumeFile,
          domain: config.domain,
          roundType: config.roundType,
          difficulty: config.difficulty,
        });

      Store.removeLoadingMessage(chatId);
      _isActive    = true;
      _isSubmitting = false;
      _currentQNum = 1;
      _totalQ      = _interviewMode === "legacy" ? (data.total || 10) : 0;
      _scores      = [];
      const question = _interviewMode === "legacy"
        ? { question_id: "", question: data.question, q_type: data.q_type }
        : {
          question_id: data.current_question.question_id,
          question: data.current_question.text,
          q_type: data.current_question.type,
          skill: data.current_question.skill,
        };
      _currentQuestionId = question.question_id;
      _eyeSamples = 0;
      _screenFacingSamples = 0;

      // Collapse config bar, show progress
      _collapseConfig(config.role, config.company);
      _updateProgress();

      // The coding panel is only available in the legacy coding workflow.
      _setupIDE(_interviewMode === "legacy" ? config.domain : "none", config.roundType);

      // Persist welcome + first question
      Store.addMessage(chatId, "assistant", `__IQ__${JSON.stringify({
        type: "welcome", text: data.message,
      })}`);
      Store.addMessage(chatId, "assistant", `__IQ__${JSON.stringify({
        ...question,
        q_num:    1,
        total:    _totalQ,
        interview_mode: _interviewMode,
      })}`);

      _renderInterviewMessages(Store.getMessages(chatId));
      _speakText(data.message + ". " + question.question);

    } catch (err) {
      _isActive = false;
      _isSubmitting = false;
      _setInterviewStage(false);
      Store.removeLoadingMessage(chatId);
      Store.addMessage(chatId, "assistant", `Error: ${err.message}`);
      _renderInterviewMessages(Store.getMessages(chatId));
      UI.showToast("Failed to start interview.", "error");
    } finally {
      if (startBtn) { startBtn.disabled = false; startBtn.textContent = "Start interview practice"; }
    }
  }

  // ── Submit answer ─────────────────────────────────────────────
  async function send() {
    if (_isListening) {
      _stopSpeechRecognition();
      return;
    }
    if (!_isActive) {
      UI.showToast("Fill in the form above and start interview practice first.", "warning");
      return;
    }

    const answerEl = document.getElementById("iw-answer-input");
    const answer   = answerEl?.value.trim();
    if (!answer) return;

    const chatId  = Store.currentId;
    const sendBtn = document.getElementById("iw-send-btn");
    _isSubmitting = true;
    const micButton = document.getElementById("iw-mic-btn");
    if (micButton) micButton.disabled = true;
    if (sendBtn) sendBtn.disabled = true;

    Store.addMessage(chatId, "user", answer);
    Store.addMessage(chatId, "assistant", "__loading__");
    _renderInterviewMessages(Store.getMessages(chatId));
    if (answerEl) answerEl.value = "";

    try {
      const data = _interviewMode === "legacy"
        ? await Api.submitAnswer({ chatId, answer, qNum: _currentQNum })
        : await Api.submitAdaptiveAnswer(chatId, {
          questionId: _currentQuestionId,
          answerText: answer,
        });
      Store.removeLoadingMessage(chatId);

      const evaluation = data.feedback || data.evaluation || {};
      const fb = _interviewMode === "legacy"
        ? evaluation
        : {
          score: evaluation.score,
          strengths: Array.isArray(evaluation.strengths) ? evaluation.strengths.join(" ") : evaluation.strengths,
          gaps: Array.isArray(evaluation.gaps) ? evaluation.gaps.join(" ") : evaluation.gaps,
          overall: evaluation.score == null ? "" : `Response evaluated at ${evaluation.score}/10.`,
        };
      _scores.push(fb.score || 0);

      // Persist feedback
      Store.addMessage(chatId, "assistant", `__IF__${JSON.stringify({
        score:        fb.score,
        strengths:    fb.strengths,
        gaps:         fb.gaps,
        model_answer: fb.model_answer,
        overall:      fb.overall,
        q_num:        _currentQNum,
        total:        _totalQ,
      })}`);

      const hasNextQuestion = _interviewMode === "legacy"
        ? data.status === "feedback_and_next"
        : Boolean(data.next_question);
      const isComplete = _interviewMode === "legacy"
        ? data.status === "feedback_and_complete"
        : Boolean(data.is_completed);
      if (hasNextQuestion) {
        const nextQuestion = _interviewMode === "legacy"
          ? {
            question_id: "",
            question: data.next_question,
            q_type: data.next_q_type,
          }
          : {
            question_id: data.next_question.question_id,
            question: data.next_question.text,
            q_type: data.next_question.type,
            skill: data.next_question.skill,
          };
        _currentQNum = _interviewMode === "legacy" ? data.next_q_num : _currentQNum + 1;
        _currentQuestionId = nextQuestion.question_id;
        const transcriptPreview = document.getElementById("iw-live-transcript");
        if (transcriptPreview) transcriptPreview.textContent = "";
        Store.addMessage(chatId, "assistant", `__IQ__${JSON.stringify({
          ...nextQuestion,
          q_num:    _currentQNum,
          total:    _totalQ,
          interview_mode: _interviewMode,
        })}`);
        _updateProgress();
        _speakText(nextQuestion.question);

      } else if (isComplete) {
        let rawReport = data.report || {};
        if (_interviewMode === "adaptive") {
          try {
            rawReport = await Api.getAdaptiveReport(chatId);
          } catch (reportError) {
            rawReport = { status: "error", message: `Your interview is complete, but the report could not be loaded: ${reportError.message}` };
          }
        }
        const report = _interviewMode === "legacy"
          ? rawReport
          : _normalizeAdaptiveReport(rawReport);
        const cameraCoaching = _getCameraCoachingSummary();
        if (cameraCoaching) report.camera_coaching = cameraCoaching;
        Store.addMessage(chatId, "assistant", `__IR__${JSON.stringify(report)}`);
        _isActive = false;
        _setInterviewStage(false);
        document.getElementById("app")?.classList.add("iw-results-mode");
        _showCompletionBadge();
        _stopCameraPreview();
        loadHistory();
        _speakText("The interview practice is complete. Here is your performance report.");
      }

      _isSubmitting = false;
      _renderInterviewMessages(Store.getMessages(chatId));

    } catch (err) {
      _isSubmitting = false;
      Store.removeLoadingMessage(chatId);
      Store.addMessage(chatId, "assistant", `Error: ${err.message}`);
      _renderInterviewMessages(Store.getMessages(chatId));
      // Nothing was saved on the server, so the same question is still open.
      // Put the answer back so retrying is one click instead of retyping it.
      const box = document.getElementById("iw-answer-input");
      if (box && !box.value) box.value = answer;
      UI.showToast("Could not process that answer. Tap Start speaking to try again.", "error");
    } finally {
      if (sendBtn) sendBtn.disabled = false;
    }
  }

  // ── Render interview messages ──────────────────────────────
  function renderMessages(messages) {
    _setInterviewStage(false);
    document.getElementById("app")?.classList.remove("iw-results-mode");
    // Restore active state from stored messages on page refresh
    const feedbackMsgs = messages.filter(m => m.content?.startsWith("__IF__"));
    _scores = feedbackMsgs.map(m => {
      try { return JSON.parse(m.content.slice(6)).score || 0; } catch { return 0; }
    });

    const hasReport = messages.some(m => m.content?.startsWith("__IR__"));
    const lastQMsg  = [...messages].reverse().find(
      m => m.content?.startsWith("__IQ__") && !m.content.includes('"type":"welcome"')
    );
    if (lastQMsg && !hasReport) {
      try {
        const d = JSON.parse(lastQMsg.content.slice(6));
        _currentQNum = d.q_num;
        _totalQ      = d.total;
        _interviewMode = d.interview_mode || "legacy";
        _currentQuestionId = d.question_id || "";
        _isActive    = true;
        _setInterviewStage(true);
        _collapseConfig(
          document.getElementById("ic-role")?.value || "",
          document.getElementById("ic-company")?.value || ""
        );
        _updateProgress();

        // Restore IDE state only for legacy interviews that support coding prompts.
        const domain = document.getElementById("ic-domain")?.value || "it";
        const round = document.getElementById("ic-round")?.value || "tech";
        _setupIDE(_interviewMode === "legacy" ? domain : "none", round);
      } catch { /* ignore */ }
    }
    if (hasReport) {
      const reportMsg = [...messages].reverse().find(m => m.content?.startsWith("__IR__"));
      if (reportMsg) {
        try {
          const reportData = JSON.parse(reportMsg.content.slice(6));
          _interviewMode = reportData.interview_mode || _interviewMode;
        } catch { /* ignore */ }
      }
      _isActive = false;
      _setInterviewStage(false);
      document.getElementById("app")?.classList.add("iw-results-mode");
      _showCompletionBadge();
      _setupIDE("none", "none");
      _stopCameraPreview();
      loadHistory();
    }

    _renderInterviewMessages(messages);
  }

  function _renderInterviewMessages(messages) {
    const wrap = document.getElementById("messages-wrap");
    if (!wrap) return;
    wrap.innerHTML = "";

    const activeQuestion = [...(messages || [])].reverse().find(m =>
      m.content?.startsWith("__IQ__") && !m.content.includes('"type":"welcome"')
    );
    const hasReport = (messages || []).some(m => m.content?.startsWith("__IR__"));
    const stageQuestion = document.getElementById("iw-stage-question");
    const stageStatus = document.getElementById("iw-stage-status");
    const micButton = document.getElementById("iw-mic-btn");
    if (micButton) micButton.disabled = !_isActive || _isSubmitting;
    if (stageStatus) stageStatus.textContent = _isActive
      ? (_isSubmitting ? (activeQuestion ? "Reviewing your answer" : "Preparing your interview") : "Interview in progress")
      : hasReport ? "Interview complete" : "Interviewer ready";
    if (_isActive && _isSubmitting && !activeQuestion && stageQuestion) {
      stageQuestion.textContent = "Your interviewer is preparing the first question.";
    }
    if (stageQuestion && activeQuestion) {
      try {
        const question = JSON.parse(activeQuestion.content.slice(6));
        stageQuestion.textContent = question.question || question.text || "Your next question is ready.";
      } catch {
        stageQuestion.textContent = "Your next question is ready.";
      }
    }
    if (hasReport && stageQuestion) stageQuestion.textContent = "Your interview is complete. Review your feedback and performance below.";

    if (!messages || messages.length === 0) {
      wrap.appendChild(_buildEmptyState());
      return;
    }

    messages.forEach((m, idx) => {
      if (_isActive && m === activeQuestion) return;
      const el = _buildMessageEl(m, idx);
      if (el) wrap.appendChild(el);
    });

    wrap.scrollTop = wrap.scrollHeight;
  }

  function _buildMessageEl(m, idx) {
    if (m.content === "__loading__") {
      const div = document.createElement("div");
      div.className = "msg assistant";
      div.innerHTML = `<div class="bubble">${_buildSkeleton()}</div>`;
      return div;
    }

    if (m.role === "user") {
      const div = document.createElement("div");
      div.className = "msg user";
      div.style.animationDelay = `${Math.min(idx * 0.04, 0.4)}s`;
      div.innerHTML = `<div class="bubble">${_esc(m.content)}</div>`;
      return div;
    }

    if (m.content?.startsWith("__IQ__")) {
      try {
        const data = JSON.parse(m.content.slice(6));
        if (data.type === "welcome") return _buildWelcomeCard(data.text);
        return _buildQuestionCard(data);
      } catch { return null; }
    }

    if (m.content?.startsWith("__IF__")) {
      try { return _buildFeedbackCard(JSON.parse(m.content.slice(6))); } catch { return null; }
    }

    if (m.content?.startsWith("__IR__")) {
      try { return _buildReportCard(JSON.parse(m.content.slice(6))); } catch { return null; }
    }

    // Fallback: plain assistant message
    const div = document.createElement("div");
    div.className = "msg assistant";
    div.style.animationDelay = `${Math.min(idx * 0.04, 0.4)}s`;
    div.innerHTML = `<div class="bubble">${_esc(m.content)}</div>`;
    return div;
  }

  // ── Card builders ──────────────────────────────────────────
  function _buildEmptyState() {
    const d = document.createElement("div");
    d.className = "empty-state";
    d.innerHTML = `
      <div class="empty-eyebrow">INTERVIEW PRACTICE</div>
      <div class="empty-title">Practice a real interview conversation</div>
      <div class="empty-sub">
        Start with a target role. Your interviewer adapts follow-up questions to your answers;
        add a company or background material when you want more specific practice.
      </div>`;
    return d;
  }

  function _buildWelcomeCard(text) {
    const div = document.createElement("div");
    div.className = "msg assistant iw-welcome-wrap";
    // Same sanitising path as the chat bubbles (UI.safeMarkdown fails closed).
    div.innerHTML = `<div class="bubble iw-welcome">${UI.safeMarkdown(text || "")}</div>`;
    return div;
  }

  function _buildQuestionCard(data) {
    const types = {
      company: { label: "Company fit",     cls: "iq-company" },
      jd:      { label: "Job description", cls: "iq-jd"      },
      resume:  { label: "Your experience", cls: "iq-resume"  },
      career:  { label: "Daily study",     cls: "iq-career"  },
      coding:  { label: "Coding task",     cls: "iq-coding"  },
      fundamental: { label: "Core question", cls: "iq-jd" },
      understanding: { label: "Understanding", cls: "iq-jd" },
      practical: { label: "Scenario", cls: "iq-company" },
      deep_dive: { label: "Deep dive", cls: "iq-resume" },
      follow_up: { label: "Follow-up", cls: "iq-career" },
      engineering_depth: { label: "Engineering depth", cls: "iq-jd" },
    };
    const t = types[data.q_type] || types.jd;

    const questionNumber = Math.max(1, Math.floor(Number(data.q_num) || 1));
    const questionTotal = Math.max(questionNumber, Math.min(100, Math.floor(Number(data.total) || questionNumber)));
    const div = document.createElement("div");
    div.className = "iw-question-wrap";
    div.innerHTML = `
      <div class="iw-q-meta">
        <span class="iq-badge ${t.cls}">${t.label}</span>
        ${data.skill ? `<span class="iq-skill">${_esc(data.skill)}</span>` : ""}
        <span class="iq-counter">${_interviewMode === "adaptive" ? `Question ${questionNumber}` : `Question ${questionNumber} of ${questionTotal}`}</span>
      </div>
      <div class="iw-q-card">
        <div class="iw-q-num">Q${questionNumber}</div>
        <div class="iw-q-text">${_esc(data.question)}</div>
      </div>`;
    return div;
  }

  function _buildFeedbackCard(fb) {
    const rawScore = Number(fb.score);
    const score = Number.isFinite(rawScore) ? Math.max(0, Math.min(10, rawScore)) : 0;
    const sc    = score >= 8 ? "score-high" : score >= 6 ? "score-mid" : "score-low";
    const label = score >= 8 ? "Excellent" : score >= 6 ? "Good" : score >= 4 ? "Average" : "Needs Work";

    const div = document.createElement("div");
    div.className = "iw-feedback-card";
    div.innerHTML = `
      <div class="iw-fb-header">
        <div class="iw-fb-score-wrap">
          <div class="iw-fb-score ${sc}">${score}<span>/10</span></div>
          <div class="iw-fb-label ${sc}">${label}</div>
        </div>
        <div class="iw-fb-verdict">${_esc(fb.overall || "")}</div>
      </div>
      <div class="iw-fb-body">
        ${fb.strengths ? `
        <div class="iw-fb-section iw-fb-good">
          <div><strong>Strengths</strong><p>${_esc(fb.strengths)}</p></div>
        </div>` : ""}
        ${fb.gaps ? `
        <div class="iw-fb-section iw-fb-bad">
          <div><strong>What was missing</strong><p>${_esc(fb.gaps)}</p></div>
        </div>` : ""}
        ${fb.model_answer ? `
        <details class="iw-fb-model">
          <summary>See a model answer</summary>
          <div class="iw-fb-model-body">${_esc(fb.model_answer)}</div>
        </details>` : ""}
      </div>`;
    return div;
  }

  function _buildReportCard(report) {
    if (!report || report.status === "report_empty" || report.status === "error") {
      const d = document.createElement("div");
      d.className = "msg assistant";
      d.innerHTML = `<div class="bubble">Error: ${_esc(report?.message || "No data available.")}</div>`;
      return d;
    }

    const rawAverage = Number(report.avg_score ?? report.overall_score ?? 0);
    const avg = Number.isFinite(rawAverage) ? Math.max(0, Math.min(10, rawAverage)) : 0;
    const sc  = avg >= 8 ? "score-high" : avg >= 6 ? "score-mid" : "score-low";

    const typeLabels  = { company: "Company Fit", jd: "Technical", resume: "Experience", career: "Daily Study" };

    let typeBars = "";
    for (const [type, rawScore] of Object.entries(report.type_averages || {}).slice(0, 10)) {
      const parsedScore = Number(rawScore);
      const avg_t = Number.isFinite(parsedScore) ? Math.max(0, Math.min(10, parsedScore)) : 0;
      const pct = Math.round((avg_t / 10) * 100);
      const bsc = avg_t >= 8 ? "score-high" : avg_t >= 6 ? "score-mid" : "score-low";
      typeBars += `
        <div class="ir-type-row">
          <span class="ir-type-label">${_esc(typeLabels[type] || type)}</span>
          <div class="ir-type-bar-wrap">
            <div class="ir-type-bar"><div class="ir-type-fill ${bsc}" style="width:${pct}%"></div></div>
          </div>
          <span class="ir-type-score ${bsc}">${avg_t}/10</span>
        </div>`;
    }

    let breakdown = "";
    for (const q of (Array.isArray(report.breakdown) ? report.breakdown : []).filter(item => item && typeof item === "object").slice(0, 30)) {
      const rawQuestionScore = Number(q.score);
      const qs  = Number.isFinite(rawQuestionScore) ? Math.max(0, Math.min(10, rawQuestionScore)) : 0;
      const qsc = qs >= 8 ? "score-high" : qs >= 6 ? "score-mid" : "score-low";
      const question = String(q.question || "");
      const questionNumber = Math.max(1, Math.floor(Number(q.q_num) || 1));
      breakdown += `
        <div class="ir-breakdown-row">
          <span class="ir-bq-num">Q${questionNumber}</span>
          <span class="ir-bq-text" title="${_esc(question)}">
            ${_esc(q.question.length > 70 ? q.question.slice(0, 70) + "…" : q.question)}
          </span>
          <span class="ir-bq-score ${qsc}">${qs}/10</span>
        </div>`;
    }

    const div = document.createElement("div");
    div.className = "iw-report-card";
    div.innerHTML = `
      <div class="ir-header">
        <div class="ir-report-kicker">INTERVIEW PRACTICE</div>
        <div class="ir-title">Interview Complete</div>
        <div class="ir-subtitle">${_esc(report.role || "")} @ ${_esc(report.company || "")}</div>
      </div>
 
      <div class="ir-score-section">
        <div class="ir-big-score ${sc}">
          ${avg}<span class="ir-score-denom">/10</span>
        </div>
        <div class="ir-score-meta">
          <div class="ir-score-label">Overall Score</div>
          <div class="ir-score-detail">
            ${report.total_questions ?? report.total_questions_answered ?? 0} questions ·
            <span style="color:var(--teal)">${report.strong_count ?? 0} strong</span> ·
            <span style="color:var(--red)">${report.weak_count ?? 0} needs work</span>
          </div>
        </div>
      </div>

      ${report.overall_feedback ? `
      <div class="ir-feedback-section">
        <h4>Performance Review</h4>
        <p class="ir-feedback-text">${_esc(report.overall_feedback)}</p>
      </div>` : ""}

      ${report.camera_coaching ? `
      <div class="ir-feedback-section iw-eye-report">
        <strong>Camera-facing practice cue · ${Number(report.camera_coaching.percentage)}%</strong>
        <p>${_esc(report.camera_coaching.feedback)} This estimate is approximate and can vary with camera position, lighting, glasses, and device. It was not used to score your answers.</p>
      </div>` : ""}

      ${report.improvement_areas && report.improvement_areas.length > 0 ? `
      <div class="ir-improvements-section">
        <h4>Key Areas to Focus &amp; Update</h4>
        <ul class="ir-improvements-list">
          ${report.improvement_areas.map(item => `<li>${_esc(item)}</li>`).join("")}
        </ul>
      </div>` : ""}

      ${report.overall_feedback_unavailable ? `
      <div class="ir-feedback-section">
        <p class="ir-feedback-text">The written review could not be generated right now. Your scores above are final.</p>
      </div>` : ""}

      ${report.weekly ? `
      <div class="ir-feedback-section">
        <h4>Weekly Milestone</h4>
        <p class="ir-feedback-text">${report.weekly.passed ? "Passed" : "Not passed yet"} — an average of ${Number(report.weekly.required_avg)}/10 is needed. You can retake it any time.</p>
      </div>` : ""}
 
      ${typeBars ? `<div class="ir-type-section"><h4>Performance by Category</h4>${typeBars}</div>` : ""}
      ${breakdown ? `<div class="ir-breakdown"><h4>Question Breakdown</h4>${breakdown}</div>` : ""}

      `;

    return div;
  }

  function _normalizeAdaptiveReport(report) {
    if (!report || report.status === "error") return report;
    const breakdown = report.breakdown || [];
    const strengths = report.key_strengths || [];
    const gaps = report.actionable_gaps || [];
    const score = Number(report.overall_score) || 0;
    const config = _getConfig();
    return {
      role: report.role || config.role,
      company: report.company || config.company || "Interview practice",
      interview_mode: "adaptive",
      avg_score: score,
      total_questions: report.total_questions_answered || 0,
      strong_count: breakdown.filter(question => question.score >= 8).length,
      weak_count: breakdown.filter(question => question.score < 6).length,
      overall_feedback: [
        report.recommendation,
        strengths.length ? `What went well: ${strengths.join(" ")}` : "",
      ].filter(Boolean).join(" "),
      improvement_areas: gaps,
      breakdown,
      camera_coaching: report.camera_coaching,
    };
  }

  // ── Utility DOM builders ───────────────────────────────────
  function _buildSkeleton() {
    return `<div class="skeleton-wrap">
      <div class="skeleton-line" style="width:85%"></div>
      <div class="skeleton-line" style="width:65%"></div>
      <div class="skeleton-line" style="width:70%"></div>
    </div>`;
  }

  function _esc(str) {
    return (str || "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  // ── Progress & config helpers ──────────────────────────────
  function _collapseConfig(role, company) {
    const bar   = document.getElementById("interview-config-bar");
    const label = document.getElementById("ic-session-label");
    const prog  = document.getElementById("interview-progress");
    if (bar)   bar.classList.add("collapsed");
    if (label) label.textContent = `${role || "Interview"} @ ${company || "Company"}`;
    if (prog)  prog.style.display = "flex";
    _setInterviewStage(true);
  }

  function _setInterviewStage(active) {
    document.getElementById("iw-interview-stage")?.classList.toggle("active", Boolean(active));
    const app = document.getElementById("app");
    app?.classList.toggle("iw-live-mode", Boolean(active));
    app?.classList.remove("iw-results-mode");
  }

  function _updateProgress() {
    const fill    = document.getElementById("ip-fill");
    const label   = document.getElementById("ip-label");
    const scoreEl = document.getElementById("ip-score");

    const answeredCount = Math.max(0, _currentQNum - 1);
    const pct = _totalQ > 0 ? (answeredCount / _totalQ) * 100 : 0;
    if (fill)  { fill.style.width = pct + "%"; }
    const progress = document.getElementById("interview-progress");
    if (progress) progress.classList.toggle("ip-adaptive", _interviewMode === "adaptive");
    if (label) {
      label.textContent = _interviewMode === "adaptive"
        ? `Question ${_currentQNum} · Adaptive`
        : `Q${_currentQNum} / ${_totalQ}`;
    }
    const stageProgress = document.getElementById("iw-stage-progress");
    if (stageProgress) stageProgress.textContent = _interviewMode === "adaptive"
      ? `Question ${_currentQNum}`
      : `Question ${_currentQNum} of ${_totalQ}`;
    if (scoreEl && _scores.length > 0) {
      const avg = (_scores.reduce((a, b) => a + b, 0) / _scores.length).toFixed(1);
      scoreEl.textContent = `Avg: ${avg}/10`;
    }
  }

  function _showCompletionBadge() {
    const fill  = document.getElementById("ip-fill");
    const label = document.getElementById("ip-label");
    if (fill)  { fill.style.width = "100%"; fill.classList.add("ip-complete"); }
    if (label) { label.textContent = "Complete"; }
    const stageProgress = document.getElementById("iw-stage-progress");
    if (stageProgress) stageProgress.textContent = "Interview complete";
  }

  // ── Reset ──────────────────────────────────────────────────
  function resetAndRestart() {
    _isActive    = false;
    _isSubmitting = false;
    _currentQNum = 0;
    _totalQ      = 0;
    _currentQuestionId = "";
    _scores      = [];
    _setInterviewStage(false);
    stopVoice();
    _clearResumeFile();
    const fileInput = document.getElementById("ic-resume-file");
    if (fileInput) fileInput.value = "";
    const answerInput = document.getElementById("iw-answer-input");
    if (answerInput) answerInput.value = "";

    const bar  = document.getElementById("interview-config-bar");
    const prog = document.getElementById("interview-progress");
    const fill = document.getElementById("ip-fill");
    if (bar)  bar.classList.remove("collapsed");
    if (prog) prog.style.display = "none";
    if (fill) { fill.style.width = "0%"; fill.classList.remove("ip-complete"); }

    // Reset IDE
    _setupIDE("none", "none");
    const ideCode = document.getElementById("ide-code");
    if (ideCode) ideCode.value = "";
    const consoleOut = document.getElementById("ide-console-output");
    if (consoleOut) consoleOut.textContent = "No code executed yet.";

    const chatId = Store.currentId;
    const resetRequest = _interviewMode === "adaptive"
      ? Api.resetAdaptiveInterview(chatId)
      : Api.resetInterview(chatId);
    resetRequest.catch(err => UI.showToast(`Could not reset the saved interview: ${err.message}`, "error"));
    _interviewMode = "legacy";
    Store.clearMessages(chatId);
    _renderInterviewMessages([]);
  }

  function _setupIDE(domain, roundType) {
    const ide = document.getElementById("ide-panel");
    const toggleBtn = document.getElementById("ide-toggle-btn");
    if (domain === "it" && roundType === "tech") {
      if (ide) ide.style.display = "flex";
      if (toggleBtn) {
        toggleBtn.style.display = "inline-block";
        toggleBtn.classList.add("active");
      }
      // Load default template
      const ideCode = document.getElementById("ide-code");
      const ideLang = document.getElementById("ide-lang")?.value || "python";
      if (ideCode && !ideCode.value.trim()) {
        ideCode.value = _getDefaultTemplate(ideLang);
      }
    } else {
      if (ide) ide.style.display = "none";
      if (toggleBtn) {
        toggleBtn.style.display = "none";
        toggleBtn.classList.remove("active");
      }
    }
  }

  function _getDefaultTemplate(lang) {
    if (lang === "python") {
      return `# Write your Python solution here\n\ndef solve():\n    # code goes here\n    pass\n\nsolve()\n`;
    } else if (lang === "javascript") {
      return `// Write your JavaScript solution here\n\nfunction solve() {\n    // code goes here\n}\n\nsolve();\n`;
    } else if (lang === "java") {
      return `// Write your Java solution here\n\npublic class Solution {\n    public static void main(String[] args) {\n        // code goes here\n    }\n}\n`;
    } else if (lang === "cpp") {
      return `// Write your C++ solution here\n\n#include <iostream>\nusing namespace std;\n\nint main() {\n    // code goes here\n    return 0;\n}\n`;
    }
    return `// Write your code here\n`;
  }

  function initIDE() {
    const runBtn = document.getElementById("ide-run-btn");
    const copyBtn = document.getElementById("ide-copy-to-chat");
    const langSelect = document.getElementById("ide-lang");
    const ideCode = document.getElementById("ide-code");
    const consoleOut = document.getElementById("ide-console-output");

    if (runBtn) {
      runBtn.onclick = async () => {
        if (!ideCode) return;
        const code = ideCode.value;
        const language = langSelect?.value || "python";
        if (consoleOut) consoleOut.textContent = "⏳ Running code...";
        runBtn.disabled = true;
        runBtn.textContent = "Running...";
        try {
          const res = await Api.runCode({ language, code });
          if (consoleOut) consoleOut.textContent = res.output;
        } catch (err) {
          if (consoleOut) consoleOut.textContent = "Execution Error: " + err.message;
        } finally {
          runBtn.disabled = false;
          runBtn.textContent = "Run Code";
        }
      };
    }

    if (copyBtn) {
      copyBtn.onclick = () => {
        if (!ideCode) return;
        const code = ideCode.value;
        const lang = langSelect?.value || "python";
        const answerEl = document.getElementById("iw-answer-input");
        if (answerEl) {
          const codeBlock = `\n\`\`\`${lang}\n${code}\n\`\`\`\n`;
          answerEl.value += codeBlock;
          answerEl.focus();
          UI.showToast("Code copied to answer box!", "info");
        }
      };
    }

    if (langSelect && ideCode) {
      langSelect.onchange = () => {
        ideCode.value = _getDefaultTemplate(langSelect.value);
      };
    }

  }

  // ── Speech Synthesis & Recognition ─────────────────────────
  function _speakText(text) {
    if (_voiceMuted || !window.speechSynthesis || typeof SpeechSynthesisUtterance === "undefined") return;
    window.speechSynthesis.cancel();
    
    const cleaned = text
      .replace(/[\*\#\`\_\-\>]/g, "")
      .replace(/\[.*?\]/g, "")
      .replace(/\(.*?\)/g, "")
      .replace(/__IQ__/g, "")
      .replace(/__IF__/g, "")
      .replace(/__IR__/g, "")
      .replace(/\\n/g, " ")
      .trim();

    const utterance = new SpeechSynthesisUtterance(cleaned);
    utterance.onstart = () => {
      document.getElementById("iw-ai-scene")?.closest(".iw-ai-tile")?.classList.add("speaking");
      const status = document.getElementById("iw-ai-status");
      if (status) status.textContent = "SPEAKING";
      const stageStatus = document.getElementById("iw-stage-status");
      if (stageStatus) stageStatus.textContent = "Interviewer speaking";
    };
    utterance.onend = () => {
      document.getElementById("iw-ai-scene")?.closest(".iw-ai-tile")?.classList.remove("speaking");
      const status = document.getElementById("iw-ai-status");
      if (status) status.textContent = "READY";
      const stageStatus = document.getElementById("iw-stage-status");
      if (stageStatus && _isActive) stageStatus.textContent = "Your turn to answer";
      const recordingLabel = document.getElementById("iw-recording-label");
      if (recordingLabel && _isActive) recordingLabel.textContent = "Tap the microphone when you are ready to answer.";
    };
    const voices = window.speechSynthesis.getVoices();
    const enVoice = voices.find(v => v.lang.startsWith("en"));
    if (enVoice) utterance.voice = enVoice;
    
    window.speechSynthesis.speak(utterance);
  }

  function _initSpeechRecognition() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) return;
    
    _recognition = new SpeechRecognition();
    _recognition.continuous = true;
    _recognition.interimResults = true;
    _recognition.lang = "en-US";

    _recognition.onstart = () => {
      _isListening = true;
      _speechBaseText = document.getElementById("iw-answer-input")?.value.trim() || "";
      _speechTranscript = "";
      const micBtn = document.getElementById("iw-mic-btn");
      if (micBtn) {
        micBtn.classList.add("listening");
        micBtn.setAttribute("aria-pressed", "true");
        const label = document.getElementById("iw-mic-label");
        if (label) label.textContent = "Stop & submit";
      }
      const recordingLabel = document.getElementById("iw-recording-label");
      if (recordingLabel) recordingLabel.textContent = "Listening to your answer…";
      document.getElementById("iw-recording-state")?.classList.add("recording");
      const statusBar = document.getElementById("iw-mic-status");
      if (statusBar) statusBar.style.display = "flex";
    };

    _recognition.onresult = event => {
      const transcriptParts = [];
      for (let i = 0; i < event.results.length; ++i) {
        const transcript = event.results[i][0].transcript;
        transcriptParts.push(transcript);
      }
      _speechTranscript = transcriptParts.join(" ").trim();
      const answerEl = document.getElementById("iw-answer-input");
      if (answerEl && _speechTranscript) {
        answerEl.value = [_speechBaseText, _speechTranscript].filter(Boolean).join(" ");
      }
      const transcriptPreview = document.getElementById("iw-live-transcript");
      if (transcriptPreview) transcriptPreview.textContent = _speechTranscript;
    };

    _recognition.onerror = event => {
      console.error("Speech recognition error:", event.error);
      if (event.error === "not-allowed") {
        UI.showToast("Microphone access denied. Please grant permission in browser settings.", "error");
      }
      _stopSpeechRecognition();
    };

    _recognition.onend = () => {
      _isListening = false;
      const micBtn = document.getElementById("iw-mic-btn");
      if (micBtn) {
        micBtn.classList.remove("listening");
        micBtn.setAttribute("aria-pressed", "false");
      }
      const micLabel = document.getElementById("iw-mic-label");
      if (micLabel) micLabel.textContent = "Start speaking";
      document.getElementById("iw-recording-state")?.classList.remove("recording");
      const statusBar = document.getElementById("iw-mic-status");
      if (statusBar) statusBar.style.display = "none";
      const shouldSubmit = _speechTranscript.trim();
      const recordingLabel = document.getElementById("iw-recording-label");
      if (shouldSubmit && _isActive) {
        if (recordingLabel) recordingLabel.textContent = "Answer captured · preparing feedback…";
        send();
      } else if (_isActive && recordingLabel) {
        recordingLabel.textContent = "No speech detected. Tap the microphone and try again.";
      }
    };
  }

  function _toggleSpeechRecognition() {
    if (!_recognition) {
      _initSpeechRecognition();
    }
    if (!_recognition) {
      UI.showToast("Speech Recognition is not supported in this browser. Please use Chrome or Edge.", "warning");
      return;
    }

    if (_isListening) {
      _stopSpeechRecognition();
    } else {
      if (window.speechSynthesis) window.speechSynthesis.cancel();
      try {
        _recognition.start();
      } catch (e) {
        console.error("Failed to start speech recognition:", e);
      }
    }
  }

  function _stopSpeechRecognition() {
    if (_recognition && _isListening) {
      _recognition.stop();
    }
  }

  function stopVoice() {
    _stopSpeechRecognition();
    if (window.speechSynthesis) window.speechSynthesis.cancel();
    _stopCameraPreview();
  }

  function initVoiceToggle() {
    const buttons = [
      document.getElementById("voice-toggle-btn"),
      document.getElementById("iw-audio-toggle"),
    ].filter(Boolean);
    if (!buttons.length) return;

    const saved = localStorage.getItem("user_interview_voice_muted");
    _voiceMuted = saved === "true";
    const syncButtons = () => buttons.forEach(btn => {
      btn.textContent = _voiceMuted ? "Voice off" : "Voice on";
      btn.classList.toggle("muted", _voiceMuted);
      btn.setAttribute("aria-pressed", String(_voiceMuted));
    });
    syncButtons();

    buttons.forEach(btn => { btn.onclick = () => {
      _voiceMuted = !_voiceMuted;
      syncButtons();
      localStorage.setItem("user_interview_voice_muted", String(_voiceMuted));
      if (_voiceMuted) {
        if (window.speechSynthesis) window.speechSynthesis.cancel();
      } else {
        const question = document.getElementById("iw-stage-question")?.textContent
          || document.querySelector("#messages-wrap .iw-q-text")?.textContent;
        if (question && _isActive) _speakText(question);
      }
    }; });
  }

  function initMicButton() {
    const micBtn = document.getElementById("iw-mic-btn");
    if (micBtn) {
      micBtn.onclick = () => _toggleSpeechRecognition();
    }
  }

  function initCameraButton() {
    const button = document.getElementById("iw-camera-toggle");
    if (button) button.onclick = _toggleCameraPreview;
    window.addEventListener("pagehide", stopVoice);
  }

  async function _toggleCameraPreview() {
    if (_cameraStream) {
      _stopCameraPreview();
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      UI.showToast("Camera preview is not supported in this browser.", "warning");
      return;
    }
    try {
      _cameraStream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      const video = document.getElementById("iw-camera-video");
      const preview = document.getElementById("iw-camera-preview");
      const button = document.getElementById("iw-camera-toggle");
      if (video) {
        video.srcObject = _cameraStream;
        await video.play();
      }
      if (preview) preview.style.display = "block";
      if (button) {
        button.textContent = "Turn camera off";
        button.setAttribute("aria-pressed", "true");
      }
      document.querySelector(".iw-candidate-tile")?.classList.add("camera-on");
      const eyeStatus = document.getElementById("iw-eye-status");
      if (eyeStatus) eyeStatus.textContent = "CAMERA ON";
      const eyeConsent = document.getElementById("iw-eye-coach-consent")?.checked;
      const feedback = document.getElementById("iw-eye-feedback");
      if (eyeConsent) {
        if (feedback) feedback.textContent = "Loading on-device camera-facing coach…";
        _startEyeAnalysis(video);
      } else if (feedback) {
        feedback.textContent = "Camera on · analysis is off";
      }
    } catch (error) {
      _stopCameraPreview();
      UI.showToast(error.name === "NotAllowedError"
        ? "Camera access was denied. You can continue with voice only."
        : "Could not start camera preview. You can continue with voice only.", "warning");
    }
  }

  function _stopCameraPreview() {
    _stopEyeAnalysis();
    if (_cameraStream) {
      _cameraStream.getTracks().forEach(track => track.stop());
      _cameraStream = null;
    }
    const video = document.getElementById("iw-camera-video");
    const preview = document.getElementById("iw-camera-preview");
    const button = document.getElementById("iw-camera-toggle");
    if (video) video.srcObject = null;
    if (preview) preview.style.display = "none";
    if (button) {
      button.textContent = "Turn camera on";
      button.setAttribute("aria-pressed", "false");
    }
    document.querySelector(".iw-candidate-tile")?.classList.remove("camera-on");
    const eyeStatus = document.getElementById("iw-eye-status");
    if (eyeStatus) eyeStatus.textContent = "CAMERA OFF";
    const feedback = document.getElementById("iw-eye-feedback");
    if (feedback) feedback.textContent = "Optional self-view";
  }

  async function _startEyeAnalysis(video) {
    try {
      if (!_faceLandmarker) {
        const visionModule = await import("https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.2.3/vision_bundle.mjs");
        const vision = await visionModule.FilesetResolver.forVisionTasks(
          "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.2.3/wasm"
        );
        const modelUrl = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task";
        try {
          _faceLandmarker = await visionModule.FaceLandmarker.createFromOptions(vision, {
            baseOptions: { modelAssetPath: modelUrl, delegate: "GPU" },
            runningMode: "VIDEO", numFaces: 1,
          });
        } catch {
          _faceLandmarker = await visionModule.FaceLandmarker.createFromOptions(vision, {
            baseOptions: { modelAssetPath: modelUrl }, runningMode: "VIDEO", numFaces: 1,
          });
        }
      }
      const feedback = document.getElementById("iw-eye-feedback");
      const status = document.getElementById("iw-eye-status");
      if (feedback) feedback.textContent = "On-device estimate running · look toward your camera";
      if (status) status.textContent = "COACHING ON";
      _lastFaceTimestamp = 0;
      _eyeAnalysisTimer = window.setInterval(() => {
        if (!_cameraStream || !_faceLandmarker || video.readyState < 2) return;
        try {
          _lastFaceTimestamp = Math.max(performance.now(), _lastFaceTimestamp + 1);
          const result = _faceLandmarker.detectForVideo(video, _lastFaceTimestamp);
          const points = result.faceLandmarks?.[0];
          if (!points || points.length < 478) return;
          const eyeCentered = (irisIndex, cornerA, cornerB) => {
            const iris = points[irisIndex];
            const a = points[cornerA].x;
            const b = points[cornerB].x;
            const width = Math.abs(b - a);
            if (width < 0.001) return false;
            const ratio = (iris.x - Math.min(a, b)) / width;
            return ratio >= 0.28 && ratio <= 0.72;
          };
          const leftEye = eyeCentered(468, 33, 133);
          const rightEye = eyeCentered(473, 362, 263);
          const faceWidth = Math.abs(points[454].x - points[234].x);
          const midFace = (points[454].x + points[234].x) / 2;
          const centeredHead = faceWidth > 0.001 && Math.abs(points[1].x - midFace) / faceWidth < 0.14;
          _eyeSamples += 1;
          if (leftEye && rightEye && centeredHead) _screenFacingSamples += 1;
          if (feedback && _eyeSamples >= 8) {
            const pct = Math.round(100 * _screenFacingSamples / _eyeSamples);
            feedback.textContent = `Camera-facing estimate: ${pct}% of clear samples`;
          }
        } catch (error) {
          console.debug("Local camera coaching frame skipped:", error);
        }
      }, 400);
    } catch (error) {
      const feedback = document.getElementById("iw-eye-feedback");
      const status = document.getElementById("iw-eye-status");
      if (feedback) feedback.textContent = "On-device face model unavailable; camera preview still works";
      if (status) status.textContent = "PREVIEW ONLY";
      console.warn("Camera-facing coach unavailable:", error);
    }
  }

  function _stopEyeAnalysis() {
    if (_eyeAnalysisTimer) window.clearInterval(_eyeAnalysisTimer);
    _eyeAnalysisTimer = null;
    if (_faceLandmarker) {
      try { _faceLandmarker.close(); } catch { /* tolerate a partially loaded model */ }
      _faceLandmarker = null;
    }
  }

  function _getCameraCoachingSummary() {
    if (!document.getElementById("iw-eye-coach-consent")?.checked || _eyeSamples < 8) return null;
    const percentage = Math.round(100 * _screenFacingSamples / _eyeSamples);
    return {
      percentage,
      feedback: percentage >= 70
        ? "In this practice session, your face and gaze were often oriented toward the camera."
        : "Try moving the interview window close to the camera and glancing at the lens while listening.",
    };
  }

  async function loadHistory() {
    const host = document.getElementById("iw-performance-history");
    try {
      const history = await Api.getAdaptiveInterviewHistory();
      _renderPerformanceDashboard(history);
      if (!host) return;
      if (!history.length) {
        host.textContent = "Your completed interview practice scores will appear here.";
        return;
      }
      const chips = history.slice(0, 5).map(item =>
        `<span class="iw-history-chip">${_esc(item.role || "Interview")} · ${_esc(String(item.average_score))}/10 · ${item.answer_count} answers</span>`
      ).join("");
      host.innerHTML = `<strong>Recent practice</strong><div class="iw-history-list">${chips}</div>`;
    } catch (error) {
      if (host) host.textContent = "Performance history is unavailable right now.";
      const metrics = document.getElementById("iw-dashboard-metrics");
      const list = document.getElementById("iw-dashboard-history");
      if (metrics) metrics.innerHTML = "";
      if (list) list.innerHTML = `<div class="iw-dashboard-empty">Performance history is unavailable right now. Your interview feedback is still shown below.</div>`;
      console.warn("Interview history could not be loaded:", error);
    }
  }

  function _renderPerformanceDashboard(history) {
    const metrics = document.getElementById("iw-dashboard-metrics");
    const list = document.getElementById("iw-dashboard-history");
    if (!metrics || !list) return;
    const completed = (Array.isArray(history) ? history : []).filter(item =>
      item.status === "completed" && Number.isFinite(Number(item.average_score))
    );
    const totalAnswers = completed.reduce((sum, item) => sum + (Number(item.answer_count) || 0), 0);
    const average = completed.length
      ? (completed.reduce((sum, item) => sum + Number(item.average_score), 0) / completed.length).toFixed(1)
      : "—";
    metrics.innerHTML = `
      <div class="iw-dashboard-metric"><strong>${completed.length}</strong><span>Completed sessions</span></div>
      <div class="iw-dashboard-metric"><strong>${average}${completed.length ? "/10" : ""}</strong><span>Average session score</span></div>
      <div class="iw-dashboard-metric"><strong>${totalAnswers}</strong><span>Answers practiced</span></div>`;

    if (!completed.length) {
      list.innerHTML = `<div class="iw-dashboard-empty">Your completed sessions and performance trend will appear here.</div>`;
      return;
    }
    list.innerHTML = completed.slice(0, 8).map(item => {
      const role = _esc(item.role || "Interview practice");
      const company = item.company ? ` · ${_esc(item.company)}` : "";
      const updated = item.updated_at ? new Date(`${String(item.updated_at).replace(" ", "T")}Z`) : null;
      const date = updated && !Number.isNaN(updated.getTime())
        ? updated.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" })
        : "Completed practice";
      return `<article class="iw-dashboard-row">
        <div><div class="iw-dashboard-row-title">${role}${company}</div><div class="iw-dashboard-row-meta">${Number(item.answer_count) || 0} answers</div></div>
        <span class="iw-dashboard-row-date">${_esc(date)}</span>
        <strong class="iw-dashboard-row-score">${Number(item.average_score).toFixed(1)}/10</strong>
      </article>`;
    }).join("");
  }

  return {
    start,
    send,
    isActive: () => _isActive,
    renderMessages,
    resetAndRestart,
    initUploadZone,
    initIDE,
    initVoiceToggle,
    initMicButton,
    initCameraButton,
    loadHistory,
    stopVoice,
  };
})();
