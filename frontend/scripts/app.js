// frontend/scripts/app.js
// Application controller — wires everything together.

const App = (() => {
  // ── State ─────────────────────────────────────────────────
  let currentMode = null;   // 'study' | 'career'
  let currentTask = "notes";
  let _localNotifs = [];    // client-side notification queue
  let currentCareerDay = null;
  let _dayLoadRequestId = 0;
  let _sharedQuota = null;
  const studyTaskPlaceholders = {
    notes: "What would you like to understand? Ask a question or attach your study material…",
    assignment: "Describe the assignment or paste its brief…",
    research: "Describe your research question, sources, or draft…",
    report: "Describe the report or share its brief…",
  };
  const studyTaskLabels = {
    notes: ["Study notes", "Clear step-by-step explanations, examples, and key takeaways."],
    assignment: ["Assignment help", "Plan and improve your work while keeping the writing yours."],
    research: ["Research guidance", "Develop your question, evaluate sources, and improve your draft."],
    report: ["Report writing", "Organize findings into a clear professional report."],
  };

  // ── DOM elements ──────────────────────────────────────────
  const gateway          = document.getElementById("gateway");
  const appEl            = document.getElementById("app");
  const sidebar          = document.getElementById("sidebar");
  const trackerPanel     = document.getElementById("tracker-panel");
  const notifPanel       = document.getElementById("notif-panel");
  const careerConfigBar  = document.getElementById("career-config-bar");
  const studyToolbar     = document.getElementById("study-toolbar");
  const interviewConfigBar = document.getElementById("interview-config-bar");
  const userInput        = document.getElementById("user-input");
  const fileInputEl      = document.getElementById("file-input");

  // ── Safe session storage helpers ──────────────────────────
  const safeGet = k => { try { return sessionStorage.getItem(k); } catch { return null; } };
  const safeSet = (k,v) => { try { sessionStorage.setItem(k,v); } catch {} };
  const safeRm  = k => { try { sessionStorage.removeItem(k); } catch {} };

  // ── Career config reader ───────────────────────────────────
  function _getCareerConfig() {
    return {
      role:          document.getElementById("cc-role").value.trim() || "Python Developer",
      duration:      document.getElementById("cc-duration").value,
      hours_per_day: document.getElementById("cc-hours").value,
      level:         document.getElementById("cc-level").value,
      dsa_track:     document.getElementById("cc-dsa").value,
    };
  }

  function _setRoadmapButtonState(chatId) {
    const button = document.getElementById("cc-generate-btn");
    if (!button || currentMode !== "career") return;
    const ready = Boolean(Store.getRoadmapId(chatId));
    button.disabled = ready;
    button.textContent = ready ? "Roadmap ready" : "Generate roadmap";
  }

  // ── Workspace activation ───────────────────────────────────
  function activateWorkspace(mode, pushState = true) {
    const previousMode = currentMode;
    if (previousMode === "interview" && mode !== "interview") Interview.stopVoice();
    if (mode === "study" && previousMode !== "study") currentTask = "notes";
    currentMode = mode;
    safeSet(CONFIG.STORAGE_KEY, mode);

    // Push a history entry so Back navigates back to gateway
    if (pushState) {
      history.pushState({ isai: true, mode }, "", "#" + mode);
    }

    gateway.classList.add("gw-hidden");
    appEl.classList.add("active");

    const isStudy    = mode === "study";
    const isCareer   = mode === "career";
    const isInterview = mode === "interview";
    if (!isInterview) appEl.classList.remove("iw-live-mode", "iw-results-mode");
    const interviewStage = document.getElementById("iw-interview-stage");
    if (interviewStage && !isInterview) interviewStage.classList.remove("active");
    UI.setEnvBadge(mode);

    careerConfigBar.classList.toggle("visible", isCareer);
    const generateRoadmapBtn = document.getElementById("cc-generate-btn");
    if (generateRoadmapBtn && isCareer) {
      generateRoadmapBtn.disabled = false;
      generateRoadmapBtn.textContent = "Generate roadmap";
    }
    studyToolbar.classList.toggle("visible", isStudy);
    trackerPanel.classList.toggle("visible", isCareer);

    if (interviewConfigBar) interviewConfigBar.classList.toggle("visible", isInterview);

    const voiceBtn = document.getElementById("voice-toggle-btn");
    if (voiceBtn) voiceBtn.style.display = isInterview ? "" : "none";

    // Hide attach zone in interview mode (not needed)
    const inputZone = document.querySelector(".input-zone");
    if (inputZone) inputZone.style.display = isInterview ? "none" : "";
    // Show interview input instead
    const interviewInput = document.getElementById("interview-input-zone");
    if (interviewInput) interviewInput.style.display = isInterview ? "" : "none";

    userInput.placeholder = isStudy
      ? "Ask anything academic, upload a PDF, or request notes…"
      : isCareer
        ? "Ask about a roadmap skill, day, or resource…"
        : "Type your interview answer here and press Enter to submit…";

    // ── Restore or create a mode-specific chat ────────────────
    const existingId = Store.getLatestChatForMode(mode);
    if (existingId) {
      Store.selectChat(existingId);
    } else {
      Store.createChat(mode);
    }
    _setRoadmapButtonState(Store.currentId);
    setTask(currentTask);

    _renderSidebar();

    // Restore attachment name badge (file object is gone after refresh)
    const attName = Store.getAttachmentName(Store.currentId);
    if (attName) UI.showFile(attName + " (re-upload to use)");
    else UI.clearFile();

    if (isInterview) {
      // Use interview renderer for message restoration
      Interview.renderMessages(Store.getMessages(Store.currentId));
      Interview.loadHistory();
    } else {
      UI.renderMessages(Store.getMessages(Store.currentId), mode);
      if (mode === "study") _restoreLearningViewer(Store.currentId);
    }

    if (!isStudy && !isInterview) {
      UI.renderTracker([], null, _onDayBoxClick);
      _silentProgressFetch();
      _pollNotifications();
    }

    userInput.focus();
  }

  function deactivateToHub() {
    if (currentMode === "interview") Interview.stopVoice();
    appEl.classList.remove("iw-live-mode", "iw-results-mode");
    // The progress page hides the workspace layout while it is open. Always
    // clear that presentation state when navigating back to the hub so the
    // next workspace can render without requiring a page refresh.
    const progressPage = document.getElementById("student-progress-page");
    const mainLayout = document.querySelector(".main-layout");
    if (progressPage) progressPage.style.display = "none";
    if (mainLayout) mainLayout.style.display = "";
    safeRm(CONFIG.STORAGE_KEY);
    appEl.classList.remove("active");
    gateway.classList.remove("gw-hidden");
    currentMode = null;
    UI.clearFile();
    userInput.value = "";

    // Hide interview config bar
    const interviewBar = document.getElementById("interview-config-bar");
    if (interviewBar) interviewBar.classList.remove("visible", "collapsed");

    // Hide ide toggle btn
    const ideToggleBtn = document.getElementById("ide-toggle-btn");
    if (ideToggleBtn) {
      ideToggleBtn.style.display = "none";
      ideToggleBtn.classList.remove("active");
    }

    // Hide weekly interview btn
    const weeklyBtn = document.getElementById("weekly-interview-btn");
    if (weeklyBtn) weeklyBtn.style.display = "none";

    const voiceBtn = document.getElementById("voice-toggle-btn");
    if (voiceBtn) voiceBtn.style.display = "none";

    // Replace history entry so another Back press leaves the site (expected behaviour)
    history.replaceState({ isai: false }, "", location.pathname + location.search);
  }

  // ── History (Back button) handler ─────────────────────────
  window.addEventListener("popstate", e => {
    if (currentMode) {
      // We were in a workspace — go back to gateway
      deactivateToHub();
      // Push a clean state so subsequent Back works normally
      history.pushState({ isai: false }, "", location.pathname + location.search);
    }
  });

  // ── Chat management ────────────────────────────────────────
  function _newChat() {
    if (currentMode === "interview" && Interview.isActive()) {
      UI.showToast("Finish this interview before starting another session.", "info");
      return;
    }
    Store.createChat(currentMode);
    _setRoadmapButtonState(Store.currentId);
    UI.clearFile();
    if (currentMode === "interview") {
      Interview.resetAndRestart();
    } else {
      UI.renderMessages([], currentMode);
    }
    _renderSidebar();
    if (currentMode === "career") _silentProgressFetch();
    _closeSidebarOnMobile();
  }

  function startNewInterviewSession() {
    if (currentMode !== "interview") return;
    _newChat();
  }

  function _closeSidebarOnMobile() {
    if (window.matchMedia("(max-width: 900px)").matches) {
      sidebar.classList.add("collapsed");
    }
  }

  function _selectChat(id) {
    Store.selectChat(id);
    _setRoadmapButtonState(id);
    const attName = Store.getAttachmentName(id);
    if (attName) UI.showFile(attName + " (re-upload to use)");
    else UI.clearFile();
    if (currentMode === "interview") {
      Interview.renderMessages(Store.getMessages(id));
    } else {
      UI.renderMessages(Store.getMessages(id), currentMode);
      if (currentMode === "study") _restoreLearningViewer(id);
    }
    _renderSidebar();
    if (currentMode === "career") _silentProgressFetch();
    _closeSidebarOnMobile();
  }

  async function _restoreLearningViewer(chatId) {
    try {
      const session = await Api.getLearningSessionForChat(chatId);
      if (!session || Store.currentId !== chatId || currentMode !== "study") return;
      const wrap = document.getElementById("messages-wrap");
      if (wrap && session.concepts?.length) {
        const assistantBubbles = wrap.querySelectorAll(".msg.assistant .bubble");
        const visualHost = assistantBubbles[assistantBubbles.length - 1] || null;
        UI.renderConceptViewer(session.concepts, wrap, { sourceExcerpt: session.source_text || "", visualHost });
      }
    } catch (error) {
      console.warn("Could not restore saved concepts:", error);
    }
  }

  function _deleteChat(id) {
    const mode = Store.getChat(id)?.mode || currentMode;
    if (!Store.deleteChat(id)) {
      UI.showToast("Cannot delete the last session in this workspace.", "warning");
      return;
    }
    Api.deleteSession(id).catch(() => {});
    UI.renderMessages(Store.getMessages(Store.currentId), currentMode);
    UI.renderTracker([], null, _onDayBoxClick);
    _renderSidebar();
  }

  function _renderSidebar() {
    if (!currentMode) return;
    const ids = Store.getChatsByMode(currentMode);
    const chats = {};
    ids.forEach(id => { chats[id] = Store.getChat(id); });
    UI.renderSidebar(chats, Store.currentId, _selectChat, Chat.downloadTranscript, _deleteChat);
  }

  // ── Progress & tracker ─────────────────────────────────────
  async function _silentProgressFetch() {
    if (!Store.currentId) return;
    const chatId = Store.currentId;
    try {
      const data = await Api.fetchProgress({ chatId, careerConfig: _getCareerConfig() });
      if (Store.currentId !== chatId || currentMode !== "career") return;

      if (data.text === "") {
        UI.renderTracker([], null, _onDayBoxClick);
      } else {
        if (data.tracker) handleTrackerUpdate(data.tracker);
        if (data.weekend) handleWeekendInterview(data.weekend);

        const introText = data.text || data.answer || "";
        if (introText && !Store.hasLoadingMessage(chatId) && !Store.hasRoadmap(chatId)) {
          Store.addMessage(chatId, "assistant", introText);
          UI.renderMessages(Store.getMessages(chatId), currentMode);
        }
      }
      await _restoreEnrichedRoadmap(chatId, data.tracker || []);
    } catch (error) {
      if (Store.currentId === chatId && currentMode === "career") {
        UI.showToast(error.message || "Could not load career progress.", "error");
      }
    } finally {
      if (Store.currentId === chatId && currentMode === "career") {
        _setRoadmapButtonState(chatId);
      }
    }
  }

  function handleTrackerUpdate(tracker) {
    currentCareerDay = tracker.find(d => d.status === "in_progress")?.day
      || tracker.find(d => d.status === "pending")?.day
      || null;
    UI.renderTracker(tracker, currentCareerDay, _onDayBoxClick);

    // Toggle weekly interview button
    const weeklyBtn = document.getElementById("weekly-interview-btn");
    if (weeklyBtn) {
      if (currentCareerDay && (currentCareerDay % 7 === 6 || currentCareerDay % 7 === 0)) {
        weeklyBtn.style.display = "inline-block";
      } else {
        weeklyBtn.style.display = "none";
      }
    }
  }

  function _roadmapTracker(roadmap, legacyTracker = []) {
    const legacyByDay = new Map((legacyTracker || []).map(day => [day.day, day.status]));
    return (roadmap.days || []).map(day => {
      const legacyStatus = legacyByDay.get(day.day_number);
      if (legacyStatus === "completed" || legacyStatus === "failed") {
        return { day: day.day_number, status: legacyStatus };
      }
      if (day.completion?.completed || day.status === "completed") {
        return { day: day.day_number, status: "completed" };
      }
      const resources = day.resources || [];
      const hasProgress = resources.some(resource =>
        ["completed", "in_progress"].includes(resource.progress?.status)
      );
      return { day: day.day_number, status: hasProgress || day.status === "in_progress" ? "in_progress" : "pending" };
    });
  }

  function _applyEnrichedRoadmap(roadmap, legacyTracker = []) {
    const roadmapId = roadmap.id || roadmap.roadmap_id;
    if (!roadmapId || !Store.currentId) return;
    Store.setRoadmapId(Store.currentId, roadmapId);
    const tracker = _roadmapTracker(roadmap, legacyTracker);
    handleTrackerUpdate(tracker);
    UI.renderRoadmapDays(roadmap, tracker, _onDayBoxClick);
    const generateButton = document.getElementById("cc-generate-btn");
    if (generateButton) {
      generateButton.disabled = true;
      generateButton.textContent = "Roadmap ready";
    }
  }

  async function _restoreEnrichedRoadmap(chatId, legacyTracker = []) {
    let roadmap = null;
    const savedRoadmapId = Store.getRoadmapId(chatId);
    if (savedRoadmapId) {
      try {
        roadmap = await Api.getRoadmap(savedRoadmapId);
      } catch {
        Store.setRoadmapId(chatId, null);
      }
      if (!roadmap) Store.setRoadmapId(chatId, null);
    }
    if (!roadmap) roadmap = await Api.getRoadmapForChat(chatId);
    if (roadmap) {
      Store.setRoadmapId(chatId, roadmap.id || roadmap.roadmap_id);
      if (Store.currentId === chatId && currentMode === "career") {
        _applyEnrichedRoadmap(roadmap, legacyTracker);
      }
    }
    return roadmap;
  }

  async function syncEnrichedRoadmap(chatId, careerConfig, legacyTracker = []) {
    let roadmap = await _restoreEnrichedRoadmap(chatId, legacyTracker);
    if (!roadmap) {
      const duration = Number.parseInt(careerConfig.duration, 10) || 30;
      roadmap = await Api.createEnrichedRoadmap({
        role: careerConfig.role,
        level: careerConfig.level,
        durationDays: duration,
        hoursPerDay: careerConfig.hours_per_day,
        dsaTrack: careerConfig.dsa_track === "yes",
        chatId,
      });
    }
    if (Store.currentId === chatId && currentMode === "career") {
      _applyEnrichedRoadmap(roadmap, legacyTracker);
    } else if (Store.getChat(chatId)) {
      Store.setRoadmapId(chatId, roadmap.id || roadmap.roadmap_id);
    }
    return roadmap;
  }

  async function _onDayBoxClick(dayObj) {
    try {
      const activeChatId = Store.currentId;
      const activeRoadmapId = Store.getRoadmapId(activeChatId);
      const requestedDay = Number(dayObj.day);
      const requestId = ++_dayLoadRequestId;
      if (!activeRoadmapId) {
        UI.showToast("Generate a roadmap before opening day resources.", "info");
        return;
      }
      const dayData = await Api.getRoadmapDay(activeRoadmapId, requestedDay);
      // A slower response for an earlier click or a previous chat must not
      // replace the day the student selected most recently.
      if (requestId !== _dayLoadRequestId || Store.currentId !== activeChatId ||
          Store.getRoadmapId(activeChatId) !== activeRoadmapId) return;
      if (!dayData || Number(dayData.day_number) !== requestedDay) {
        throw new Error(`The server returned the wrong data for Day ${requestedDay}. Please retry.`);
      }
      if (dayData) {
        UI.openRoadmapDayModal(dayData, async (resId, status) => {
          await Api.updateRoadmapProgress(activeRoadmapId, {
            resourceId: resId,
            roadmapDayId: dayData.id,
            status,
          });
          const roadmap = await Api.getRoadmap(activeRoadmapId);
          if (!roadmap) throw new Error("Roadmap could not be refreshed after saving progress.");
          if (Store.currentId !== activeChatId || Store.getRoadmapId(activeChatId) !== activeRoadmapId) return null;
          if (Store.currentId === activeChatId && currentMode === "career") {
            _applyEnrichedRoadmap(roadmap);
          }
          return roadmap.days.find(day => Number(day.day_number) === requestedDay) || null;
        }, async submissionText => {
          await Api.submitRoadmapPractice(activeRoadmapId, dayObj.day, submissionText);
          const roadmap = await Api.getRoadmap(activeRoadmapId);
          if (!roadmap) throw new Error("Roadmap could not be refreshed after saving the practice attempt.");
          if (Store.currentId !== activeChatId || Store.getRoadmapId(activeChatId) !== activeRoadmapId) return null;
          if (Store.currentId === activeChatId && currentMode === "career") {
            _applyEnrichedRoadmap(roadmap);
          }
          return roadmap.days.find(day => Number(day.day_number) === requestedDay) || null;
        }, async quizAnswer => {
          await Api.submitRoadmapQuiz(activeRoadmapId, dayObj.day, quizAnswer);
          const roadmap = await Api.getRoadmap(activeRoadmapId);
          if (!roadmap) throw new Error("Roadmap could not be refreshed after grading the quiz.");
          if (Store.currentId !== activeChatId || Store.getRoadmapId(activeChatId) !== activeRoadmapId) return null;
          if (Store.currentId === activeChatId && currentMode === "career") {
            _applyEnrichedRoadmap(roadmap);
          }
          return roadmap.days.find(day => Number(day.day_number) === requestedDay) || null;
        }, async scheduledDate => {
          await Api.updateRoadmapDaySchedule(activeRoadmapId, requestedDay, scheduledDate);
          const roadmap = await Api.getRoadmap(activeRoadmapId);
          if (!roadmap) throw new Error("Roadmap could not be refreshed after changing the study date.");
          if (Store.currentId !== activeChatId || Store.getRoadmapId(activeChatId) !== activeRoadmapId) return null;
          if (currentMode === "career") _applyEnrichedRoadmap(roadmap);
          return roadmap.days.find(day => Number(day.day_number) === requestedDay) || null;
        });
        return;
      }
    } catch (e) {
      UI.showToast(e.message || "Could not load this roadmap day.", "error");
      return;
    }

    const msgs = {
      completed: `Day ${dayObj.day} completed.`,
      failed:    `Day ${dayObj.day} not completed. Review and try again.`,
      pending:   `Day ${dayObj.day} not started yet.`,
    };
    _addLocalNotif("info", `Day ${dayObj.day}`, msgs[dayObj.status] || "");
  }

  // ── Notifications ──────────────────────────────────────────
  async function _pollNotifications() {
    if (!Store.currentId || currentMode !== "career") return;
    try {
      const data = await Api.getNotifications(Store.currentId);
      if (data.count > 0) {
        UI.setNotifDot(true);
        UI.renderNotifications(data.notifications);
      }
      setTimeout(_pollNotifications, 30_000);
    } catch { setTimeout(_pollNotifications, 60_000); }
  }

  function _addLocalNotif(type, title, body) {
    const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    _localNotifs.unshift({ type, title, body, created_at: time });
    UI.setNotifDot(true);
    UI.renderNotifications(_localNotifs);
  }

  async function _openNotifPanel() {
    if (notifPanel.classList.contains("open")) {
      notifPanel.classList.remove("open");
      return;
    }
    notifPanel.classList.add("open");
    UI.setNotifDot(false);

    if (Store.currentId) {
      try {
        const data = await Api.getNotifications(Store.currentId);
        const merged = [..._localNotifs, ...(data.notifications || [])];
        UI.renderNotifications(merged);
        await Api.markNotificationsRead(Store.currentId);
      } catch { UI.renderNotifications(_localNotifs); }
    }
  }

  // ── Task pills ─────────────────────────────────────────────
  function setTask(task) {
    currentTask = studyTaskPlaceholders[task] ? task : "notes";
    const [label, description] = studyTaskLabels[currentTask];
    const titleEl = document.getElementById("study-mode-title");
    const descriptionEl = document.getElementById("study-mode-description");
    if (titleEl) titleEl.textContent = label;
    if (descriptionEl) descriptionEl.textContent = description;
    document.querySelectorAll(".study-tool-button").forEach(button => {
      const active = button.dataset.task === currentTask;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    });
    const writingTools = document.getElementById("study-writing-tools");
    if (writingTools && currentTask !== "notes") writingTools.open = false;
    const returnButton = document.getElementById("study-notes-return");
    if (returnButton) returnButton.hidden = currentTask === "notes";
    if (currentMode === "study" && userInput) {
      userInput.placeholder = studyTaskPlaceholders[currentTask];
    }
    if (currentMode === "study" && Store.currentId && Store.getMessages(Store.currentId).length === 0) {
      UI.renderMessages([], currentMode);
    }
  }

  // ── Document attachment ────────────────────────────────────
  function _bindAttachButton() {
    document.getElementById("attach-btn").onclick = () => fileInputEl.click();
  }

  // ── File input ─────────────────────────────────────────────
  function _bindFileInput() {
    fileInputEl.onchange = e => {
      const f = e.target.files[0];
      if (!f) return;
      Store.setAttachment(Store.currentId, f);
      UI.showFile(f.name);
    };

    document.getElementById("file-badge-clear").onclick = () => {
      Store.setAttachment(Store.currentId, null);
      fileInputEl.value = "";
      UI.clearFile();
    };
  }

  function _updateApiKeyStatusUI() {
    const key = localStorage.getItem("user_groq_api_key");
    const gwStatus = document.getElementById("gateway-key-status");
    const modalKeyInput = document.getElementById("modal-groq-key");
    const quotaStatus = document.getElementById("shared-key-quota-status");

    if (CONFIG.MOCK_MODE) {
      if (gwStatus) {
        gwStatus.className = "key-status-badge active";
        gwStatus.textContent = "Local demo mode";
      }
      if (modalKeyInput) modalKeyInput.value = "";
      if (quotaStatus) quotaStatus.textContent = "Responses use local sample data. No backend requests are made.";
      return;
    }

    if (key) {
      if (gwStatus) {
        gwStatus.className = "key-status-badge active";
        gwStatus.textContent = "Using your API key";
      }
      if (modalKeyInput) {
        modalKeyInput.value = key;
      }
      if (quotaStatus) {
        quotaStatus.textContent = "Your Groq key is active. Requests use your Groq account's limits, not the shared daily allowance.";
      }
    } else {
      if (gwStatus) {
        const remaining = _sharedQuota?.requests_remaining;
        const limit = _sharedQuota?.daily_limit;
        const serverKeyAvailable = _sharedQuota?.server_key_configured;
        gwStatus.className = serverKeyAvailable && Number.isInteger(remaining) && remaining > 0
          ? "key-status-badge active"
          : "key-status-badge shared";
        gwStatus.textContent = serverKeyAvailable && Number.isInteger(remaining) && Number.isInteger(limit)
          ? `Shared key: ${remaining}/${limit} left today`
          : serverKeyAvailable === false
            ? "Shared key unavailable"
            : "Shared AI access";
      }
      if (modalKeyInput) {
        modalKeyInput.value = "";
      }
      if (quotaStatus) {
        if (_sharedQuota && !_sharedQuota.server_key_configured) {
          quotaStatus.textContent = "The shared Groq key is not configured. Add your own Groq API key to continue.";
        } else if (_sharedQuota) {
          quotaStatus.textContent =
            `${_sharedQuota.requests_remaining} of ${_sharedQuota.daily_limit} shared-key AI questions remain today (resets at 00:00 UTC). Add your own key to use your Groq account instead.`;
        } else {
          quotaStatus.textContent = "Shared-key use is limited to 5 AI questions per user each UTC day.";
        }
      }
    }
  }

  function _refreshSharedQuota() {
    Api.getUsage()
      .then(data => {
        _sharedQuota = data.quota;
        _updateApiKeyStatusUI();
      })
      .catch(error => console.warn("[API] Could not refresh shared-key usage:", error));
  }

  function _wireApiKeyModal() {
    const apiBtn = document.getElementById("api-key-btn");
    const gwApiBtn = document.getElementById("gateway-key-btn");
    const closeBtn = document.getElementById("api-key-close-btn");
    const modal = document.getElementById("api-key-modal");
    const saveBtn = document.getElementById("api-key-save-btn");
    const clearBtn = document.getElementById("api-key-clear-btn");
    const keyInput = document.getElementById("modal-groq-key");
    const toggleVisBtn = document.getElementById("toggle-groq-key-visibility");

    window.addEventListener("shared-key-quota", event => {
      const { mode, remaining, limit } = event.detail;
      if (mode === "shared" && Number.isInteger(remaining) && Number.isInteger(limit)) {
        _sharedQuota = {
          ..._sharedQuota,
          server_key_configured: true,
          requests_remaining: remaining,
          daily_limit: limit,
        };
        _updateApiKeyStatusUI();
      }
    });

    const openModal = () => {
      _updateApiKeyStatusUI();
      _refreshSharedQuota();
      if (modal) {
        modal.style.display = "flex";
      }
      if (keyInput) {
        keyInput.focus();
      }
    };

    const closeModal = () => {
      if (modal) modal.style.display = "none";
    };

    if (apiBtn) apiBtn.onclick = openModal;
    if (gwApiBtn) gwApiBtn.onclick = openModal;
    if (closeBtn) closeBtn.onclick = closeModal;

    if (modal) {
      modal.onclick = e => {
        if (e.target === modal) closeModal();
      };
    }

    if (saveBtn) {
      saveBtn.onclick = () => {
        if (!keyInput) return;
        const val = keyInput.value.trim();
        if (!val) {
          UI.showToast("Please enter a valid token.", "warning");
          return;
        }
        localStorage.setItem("user_groq_api_key", val);
        _updateApiKeyStatusUI();
        UI.showToast("Groq API key saved successfully!", "success");
        closeModal();
      };
    }

    if (clearBtn) {
      clearBtn.onclick = () => {
        localStorage.removeItem("user_groq_api_key");
        _updateApiKeyStatusUI();
        UI.showToast("Groq API key cleared.", "info");
        closeModal();
      };
    }

    if (toggleVisBtn && keyInput) {
      toggleVisBtn.onclick = () => {
        const isPass = keyInput.type === "password";
        keyInput.type = isPass ? "text" : "password";
        toggleVisBtn.textContent = isPass ? "Hide" : "Show";
      };
    }
  }

  function _wireStudentProfile() {
    const openBtns = [document.getElementById("gateway-profile-btn"), document.getElementById("topbar-profile-btn")].filter(Boolean);
    const closeBtn = document.getElementById("student-profile-close");
    const progressPage = document.getElementById("student-progress-page");
    const consent = document.getElementById("student-profile-consent");
    const summary = document.getElementById("student-profile-summary");
    const stats = document.getElementById("student-profile-stats");
    const skillAnalysis = document.getElementById("student-profile-skill-analysis");
    const exportBtn = document.getElementById("student-profile-export");
    const clearEvidenceBtn = document.getElementById("student-profile-clear-evidence");
    const goalForm = document.getElementById("student-goal-form");
    const goalTitle = document.getElementById("student-goal-title");
    const goalDate = document.getElementById("student-goal-date");
    const goalList = document.getElementById("student-goal-list");
    const mainLayout = document.querySelector(".main-layout");
    if (!openBtns.length || !progressPage) return;
    const hideProfile = () => {
      progressPage.style.display = "none";
      if (mainLayout) mainLayout.style.display = "";
    };

    const renderReviewQueue = (analysis, reviews) => {
      const reviewHeading = document.createElement("h4");
      reviewHeading.textContent = `Recall reviews due · ${reviews.length}`;
      analysis.append(reviewHeading);
      if (!reviews.length) {
        const empty = document.createElement("p");
        empty.className = "student-profile-empty";
        empty.textContent = "Nothing is due right now. Complete a recall check in a lesson to schedule a future review.";
        analysis.append(empty);
        return;
      }
      const list = document.createElement("div");
      list.className = "student-profile-reviews";
      for (const review of reviews) {
        const row = document.createElement("article");
        row.className = "student-profile-review";
        const copy = document.createElement("div");
        const title = document.createElement("strong");
        title.textContent = review.title;
        const topic = document.createElement("small");
        topic.textContent = review.topic;
        copy.append(title, topic);
        const button = document.createElement("button");
        button.type = "button";
        button.className = "btn btn-secondary";
        button.textContent = "Review now";
        button.onclick = () => {
          hideProfile();
          prepareConceptReview(review);
        };
        row.append(copy, button);
        list.append(row);
      }
      analysis.append(list);
    };

    const renderConceptEvidence = (analysis, concepts) => {
      const heading = document.createElement("h4");
      heading.textContent = "Concept evidence · saved work, not an AI mastery score";
      analysis.append(heading);
      if (!concepts.length) {
        const empty = document.createElement("p");
        empty.className = "student-profile-empty";
        empty.textContent = "No concept progress is recorded yet. Finish a lesson check to start an evidence history.";
        analysis.append(empty);
        return;
      }
      const list = document.createElement("div");
      list.className = "student-profile-concepts";
      for (const concept of concepts) {
        const card = document.createElement("details");
        card.className = "student-profile-concept";
        const summaryRow = document.createElement("summary");
        const title = document.createElement("strong");
        title.textContent = concept.title;
        const state = document.createElement("span");
        state.textContent = concept.status === "in_progress"
          ? "Still practising"
          : (concept.recall_attempts || []).length ? "Recall check saved" : "Lesson progress marked complete";
        const subject = document.createElement("small");
        subject.textContent = `${concept.subject || "Study"} · ${concept.topic} · updated ${String(concept.progress_updated_at || "").slice(0, 10)}`;
        const summaryCopy = document.createElement("span");
        summaryCopy.className = "student-profile-concept-summary";
        summaryCopy.append(title, state, subject);
        summaryRow.append(summaryCopy);
        const caret = document.createElement("span");
        caret.textContent = "View evidence";
        summaryRow.append(caret);
        card.append(summaryRow);

        const body = document.createElement("div");
        body.className = "student-profile-concept-body";
        const note = document.createElement("p");
        note.className = "student-profile-empty";
        note.textContent = concept.evidence_note;
        body.append(note);
        const attempts = concept.recall_attempts || [];
        if (!attempts.length) {
          const empty = document.createElement("p");
          empty.textContent = "No recall answer has been saved for this concept.";
          body.append(empty);
        } else {
          for (const attempt of attempts) {
            const evidence = document.createElement("blockquote");
            evidence.className = "student-profile-recall-evidence";
            const meta = document.createElement("small");
            meta.textContent = `Self-rating: ${attempt.recall_rating} · ${String(attempt.created_at || "").slice(0, 10)} · next review ${String(attempt.next_due_at || "").slice(0, 10)}`;
            const answer = document.createElement("p");
            answer.textContent = attempt.answer_text;
            evidence.append(meta, answer);
            body.append(evidence);
          }
        }
        card.append(body);
        list.append(card);
      }
      analysis.append(list);
    };

    const renderGoals = (goals, errorMessage = "") => {
      if (!goalList) return;
      goalList.replaceChildren();
      if (errorMessage) {
        const error = document.createElement("p");
        error.className = "student-profile-empty";
        error.textContent = errorMessage;
        goalList.append(error);
        return;
      }
      if (!goals.length) {
        const empty = document.createElement("p");
        empty.className = "student-profile-empty";
        empty.textContent = "Add a goal to give your learning a clear direction.";
        goalList.append(empty);
        return;
      }
      for (const goal of goals) {
        const card = document.createElement("article");
        card.className = `student-goal-card is-${goal.status}`;
        const copy = document.createElement("div");
        const title = document.createElement("strong");
        title.textContent = goal.title;
        const meta = document.createElement("small");
        const target = goal.target_date ? `Target ${goal.target_date}` : "No target date";
        meta.textContent = `${goal.status[0].toUpperCase()}${goal.status.slice(1)} · ${target}`;
        copy.append(title, meta);
        const editForm = document.createElement("form");
        editForm.className = "student-goal-edit-form";
        editForm.hidden = true;
        const editTitle = document.createElement("input");
        editTitle.type = "text";
        editTitle.maxLength = 160;
        editTitle.required = true;
        editTitle.setAttribute("aria-label", "Learning goal");
        editTitle.value = goal.title;
        const editDate = document.createElement("input");
        editDate.type = "date";
        editDate.setAttribute("aria-label", "Target date");
        editDate.value = goal.target_date || "";
        const saveEdit = document.createElement("button");
        saveEdit.type = "submit";
        saveEdit.className = "btn btn-secondary";
        saveEdit.textContent = "Save changes";
        const cancelEdit = document.createElement("button");
        cancelEdit.type = "button";
        cancelEdit.className = "btn btn-secondary";
        cancelEdit.textContent = "Cancel";
        cancelEdit.onclick = () => { editForm.hidden = true; editButton.focus(); };
        editForm.append(editTitle, editDate, saveEdit, cancelEdit);
        editForm.onsubmit = async event => {
          event.preventDefault();
          saveEdit.disabled = true;
          try {
            await Api.updateStudentGoal(goal.id, { title: editTitle.value.trim(), target_date: editDate.value || null });
            await refreshProfile();
            summary.textContent = "Goal updated.";
          } catch (error) { summary.textContent = error.message || "Could not update this goal."; }
          finally { saveEdit.disabled = false; }
        };
        const actions = document.createElement("div");
        actions.className = "student-goal-actions";
        const editButton = document.createElement("button");
        editButton.type = "button";
        editButton.className = "btn btn-secondary";
        editButton.textContent = "Edit";
        editButton.onclick = () => { editForm.hidden = false; editTitle.focus(); };
        actions.append(editButton);
        if (goal.status !== "completed") {
          const stateButton = document.createElement("button");
          stateButton.type = "button";
          stateButton.className = "btn btn-secondary";
          stateButton.textContent = goal.status === "active" ? "Pause" : "Resume";
          stateButton.onclick = () => mutateGoal(goal.id, { status: goal.status === "active" ? "paused" : "active" });
          actions.append(stateButton);
          const completeButton = document.createElement("button");
          completeButton.type = "button";
          completeButton.className = "btn btn-secondary";
          completeButton.textContent = "Complete";
          completeButton.onclick = () => mutateGoal(goal.id, { status: "completed" });
          actions.append(completeButton);
        }
        const deleteButton = document.createElement("button");
        deleteButton.type = "button";
        deleteButton.className = "btn btn-secondary";
        deleteButton.textContent = "Delete";
        deleteButton.onclick = async () => {
          if (!window.confirm(`Delete the goal “${goal.title}”?`)) return;
          try { await Api.deleteStudentGoal(goal.id); await refreshProfile(); }
          catch (error) { summary.textContent = error.message || "Could not delete this goal."; }
        };
        actions.append(deleteButton);
        card.append(copy, editForm, actions);
        goalList.append(card);
      }
    };

    const render = (profile, privateDueReviews = [], goals = [], goalError = "") => {
      consent.checked = Boolean(profile.evidence_profile_enabled);
      renderGoals(goals, goalError);
      const person = profile.profile || {};
      summary.textContent = person.full_name
        ? `Private profile for ${person.full_name}.`
        : "Your profile is private to your account.";
      stats.replaceChildren();
      skillAnalysis?.replaceChildren();
      const analysis = document.getElementById("student-profile-analysis");
      analysis.replaceChildren();
      if (!profile.evidence_profile_enabled) {
        const prompt = document.createElement("p");
        prompt.className = "student-profile-empty";
        prompt.textContent = "Turn on your private evidence profile to see performance insights. Until then, Zora does not summarize your assessment results here.";
        stats.append(prompt);
        renderReviewQueue(analysis, privateDueReviews);
        return;
      }
      const values = profile.stats || {};
      const cards = [
        ["Concepts marked complete", values.concepts_completed ?? 0],
        ["Concepts in progress", values.concepts_in_progress ?? 0],
        ["Active plans", values.active_roadmaps ?? 0],
        ["Completed plans", values.completed_roadmaps ?? 0],
        ["Skills with evidence", (profile.skills || []).length],
        ["Interview sessions", (profile.interviews || []).length],
      ];
      for (const [label, value] of cards) {
        const item = document.createElement("div");
        item.className = "student-profile-stat";
        const number = document.createElement("strong");
        number.textContent = String(value);
        const caption = document.createElement("span");
        caption.textContent = label;
        item.append(number, caption);
        stats.append(item);
      }
      if (skillAnalysis) {
        const scoredSkills = (profile.skills || []).map(skill => {
          const quizCount = Number(skill.quiz_attempts) || 0;
          const interviewCount = Number(skill.interview_evaluations) || 0;
          const count = quizCount + interviewCount;
          const weighted = (Number(skill.quiz_average_score || 0) * quizCount) + (Number(skill.interview_average_score || 0) * interviewCount);
          return { ...skill, count, average: count ? weighted / count : null, quizCount, interviewCount };
        }).sort((a, b) => (a.average ?? -1) - (b.average ?? -1));
        const heading = document.createElement("h3");
        heading.textContent = "Performance by skill";
        const guidance = document.createElement("p");
        guidance.className = "student-profile-analysis-note";
        guidance.textContent = "Guide: scores are out of 10. A strength is 8 or higher and an improvement area is below 6, each based on at least 2 scored results. One result is shown as an early signal, not a conclusion. Practice submissions without a score are not treated as proof of mastery.";
        skillAnalysis.append(heading, guidance);
        const groups = [
          { name: "Areas to improve", className: "needs-practice", test: item => item.count >= 2 && item.average < 6 },
          { name: "Building evidence", className: "building", test: item => item.count < 2 },
          { name: "Developing", className: "developing", test: item => item.count >= 2 && item.average >= 6 && item.average < 8 },
          { name: "Strengths", className: "strength", test: item => item.count >= 2 && item.average >= 8 },
        ];
        if (!scoredSkills.length) {
          const empty = document.createElement("p");
          empty.className = "student-profile-empty";
          empty.textContent = "No scored quiz or interview results yet. Complete a roadmap quiz or an evaluated interview answer to build a skill analysis.";
          skillAnalysis.append(empty);
        }
        for (const group of groups) {
          const members = scoredSkills.filter(group.test);
          if (!members.length) continue;
          const section = document.createElement("section");
          section.className = `student-profile-skill-group ${group.className}`;
          const title = document.createElement("h4");
          title.textContent = group.name;
          const list = document.createElement("div");
          list.className = "student-profile-skill-list";
          for (const skill of members) {
            const card = document.createElement("article");
            card.className = "student-profile-skill-card";
            const top = document.createElement("div");
            top.className = "student-profile-skill-top";
            const name = document.createElement("strong");
            name.textContent = skill.skill;
            const score = document.createElement("span");
            score.textContent = skill.average == null ? "Not scored" : `${skill.average.toFixed(1)} / 10`;
            top.append(name, score);
            card.append(top);
            if (skill.average != null) {
              const meter = document.createElement("div");
              meter.className = "student-profile-skill-meter";
              meter.setAttribute("role", "meter");
              meter.setAttribute("aria-label", `${skill.skill} average score`);
              meter.setAttribute("aria-valuemin", "0");
              meter.setAttribute("aria-valuemax", "10");
              meter.setAttribute("aria-valuenow", skill.average.toFixed(1));
              const fill = document.createElement("span");
              fill.style.width = `${Math.max(0, Math.min(100, skill.average * 10))}%`;
              meter.append(fill);
              card.append(meter);
            }
            const source = document.createElement("small");
            source.textContent = `${skill.count} scored result${skill.count === 1 ? "" : "s"}: ${skill.quizCount} quiz, ${skill.interviewCount} interview`;
            card.append(source);
            list.append(card);
          }
          section.append(title, list);
          skillAnalysis.append(section);
        }
      }
      const next = profile.next_action || {};
      const action = document.createElement("article");
      action.className = "student-profile-next";
      const heading = document.createElement("strong");
      heading.textContent = next.title || "Keep learning";
      const reason = document.createElement("p");
      reason.textContent = next.reason || "Save a practice attempt to get a recommendation.";
      const basis = document.createElement("small");
      basis.textContent = `Based on: ${next.basis || "available evidence"}`;
      action.append(heading, reason, basis);
      analysis.append(action);

      renderConceptEvidence(analysis, profile.concept_evidence || []);

      renderReviewQueue(analysis, profile.reviews_due || []);

      const upcomingReviews = profile.reviews_upcoming || [];
      if (upcomingReviews.length) {
        const upcomingHeading = document.createElement("h4");
        upcomingHeading.textContent = "Scheduled next";
        analysis.append(upcomingHeading);
        const upcomingList = document.createElement("div");
        upcomingList.className = "student-profile-reviews";
        for (const review of upcomingReviews) {
          const row = document.createElement("article");
          row.className = "student-profile-review";
          const copy = document.createElement("div");
          const title = document.createElement("strong");
          title.textContent = review.title;
          const due = document.createElement("small");
          due.textContent = `Scheduled ${String(review.due_at || "").slice(0, 10)}`;
          copy.append(title, due);
          const button = document.createElement("button");
          button.type = "button";
          button.className = "btn btn-secondary";
          button.textContent = "Review now";
          button.onclick = () => {
            hideProfile();
            prepareConceptReview(review);
          };
          row.append(copy, button);
          upcomingList.append(row);
        }
        analysis.append(upcomingList);
      }

      const activity = [...(profile.activity || [])].reverse();
      if (activity.length) {
        const title = document.createElement("h4");
        title.textContent = "Learning activity · evidence items saved per day";
        analysis.append(title);
        const chart = document.createElement("div");
        chart.className = "student-profile-chart";
        const max = Math.max(1, ...activity.map(item => Number(item.items) || 0));
        for (const day of activity) {
          const bar = document.createElement("div");
          bar.className = "student-profile-bar";
          bar.title = `${day.day}: ${day.items} evidence items`;
          const fill = document.createElement("span");
          fill.style.height = `${Math.max(8, (Number(day.items) / max) * 100)}%`;
          fill.setAttribute("aria-label", `${day.items} evidence items on ${day.day}`);
          const label = document.createElement("small");
          label.textContent = String(day.day || "").slice(5);
          bar.append(fill, label);
          chart.append(bar);
        }
        analysis.append(chart);
      }

      const checks = profile.learning_checks || [];
      const checksHeading = document.createElement("h4");
      checksHeading.textContent = "Practice and quiz history · first attempts and retries";
      analysis.append(checksHeading);
      if (!checks.length) {
        const empty = document.createElement("p");
        empty.className = "student-profile-empty";
        empty.textContent = "Saved quiz and roadmap practice checks will appear here. A blank score means the attempt was not graded.";
        analysis.append(empty);
      } else {
        const history = document.createElement("div");
        history.className = "student-profile-checks";
        for (const check of checks) {
          const row = document.createElement("article");
          row.className = "student-profile-check";
          const copy = document.createElement("div");
          const title = document.createElement("strong");
          title.textContent = check.topic;
          const meta = document.createElement("small");
          const attempt = Number(check.attempt_number) || 1;
          meta.textContent = `${check.evidence_type} · ${attempt === 1 ? "first attempt" : `retry ${attempt - 1}`} · ${String(check.created_at || "").slice(0, 10)}`;
          copy.append(title, meta);
          const result = document.createElement("span");
          result.textContent = check.score == null
            ? String(check.result_status || "not scored").replaceAll("_", " ")
            : `${check.score}/10 · ${String(check.result_status || "recorded").replaceAll("_", " ")}`;
          row.append(copy, result);
          history.append(row);
        }
        analysis.append(history);
      }
    };

    const refreshProfile = async () => {
      const [profile, due, goalData] = await Promise.all([
        Api.getStudentProfile(),
        Api.getDueConceptReviews().catch(() => ({ reviews: [] })),
        Api.getStudentGoals().then(data => ({ data, error: "" })).catch(error => ({ data: { goals: [] }, error: error.message || "Could not load your goals." })),
      ]);
      render(profile, due.reviews || [], goalData.data.goals || [], goalData.error);
    };
    const mutateGoal = async (goalId, fields) => {
      try { await Api.updateStudentGoal(goalId, fields); await refreshProfile(); }
      catch (error) { summary.textContent = error.message || "Could not update this goal."; }
    };

    goalForm?.addEventListener("submit", async event => {
      event.preventDefault();
      const title = goalTitle.value.trim();
      if (!title) return;
      const save = goalForm.querySelector('button[type="submit"]');
      save.disabled = true;
      try {
        await Api.createStudentGoal({ title, targetDate: goalDate.value || null });
        goalForm.reset();
        await refreshProfile();
        summary.textContent = "Goal saved. Update or pause it whenever your plans change.";
      } catch (error) { summary.textContent = error.message || "Could not save this goal."; }
      finally { save.disabled = false; }
    });

    let lastProfileTrigger = openBtns[0];
    const openProfile = async trigger => {
      lastProfileTrigger = trigger;
      if (!currentMode) activateWorkspace("study");
      if (mainLayout) mainLayout.style.display = "none";
      progressPage.style.display = "flex";
      summary.textContent = "Loading your profile…";
      try {
        await refreshProfile();
      }
      catch (error) { summary.textContent = error.message || "Could not load your profile."; }
      closeBtn.focus();
    };
    for (const button of openBtns) button.onclick = () => openProfile(button);
    closeBtn.onclick = () => {
      hideProfile();
      const workspaceTrigger = document.getElementById("topbar-profile-btn");
      (workspaceTrigger || lastProfileTrigger)?.focus();
    };
    progressPage.addEventListener("keydown", event => { if (event.key === "Escape") closeBtn.click(); });
    consent.onchange = async () => {
      consent.disabled = true;
      try {
        await Api.setStudentProfileConsent(consent.checked);
        await refreshProfile();
      } catch (error) {
        consent.checked = !consent.checked;
        summary.textContent = error.message || "Could not update your preference.";
      } finally { consent.disabled = false; }
    };
    exportBtn.onclick = async () => {
      exportBtn.disabled = true;
      try {
        const blob = await Api.downloadPersonalData();
        const url = URL.createObjectURL(blob);
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = "zora-personal-data.json";
        document.body.append(anchor);
        anchor.click();
        anchor.remove();
        URL.revokeObjectURL(url);
      } catch (error) {
        summary.textContent = error.message || "Could not export your data.";
      } finally { exportBtn.disabled = false; }
    };
    clearEvidenceBtn.onclick = async () => {
      const confirmed = window.confirm(
        "Clear saved quiz and practice answers, concept recall attempts, and interview score evaluations? This also turns your evidence profile off. Lesson chats and career plans will remain. Export your data first if you want a copy."
      );
      if (!confirmed) return;
      clearEvidenceBtn.disabled = true;
      try {
        const result = await Api.clearStudentEvidence();
        await refreshProfile();
        summary.textContent = `Assessment evidence cleared. ${Object.values(result.deleted || {}).reduce((sum, value) => sum + (Number(value) || 0), 0)} records removed. Lessons and plans remain.`;
      } catch (error) {
        summary.textContent = error.message || "Could not clear your assessment evidence.";
      } finally { clearEvidenceBtn.disabled = false; }
    };
  }

  function _wireHomeLearningNext(isAuthed) {
    const title = document.getElementById("home-learning-title");
    const reason = document.getElementById("home-learning-reason");
    const action = document.getElementById("home-learning-action");
    if (!title || !reason || !action) return;

    const latestStudyChat = () => {
      const chatId = Store.getLatestChatForMode("study");
      const chat = chatId ? Store.getChat(chatId) : null;
      return chat?.messages?.length ? { id: chatId, chat } : null;
    };
    const continueStudy = () => activateWorkspace("study");

    const setResumeState = (chat, dueCount = 0) => {
      title.textContent = dueCount
        ? `${dueCount} recall ${dueCount === 1 ? "review" : "reviews"} due`
        : `Continue: ${chat.title || "your last lesson"}`;
      reason.textContent = dueCount
        ? "A short memory check is due. Review it before starting another topic."
        : "Pick up the latest saved Study conversation where you left off.";
      action.textContent = dueCount ? "Start a review" : "Continue lesson";
      action.disabled = false;
      action.onclick = continueStudy;
    };

    const localLesson = latestStudyChat();
    if (localLesson) setResumeState(localLesson.chat);
    else {
      title.textContent = "Start with one lesson";
      reason.textContent = "Ask about a topic or attach course material. Zora will explain it, show a visual, and check what you can recall.";
      action.textContent = "Start learning";
      action.disabled = false;
      action.onclick = continueStudy;
    }

    if (!isAuthed) return;
    Api.getDueConceptReviews().then(result => {
      const reviews = result.reviews || [];
      if (!reviews.length) return;
      title.textContent = `${reviews.length} recall ${reviews.length === 1 ? "review" : "reviews"} due`;
      reason.textContent = "A short memory check is due. Start with your earliest scheduled review.";
      action.textContent = "Review now";
      action.disabled = false;
      action.onclick = () => prepareConceptReview(reviews[0]);
    }).catch(() => {
      // Keep the locally available resume action when the review service is unavailable.
    });
  }

  function prepareConceptReview(review) {
    if (currentMode !== "study") activateWorkspace("study");
    if (review.chat_id && Store.getChat(review.chat_id)?.mode === "study") {
      _selectChat(review.chat_id);
    }
    currentTask = "notes";
    setTask("notes");
    const composer = document.getElementById("user-input");
    composer.value = `Quiz me from memory on ${review.title} (${review.topic}). Ask one short question and wait for my answer before explaining.`;
    composer.dispatchEvent(new Event("input", { bubbles: true }));
    composer.focus();
    UI.showToast("Review prompt ready. Send it when you’re ready to recall.", "info");
  }

  // ── Bootstrap ──────────────────────────────────────────────
  async function init() {
    const mobileSidebarQuery = window.matchMedia("(max-width: 900px)");
    if (mobileSidebarQuery.matches) {
      sidebar.classList.add("collapsed");
    }
    const closeSidebarOnMobile = event => {
      sidebar.classList.toggle("collapsed", event.matches);
    };
    if (mobileSidebarQuery.addEventListener) {
      mobileSidebarQuery.addEventListener("change", closeSidebarOnMobile);
    } else {
      mobileSidebarQuery.addListener(closeSidebarOnMobile);
    }
    // Initialize authentication and verify credentials
    Auth.init();
    const isAuthed = await Auth.checkAuth();

    _updateApiKeyStatusUI();
    _wireApiKeyModal();
    _wireStudentProfile();
    _wireHomeLearningNext(isAuthed);
    if (isAuthed) _refreshSharedQuota();
    // Ensure a clean history baseline (no #hash from old visits)
    if (location.hash === "") {
      history.replaceState({ isai: false }, "", location.pathname + location.search);
    }

    // Gateway buttons
    document.getElementById("choose-study").onclick     = () => activateWorkspace("study");
    document.getElementById("choose-career").onclick    = () => activateWorkspace("career");
    document.getElementById("choose-interview").onclick = () => activateWorkspace("interview");

    // Topbar
    document.getElementById("sidebar-toggle").onclick = () => sidebar.classList.toggle("collapsed");
    document.getElementById("switch-btn").onclick     = () => {
      history.back(); // triggers popstate → deactivateToHub
    };
    const weeklyBtn = document.getElementById("weekly-interview-btn");
    if (weeklyBtn) {
      weeklyBtn.onclick = () => {
        if (!currentCareerDay) return;
        safeSet("weekly_interview_career_day", currentCareerDay);
        activateWorkspace("interview");

        // Prefill config inputs
        const ccRole = document.getElementById("cc-role")?.value.trim() || "Python Developer";
        const icRole = document.getElementById("ic-role");
        const icCompany = document.getElementById("ic-company");
        const icDomain = document.getElementById("ic-domain");
        const icRound = document.getElementById("ic-round");
        const icJd = document.getElementById("ic-jd");

        if (icRole) icRole.value = ccRole;
        if (icCompany) icCompany.value = "Weekly Evaluation (Career Accelerator)";
        if (icDomain) icDomain.value = "it";
        if (icRound) icRound.value = "tech";
        if (icJd) icJd.value = "Mandatory Weekly Assessment to evaluate candidate learning progress.";

        const bar = document.getElementById("interview-config-bar");
        if (bar) bar.classList.remove("collapsed");
      };
    }
    document.getElementById("notif-btn").onclick      = _openNotifPanel;
    document.getElementById("np-close").onclick       = () => notifPanel.classList.remove("open");
    document.getElementById("np-clear").onclick       = () => {
      _localNotifs = [];
      UI.renderNotifications([]);
      Api.markNotificationsRead(Store.currentId).catch(() => {});
    };

    // Sidebar
    document.getElementById("new-chat-btn").onclick = _newChat;
    const generateRoadmapBtn = document.getElementById("cc-generate-btn");
    if (generateRoadmapBtn) {
      generateRoadmapBtn.onclick = async () => {
        if (currentMode !== "career") return;
        const chatId = Store.currentId;
        const careerConfig = _getCareerConfig();
        generateRoadmapBtn.disabled = true;
        const originalLabel = generateRoadmapBtn.textContent;
        generateRoadmapBtn.textContent = "Generating...";
        try {
          if (Store.getRoadmapId(chatId)) {
            UI.showToast("This session already has a roadmap. Start a new session to choose different settings.", "info");
          } else {
            await syncEnrichedRoadmap(chatId, careerConfig);
          }
        } catch (error) {
          UI.showToast(error.message || "Could not generate the roadmap.", "error");
        } finally {
          if (Store.getRoadmapId(chatId)) {
            generateRoadmapBtn.disabled = true;
            generateRoadmapBtn.textContent = "Roadmap ready";
          } else {
            generateRoadmapBtn.disabled = false;
            generateRoadmapBtn.textContent = originalLabel;
          }
        }
      };
    }

    // Secondary academic writing actions
    document.querySelectorAll(".study-tool-button").forEach(button => {
      button.onclick = () => setTask(button.dataset.task);
    });
    document.getElementById("study-notes-return").onclick = () => setTask("notes");
    setTask(currentTask);

    // Send button — route to interview handler when in interview mode
    document.getElementById("send-btn").onclick = () => {
      if (currentMode === "interview") Interview.send();
      else Chat.send(() => currentMode, () => currentTask, _getCareerConfig);
    };

    // Keyboard
    Chat.bindKeyboard(() => currentMode, () => currentTask, _getCareerConfig);
    const userInputEl = document.getElementById("user-input");
    if (userInputEl) {
      userInputEl.addEventListener("keydown", e => {
        if (currentMode === "interview" && e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          Interview.send();
        }
      });
    }

    // Attach + file
    _bindAttachButton();
    _bindFileInput();

    // Interview buttons
    const icStartBtn  = document.getElementById("ic-start-btn");
    const icMinimizeBtn = document.getElementById("ic-minimize-btn");
    const icResetBtn  = document.getElementById("ic-reset-btn");
    const icExpandBtn = document.getElementById("ic-expand-btn");
    const ideToggleBtn = document.getElementById("ide-toggle-btn");
    const iwSendBtn   = document.getElementById("iw-send-btn");
    const iwAnswerEl  = document.getElementById("iw-answer-input");
    const iwDashboardNew = document.getElementById("iw-dashboard-new");

    if (icStartBtn)  icStartBtn.onclick  = () => Interview.start();
    if (icMinimizeBtn) icMinimizeBtn.onclick = () => {
      const bar = document.getElementById("interview-config-bar");
      if (bar) bar.classList.add("collapsed");
    };
    if (icResetBtn)  icResetBtn.onclick  = () => Interview.resetAndRestart();
    if (icExpandBtn) icExpandBtn.onclick = () => {
      const bar = document.getElementById("interview-config-bar");
      if (bar) bar.classList.remove("collapsed");
    };
    if (ideToggleBtn) {
      ideToggleBtn.onclick = () => {
        const ide = document.getElementById("ide-panel");
        if (ide) {
          const isHidden = ide.style.display === "none";
          ide.style.display = isHidden ? "flex" : "none";
          ideToggleBtn.classList.toggle("active", isHidden);
        }
      };
    }
    if (iwSendBtn) iwSendBtn.onclick = () => Interview.send();
    if (iwDashboardNew) iwDashboardNew.onclick = () => startNewInterviewSession();
    if (iwAnswerEl) iwAnswerEl.addEventListener("keydown", e => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); Interview.send(); }
    });

    // Wire resume upload zone and IDE editor
    Interview.initUploadZone();
    Interview.initIDE();
    Interview.initVoiceToggle();
    Interview.initMicButton();
    Interview.initCameraButton();

    // Restore workspace from session storage (page refresh)
    if (isAuthed) {
      const saved = safeGet(CONFIG.STORAGE_KEY);
      if (saved === "study" || saved === "career" || saved === "interview") {
        // Don't push a new history entry — we're restoring an existing state
        activateWorkspace(saved, false);
      }
    }
  }


  // ── Weekend interview banner ──────────────────────────────
  function handleWeekendInterview(weekendData) {
    if (!weekendData) { UI.showWeekendBanner(null); return; }
    UI.showWeekendBanner(weekendData);
    _addLocalNotif(
      "reminder",
      "Weekend mock interview ready",
      weekendData.topics?.slice(0, 3).join(", ") || "Your week's topics are ready for review."
    );
  }

  return { init, handleTrackerUpdate, handleWeekendInterview, syncEnrichedRoadmap, startNewInterviewSession, prepareConceptReview, addNotif: _addLocalNotif };
})();

// Kick off once DOM is ready
document.addEventListener("DOMContentLoaded", App.init);
