// frontend/scripts/app.js
// Application controller — wires everything together.

const App = (() => {
  // ── State ─────────────────────────────────────────────────
  let currentMode = null;   // 'study' | 'career'
  let currentTask = "notes";
  let _localNotifs = [];    // client-side notification queue
  let currentCareerDay = null;
  let _sharedQuota = null;
  const studyTaskPlaceholders = {
    notes: "Ask about a topic or attach your syllabus or notes…",
    assignment: "Describe the assignment or paste its brief…",
    research: "Describe your topic, sources, or draft…",
    report: "Describe the report or share its brief…",
    explainer: "What would you like explained?",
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
      if (wrap && session.concepts?.length) UI.renderConceptViewer(session.concepts, wrap);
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
      const resources = day.resources || [];
      const hasProgress = resources.some(resource =>
        ["completed", "in_progress"].includes(resource.progress?.status)
      );
      return { day: day.day_number, status: hasProgress ? "in_progress" : "pending" };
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
      if (!activeRoadmapId) {
        UI.showToast("Generate a roadmap before opening day resources.", "info");
        return;
      }
      const dayData = await Api.getRoadmapDay(activeRoadmapId, dayObj.day);
      if (dayData) {
        UI.openRoadmapDayModal(dayData, async (resId, status) => {
          await Api.updateRoadmapProgress(activeRoadmapId, {
            resourceId: resId,
            roadmapDayId: dayData.id,
            status,
          });
          const roadmap = await Api.getRoadmap(activeRoadmapId);
          if (!roadmap) throw new Error("Roadmap could not be refreshed after saving progress.");
          if (Store.currentId === activeChatId && currentMode === "career") {
            _applyEnrichedRoadmap(roadmap);
          }
          return roadmap.days.find(day => day.day_number === dayObj.day) || null;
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
    document.querySelectorAll(".task-pill").forEach(p => {
      const active = p.dataset.task === currentTask;
      p.classList.toggle("active", active);
      p.setAttribute("aria-pressed", String(active));
    });
    const modeWrap = document.getElementById("mode-select-wrap");

    if (modeWrap) modeWrap.hidden = currentTask !== "notes";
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

    // Task pills
    document.querySelectorAll(".task-pill").forEach(p => {
      p.onclick = () => setTask(p.dataset.task);
    });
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

    return { init, handleTrackerUpdate, handleWeekendInterview, syncEnrichedRoadmap, addNotif: _addLocalNotif };
})();

// Kick off once DOM is ready
document.addEventListener("DOMContentLoaded", App.init);
