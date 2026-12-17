// frontend/scripts/ui.js
// Pure DOM rendering — no API calls, no state mutations.

const UI = (() => {
  // Elements
  const messagesWrap  = document.getElementById("messages-wrap");
  const chatListEl    = document.getElementById("chat-list");
  const trackerGrid   = document.getElementById("tracker-grid");
  const statDone      = document.getElementById("stat-done");
  const statFail      = document.getElementById("stat-fail");
  const statPend      = document.getElementById("stat-pend");
  const streakEl      = document.getElementById("tp-streak");
  const notifList     = document.getElementById("notif-list");
  const npEmpty       = document.getElementById("np-empty");
  const notifDot      = document.getElementById("notif-dot");
  const fileBadge     = document.getElementById("file-badge");
  const fileNameEl    = document.getElementById("file-name");
  const envBadge      = document.getElementById("env-badge");
  const toastContainer = document.getElementById("toast-container");

  // ── Markdown rendering ─────────────────────────────────────
  // AI output (and anything a user uploads that the AI repeats) is UNTRUSTED.
  // marked does not sanitise, so its HTML must pass through DOMPurify before
  // it touches innerHTML, otherwise "<img src=x onerror=...>" in a PDF can run
  // script and steal the login token / Groq key from localStorage.
  // Fail closed: if either library failed to load, show escaped plain text.
  let _purifyHooked = false;
  function _escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function _safeExternalHttpUrl(value) {
    try {
      const url = new URL(String(value || ""), window.location.href);
      if (!["http:", "https:"].includes(url.protocol) || url.username || url.password) return "";
      return url.href;
    } catch {
      return "";
    }
  }

  function _renderMarkdown(content) {
    if (!content) return "";
    const ready = window.marked && typeof marked.parse === "function"
               && window.DOMPurify && typeof DOMPurify.sanitize === "function";
    if (!ready) return _escapeHtml(content).replace(/\n/g, "<br>");

    if (!_purifyHooked) {
      // Links from AI text open in a new tab without access to this page.
      DOMPurify.addHook("afterSanitizeAttributes", node => {
        if (node.tagName === "A") {
          node.setAttribute("target", "_blank");
          node.setAttribute("rel", "noopener noreferrer");
        }
      });
      _purifyHooked = true;
    }
    return DOMPurify.sanitize(marked.parse(content), {
      FORBID_TAGS: ["style", "form", "input", "button", "textarea", "select", "svg", "math"],
      FORBID_ATTR: ["style"],
    });
  }

  // ── Skeleton loader ────────────────────────────────────────
  function _buildSkeleton() {
    return `
      <div class="skeleton-wrap">
        <div class="skeleton-line" style="width:85%"></div>
        <div class="skeleton-line" style="width:65%"></div>
        <div class="skeleton-line" style="width:75%"></div>
        <div class="skeleton-line" style="width:50%"></div>
      </div>`;
  }

  // ── Copy to clipboard ──────────────────────────────────────
  function _copyText(text, btn) {
    navigator.clipboard.writeText(text).then(() => {
      btn.textContent = "Copied";
      btn.classList.add("copied");
      setTimeout(() => { btn.textContent = "Copy"; btn.classList.remove("copied"); }, 1800);
    }).catch(() => showToast("Copy failed.", "warning"));
  }

  // ── Messages ───────────────────────────────────────────────
  function renderMessages(messages, mode, skipScroll = false) {
    messagesWrap.innerHTML = "";

    if (!messages || messages.length === 0) {
      messagesWrap.appendChild(mode === "career" ? _buildEmptyState() : _buildStudyEmptyState());
      return;
    }

    messages.forEach((m, idx) => {
      const wrap = document.createElement("div");
      wrap.className = `msg ${m.role}`;
      // Stagger fade-in
      wrap.style.animationDelay = `${Math.min(idx * 0.04, 0.4)}s`;

      const bubble = document.createElement("div");
      bubble.className = "bubble";

      if (m.content === "__loading__") {
        bubble.innerHTML = _buildSkeleton();
      } else {
        const scoreCard = _buildScoreCard(m.content || "");
        if (scoreCard) {
          bubble.appendChild(scoreCard);
          // Remove STATUS/SCORE lines from markdown body
          const cleaned = (m.content || "")
            .replace(/^STATUS:\s*(PASS|FAIL)\s*\n?/im, "")
            .replace(/^SCORE:\s*\d+\s*\/\s*10\s*\n?/im, "")
            .trim();
          bubble.innerHTML += _renderMarkdown(cleaned);
        } else {
          bubble.innerHTML = _renderMarkdown(m.content || "");
        }

        // Copy button for assistant messages
        if (m.role === "assistant") {
          const copyBtn = document.createElement("button");
          copyBtn.className = "copy-btn";
          copyBtn.title     = "Copy response";
          copyBtn.textContent = "Copy";
          copyBtn.onclick   = () => _copyText(m.content, copyBtn);
          bubble.appendChild(copyBtn);
        }
      }

      wrap.appendChild(bubble);
      messagesWrap.appendChild(wrap);
    });

    if (!skipScroll) messagesWrap.scrollTop = messagesWrap.scrollHeight;
  }

  function _buildStudyEmptyState() {
    const d = document.createElement("section");
    d.className = "study-empty-state";
    d.setAttribute("aria-labelledby", "study-empty-title");
    d.innerHTML = `
      <div class="study-empty-copy">
        <p class="study-empty-kicker">YOUR LEARNING SPACE</p>
        <h1 id="study-empty-title">Understand it. See it. Use it.</h1>
        <p class="study-empty-description">Ask a question and get clear notes, a visual explanation, and a short practice check in one lesson.</p>
        <div class="study-prompt-list" aria-label="Example questions">
          <button type="button" class="study-prompt" data-prompt="Explain Python loops with a visual example and a short practice question."><span>01</span><span>Explain a concept with a visual example</span><span aria-hidden="true">↗</span></button>
          <button type="button" class="study-prompt" data-prompt="Help me understand photosynthesis step by step, then check my understanding."><span>02</span><span>Learn a topic and check my understanding</span><span aria-hidden="true">↗</span></button>
          <button type="button" class="study-prompt" data-prompt="Turn my notes on database normalization into clear study notes and a concept map."><span>03</span><span>Turn my notes into a concept map</span><span aria-hidden="true">↗</span></button>
        </div>
      </div>
      <div class="study-preview" aria-label="A lesson combines explanation, visual learning, and practice">
        <div class="study-preview-top"><span>LESSON PREVIEW</span><span class="study-preview-live"><i></i> READY WHEN YOU ARE</span></div>
        <div class="study-preview-title">One idea, three ways to learn</div>
        <div class="study-preview-visual" aria-hidden="true">
          <div class="study-node study-node-a">Concept</div><span class="study-link study-link-a"></span>
          <div class="study-node study-node-b">Example</div><span class="study-link study-link-b"></span>
          <div class="study-node study-node-c">You try</div>
        </div>
        <div class="study-preview-footer"><span>01&nbsp; Explain</span><span>02&nbsp; Visualize</span><span>03&nbsp; Practice</span></div>
      </div>`;
    d.querySelectorAll(".study-prompt").forEach(button => {
      button.addEventListener("click", () => {
        const input = document.getElementById("user-input");
        if (!input) return;
        input.value = button.dataset.prompt || "";
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.focus();
      });
    });
    return d;
  }

  function _buildEmptyState() {
    const d = document.createElement("div");
    d.className = "empty-state";
    d.innerHTML = `
      <div class="empty-eyebrow">CAREER ROADMAP</div>
      <div class="empty-title">Build a roadmap around your goal</div>
      <div class="empty-sub">Choose a target role and study schedule above, then generate a roadmap with focused learning days, resources, and practice tasks.</div>
    `;
    return d;
  }

  // ── Sidebar ────────────────────────────────────────────────
  function renderSidebar(chats, currentId, onSelect, onDownload, onDelete) {
    chatListEl.innerHTML = "";

    const ids = Object.keys(chats).reverse();
    if (ids.length === 0) {
      const empty = document.createElement("div");
      empty.className = "sidebar-empty";
      empty.textContent = "No sessions yet";
      chatListEl.appendChild(empty);
      return;
    }

    ids.forEach(id => {
      const chat = chats[id];
      const item = document.createElement("div");
      item.className = `chat-item${id === currentId ? " active" : ""}`;
      item.onclick = e => { if (!e.target.closest(".ci-btn")) onSelect(id); };

      const title = document.createElement("div");
      title.className = "chat-item-title";
      title.textContent = chat.title;
      title.title = chat.title;

      const actions = document.createElement("div");
      actions.className = "chat-item-actions";

      const dlBtn = document.createElement("button");
      dlBtn.className = "ci-btn"; dlBtn.textContent = "Download"; dlBtn.title = "Download transcript";
      dlBtn.onclick = e => { e.stopPropagation(); onDownload(id); };

      const delBtn = document.createElement("button");
      delBtn.className = "ci-btn ci-del"; delBtn.textContent = "Delete"; delBtn.title = "Delete session";
      delBtn.onclick = e => { e.stopPropagation(); onDelete(id); };

      actions.append(dlBtn, delBtn);
      item.append(title, actions);
      chatListEl.appendChild(item);
    });
  }

  // ── Tracker ────────────────────────────────────────────────
  function renderTracker(tracker, currentDay, onDayClick) {
    trackerGrid.innerHTML = "";
    let done = 0, fail = 0, pend = 0;

    (tracker || []).forEach(d => {
      const box = document.createElement("div");
      const isCurrent = d.day === currentDay && d.status === "pending";
      box.className = `day-box ${isCurrent ? "current" : (d.status || "pending")}`;
      box.textContent = `D${d.day}`;
      box.title = `Day ${d.day} — ${d.status || "pending"}`;
      if (onDayClick) box.onclick = () => onDayClick(d);
      trackerGrid.appendChild(box);

      if (d.status === "completed") done++;
      else if (d.status === "failed") fail++;
      else pend++;
    });

    if (statDone) statDone.textContent = done;
    if (statFail) statFail.textContent = fail;
    if (statPend) statPend.textContent = pend;
  }

  function renderRoadmapDays(roadmap, tracker, onDayClick) {
    messagesWrap.querySelector(".empty-state")?.remove();
    messagesWrap.querySelector(".career-day-list")?.remove();
    const section = document.createElement("section");
    section.className = "career-day-list";
    const heading = document.createElement("div");
    heading.className = "career-day-list-heading";
    const title = document.createElement("h3");
    title.textContent = `${roadmap.role || "Career"} roadmap`;
    const summary = document.createElement("p");
    const dayCount = roadmap.total_days || roadmap.days?.length || 0;
    summary.textContent = CONFIG.MOCK_MODE || roadmap.demo === true
      ? `Sample plan · ${dayCount} learning days. Select a day to explore its resources and practice task.`
      : `${dayCount} learning days · Select a day for its resources and practice task.`;
    heading.append(title, summary);

    const days = roadmap.days || [];
    const statusByDay = new Map((tracker || []).map(day => [day.day, day.status]));
    const list = document.createElement("div");
    list.className = "career-day-list-items";
    const renderDay = day => {
      const status = statusByDay.get(day.day_number) || "pending";
      const button = document.createElement("button");
      button.type = "button";
      button.className = `career-day-card ${status}`;
      button.setAttribute("aria-label", `Open day ${day.day_number}: ${day.topic}; ${status.replace("_", " ")}`);

      const dayLabel = document.createElement("span");
      dayLabel.className = "career-day-number";
      dayLabel.textContent = `Day ${day.day_number}`;
      const topic = document.createElement("strong");
      topic.className = "career-day-topic";
      topic.textContent = day.topic || "Learning topic";
      const details = document.createElement("span");
      details.className = "career-day-details";
      details.textContent = `${day.estimated_minutes || 90} min · ${(day.resources || []).length} resources · ${status.replace("_", " ")}`;

      button.append(dayLabel, topic, details);
      if (day.objective) {
        const objective = document.createElement("span");
        objective.className = "career-day-objective";
        objective.textContent = day.objective;
        button.appendChild(objective);
      }
      button.onclick = () => onDayClick?.({ day: day.day_number, status });
      list.appendChild(button);
    };

    const initiallyVisible = days.slice(0, 7);
    initiallyVisible.forEach(renderDay);
    section.append(heading, list);

    if (days.length > initiallyVisible.length) {
      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "career-day-list-toggle";
      toggle.textContent = `Show all ${days.length} days`;
      toggle.onclick = () => {
        const expanded = toggle.dataset.expanded === "true";
        if (expanded) {
          list.replaceChildren();
          initiallyVisible.forEach(renderDay);
          toggle.dataset.expanded = "false";
          toggle.textContent = `Show all ${days.length} days`;
        } else {
          days.slice(initiallyVisible.length).forEach(renderDay);
          toggle.dataset.expanded = "true";
          toggle.textContent = "Show fewer days";
        }
      };
      section.appendChild(toggle);
    }

    messagesWrap.appendChild(section);
  }

  function renderStreak(streak) {
    if (streakEl) {
      streakEl.textContent = streak > 0 ? `${streak}-day learning streak` : "";
      streakEl.style.display = streak > 0 ? "block" : "none";
    }
  }

  // ── Notifications ──────────────────────────────────────────
  function renderNotifications(notifications) {
    notifList.innerHTML = "";

    if (!notifications || notifications.length === 0) {
      if (npEmpty) npEmpty.style.display = "flex";
      return;
    }
    if (npEmpty) npEmpty.style.display = "none";

    const KNOWN_TYPES = new Set(["info", "success", "warning", "error"]);
    const addDiv = (parent, cls, text) => {
      const el = document.createElement("div");
      el.className = cls;
      el.textContent = text;          // textContent: never interpreted as HTML
      parent.appendChild(el);
    };
    notifications.forEach(n => {
      const item = document.createElement("div");
      item.className = `notif-item ${KNOWN_TYPES.has(n.type) ? n.type : "info"}`;
      const time = n.created_at
        ? (typeof n.created_at === "string" && n.created_at.includes(":")
            ? n.created_at   // already formatted HH:MM
            : new Date(n.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }))
        : "";
      // Titles/bodies include user-typed text (role, company), so they are text, not HTML.
      addDiv(item, "ni-title", n.title || "");
      addDiv(item, "ni-body", n.body || "");
      if (time) addDiv(item, "ni-time", time);
      notifList.appendChild(item);
    });
  }

  function setNotifDot(active) {
    if (notifDot) notifDot.classList.toggle("active", active);
  }

  // ── Toast notifications ────────────────────────────────────
  function showToast(message, type = "info") {
    if (!toastContainer) return;
    const toast = document.createElement("div");
    toast.className = `toast toast-${type}`;
    toast.setAttribute("role", type === "error" ? "alert" : "status");
    const msgEl = document.createElement("span");
    msgEl.className = "toast-msg";
    msgEl.textContent = message;       // server error text must never become HTML
    toast.append(msgEl);

    toastContainer.appendChild(toast);
    // Trigger animation
    requestAnimationFrame(() => toast.classList.add("toast-show"));

    setTimeout(() => {
      toast.classList.remove("toast-show");
      toast.classList.add("toast-hide");
      setTimeout(() => toast.remove(), 350);
    }, 3500);
  }

  // ── Env badge ──────────────────────────────────────────────
  function setEnvBadge(mode) {
    if (!envBadge) return;
    const demoSuffix = CONFIG.MOCK_MODE ? " (Demo)" : "";
    if (mode === "career") {
      envBadge.textContent = "Career roadmap" + demoSuffix;
      envBadge.className = "env-badge career";
    } else if (mode === "interview") {
      envBadge.textContent = "Interview practice" + demoSuffix;
      envBadge.className = "env-badge interview";
    } else {
      envBadge.textContent = "Study & research" + demoSuffix;
      envBadge.className = "env-badge study";
    }
  }

  // ── File badge ─────────────────────────────────────────────
  function showFile(name) {
    if (!fileBadge) return;
    if (fileNameEl) fileNameEl.textContent = name;
    fileBadge.classList.add("visible");
  }

  function clearFile() {
    if (fileBadge) fileBadge.classList.remove("visible");
    if (fileNameEl) fileNameEl.textContent = "";
  }


  // ── Score card — renders evaluation responses visually ────
  function _buildScoreCard(content) {
    const statusMatch = content.match(/^STATUS:\s*(PASS|FAIL)/im);
    const scoreMatch  = content.match(/SCORE:\s*(\d+)\s*\/\s*10/i);
    if (!statusMatch || !scoreMatch) return null;
    const passed = statusMatch[1].toUpperCase() === "PASS";
    const score  = parseInt(scoreMatch[1], 10);
    const pct    = Math.round((score / 10) * 100);
    const color  = score >= 8 ? "var(--teal)" : score >= 6 ? "var(--amber)" : "var(--red)";
    const ring   = Math.round(pct * 1.131);
    const card   = document.createElement("div");
    card.className = `score-card ${passed ? "pass" : "fail"}`;
    card.innerHTML = `
      <div class="sc-header">
        <div>
          <div class="sc-badge ${passed ? "pass" : "fail"}">${passed ? "PASSED" : "NEEDS REVIEW"}</div>
          <div class="sc-topic">Assessment Result</div>
        </div>
        <div class="sc-score-wrap">
          <svg class="sc-ring" viewBox="0 0 44 44" aria-hidden="true">
            <circle cx="22" cy="22" r="18" fill="none" stroke="var(--surface2)" stroke-width="4"/>
            <circle cx="22" cy="22" r="18" fill="none" stroke="${color}" stroke-width="4"
              stroke-dasharray="${ring} 113.1" stroke-dashoffset="28.275" stroke-linecap="round"/>
          </svg>
          <span class="sc-score-num" style="color:${color}">${score}<span class="sc-denom">/10</span></span>
        </div>
      </div>`;
    return card;
  }


  // ── Concept navigator progress bar ───────────────────────
  function showConceptProgress(current, total) {
    let bar = document.getElementById("concept-progress-bar");
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "concept-progress-bar";
      bar.className = "concept-progress-bar";
      const iz = document.querySelector(".input-zone");
      if (iz) iz.prepend(bar);
    }
    if (!current || !total) { bar.style.display = "none"; return; }
    const pct = Math.round((current / total) * 100);
    bar.style.display = "flex";
    bar.innerHTML = `
      <span class="cpb-label">Concept ${current} / ${total}</span>
      <div class="cpb-track"><div class="cpb-fill" style="width:${pct}%"></div></div>
      <span class="cpb-pct">${pct}%</span>`;
  }


  // ── Weekend interview banner ──────────────────────────────
  function showWeekendBanner(weekendData) {
    let banner = document.getElementById("weekend-banner");
    if (!banner) {
      banner = document.createElement("div");
      banner.id = "weekend-banner";
      banner.className = "weekend-banner";
      const actions = document.querySelector(".topbar-actions");
      if (actions) actions.prepend(banner);
    }
    if (!weekendData) { banner.style.display = "none"; return; }
    banner.style.display = "flex";
    banner.innerHTML = `
      <span class="wb-dot"></span>
      <span class="wb-text">Weekend interview ready</span>
      <button class="wb-btn" id="wb-start-btn" type="button">Start</button>`;
    const btn = document.getElementById("wb-start-btn");
    if (btn) btn.onclick = () => {
      const inp = document.getElementById("user-input");
      if (inp) { inp.value = "interview"; inp.dispatchEvent(new Event("input")); inp.focus(); }
      banner.style.display = "none";
    };
  }

  // ═══════════════════════════════════════════════════════════
  // BLUEPRINT V1: PRODUCTION EDTECH UI COMPONENTS
  // ═══════════════════════════════════════════════════════════

  let _activeConcept = null;
  let _activeAnimationTimer = null;
  let _activeAnimStage = 0;
  let _activeAnimData = null;

  function renderConceptViewer(concepts, container, context = {}) {
    if (!concepts || concepts.length === 0 || !container) return;
    _activeConcept = concepts[0];

    const wrap = document.createElement("div");
    wrap.className = "concept-viewer-wrap";

    wrap.innerHTML = `
      <div class="concept-viewer-head">
        <div class="concept-viewer-title">
          <span>Structured concepts</span>
          <span style="font-size:12px;color:var(--text2);font-weight:normal;">(${concepts.length} key concepts)</span>
        </div>
      </div>
      <div class="concept-tabs-scroll" id="concept-tabs-container"></div>
      <div class="concept-card-body" id="concept-active-card"></div>
    `;

    container.appendChild(wrap);

    const tabsContainer = wrap.querySelector("#concept-tabs-container");
    const activeCard = wrap.querySelector("#concept-active-card");
    const visualHost = context.visualHost || null;

    function renderInlineVisual(concept) {
      if (!visualHost) return;
      const visual = document.createElement("section");
      visual.className = "lesson-visual-summary";
      visual.setAttribute("aria-label", `Visual explanation for ${concept.title || "this lesson"}`);
      visual.innerHTML = `
        <div class="lesson-visual-summary-heading">
          <div><span>VISUAL EXPLANATION</span><strong>See how this idea is structured</strong></div>
          <small>Select a concept below to update the map</small>
        </div>
        ${_conceptMapMarkup(concept)}`;
      const previous = visualHost.querySelector(".lesson-visual-summary");
      const explanationHeading = [...visualHost.children].find(element =>
        /^H[1-6]$/.test(element.tagName) && element.textContent.trim().toLowerCase() === "explanation"
      );
      if (previous) previous.replaceWith(visual);
      else if (explanationHeading) explanationHeading.before(visual);
      else visualHost.appendChild(visual);
    }

    function updateTabs() {
      tabsContainer.innerHTML = "";
      concepts.forEach((c, idx) => {
        const btn = document.createElement("button");
        btn.className = `concept-tab-btn ${c.concept_id === _activeConcept.concept_id ? "active" : ""}`;
        btn.innerHTML = `<span>${idx + 1}.</span> <strong>${_escapeHtml(c.title)}</strong>`;
        btn.onclick = () => {
          _activeConcept = c;
          updateTabs();
          renderActiveCard();
        };
        tabsContainer.appendChild(btn);
      });
    }

    function renderActiveCard() {
      const c = _activeConcept;
      renderInlineVisual(c);
      const rec = c.visual_recommendation || {};
      const diffClass = `difficulty-${c.difficulty || "beginner"}`;
      const pointsList = (c.key_points || [])
        .map(pt => `<li style="margin-bottom:4px;color:var(--text);">${_escapeHtml(pt)}</li>`)
        .join("");
      const conceptMap = visualHost ? "" : _conceptMapMarkup(c);

      activeCard.innerHTML = `
        <div class="lesson-source-note">${context.sourceExcerpt
          ? `<strong>Source used: uploaded study material</strong><p>The generated explanation may add background knowledge. This excerpt is saved with this lesson and included in your data export.</p><details><summary>View the exact excerpt used</summary><blockquote>${_escapeHtml(context.sourceExcerpt)}</blockquote></details>`
          : "Source note: no reference document was attached. Check your course material for syllabus-specific wording or citations."}</div>
        <div class="concept-meta-bar">
          <span class="concept-badge ${diffClass}">${_escapeHtml(c.difficulty || "beginner")}</span>
          <span class="concept-badge">${c.estimated_minutes || 8} min read</span>
          <span class="concept-rec-pill">
            Recommended: <strong>${(rec.recommended || ["diagram"]).join(" & ")}</strong>
          </span>
        </div>
        <h3 style="font-family:var(--font-display);font-size:1.3rem;margin-bottom:0.5rem;color:var(--text);">
          ${_escapeHtml(c.title)}
        </h3>
        <p style="font-size:14px;color:var(--teal);margin-bottom:0.75rem;font-weight:500;">
          ${_escapeHtml(c.definition)}
        </p>
        <p style="font-size:13px;color:var(--text2);line-height:1.6;margin-bottom:1rem;">
          ${_escapeHtml(c.explanation)}
        </p>
        ${conceptMap}
        ${pointsList ? `<ul style="padding-left:1.25rem;font-size:13px;margin-bottom:1rem;">${pointsList}</ul>` : ""}
        ${c.example ? `
          <div style="background:var(--bg3);border-left:3px solid var(--accent);padding:8px 12px;border-radius:4px;margin-bottom:1rem;">
            <strong style="font-size:12px;color:var(--accent3);">Practical Example:</strong>
            <p style="font-size:12px;color:var(--text);margin-top:2px;">${_escapeHtml(c.example)}</p>
          </div>
        ` : ""}

        <form class="lesson-check-form">
          <label for="lesson-check-answer"><strong>Try it · explain it in your own words</strong>
            <small>${_escapeHtml(c.learning_objective || `Describe one important idea about ${c.title}.`)}</small>
          </label>
          <textarea id="lesson-check-answer" rows="3" maxlength="4000" required placeholder="Write what you understand so far…"></textarea>
          <fieldset class="lesson-recall-rating">
            <legend>How well could you recall that without looking?</legend>
            <label><input type="radio" name="lesson-recall-rating" value="again" required> I need to review it</label>
            <label><input type="radio" name="lesson-recall-rating" value="hard"> I recalled it with effort</label>
            <label><input type="radio" name="lesson-recall-rating" value="easy"> I recalled it easily</label>
          </fieldset>
          <button class="btn btn-secondary" type="submit">Save recall &amp; get feedback</button>
          <p class="lesson-check-note">Your answer is saved as a review attempt and sent to the tutor for feedback. Your rating sets the next review date; it is not an AI grade.</p>
        </form>

        <div class="visual-format-selector">
          <span class="visual-format-label">Explore the visual:</span>
          <button class="vf-btn" type="button" data-format="diagram">Diagram</button>
          <button class="vf-btn" type="button" data-format="animation">Animation</button>
          <button class="vf-btn vf-video" type="button" data-format="video">Narrated slides</button>
        </div>
      `;

      // Wire format buttons
      activeCard.querySelectorAll(".vf-btn").forEach(btn => {
        btn.onclick = () => {
          const format = btn.getAttribute("data-format");
          openVisualModal(_activeConcept, format);
        };
      });
      const checkForm = activeCard.querySelector(".lesson-check-form");
      checkForm.onsubmit = async event => {
        event.preventDefault();
        const answer = checkForm.querySelector("textarea").value.trim();
        const rating = checkForm.querySelector('input[name="lesson-recall-rating"]:checked')?.value;
        const submit = checkForm.querySelector('button[type="submit"]');
        if (answer.length < 8 || !rating) return;
        submit.disabled = true;
        submit.textContent = "Saving recall…";
        try {
          const result = await Api.submitConceptReview(c.concept_id, { answerText: answer, recallRating: rating });
          const interval = result.review?.interval_days;
          showToast(`Recall saved. We’ll offer this again in ${interval} day${interval === 1 ? "" : "s"}.`, "success");
        } catch (error) {
          submit.disabled = false;
          submit.textContent = "Save recall & get feedback";
          showToast(error.message || "Could not save your recall review.", "error");
          return;
        }
        const composer = document.getElementById("user-input");
        const send = document.getElementById("send-btn");
        composer.value = `Give me feedback on my explanation of ${c.title}. Learning objective: ${c.learning_objective || c.definition}. My answer: ${answer}`;
        composer.dispatchEvent(new Event("input", { bubbles: true }));
        send.click();
      };
    }

    updateTabs();
    renderActiveCard();
  }

  function _conceptMapMarkup(concept) {
    const points = (concept.key_points || []).filter(Boolean).slice(0, 4);
    if (!points.length) {
      [concept.definition, concept.explanation, concept.example].filter(Boolean).slice(0, 3).forEach(point => points.push(point));
    }
    if (!points.length) return "";
    return `
      <figure class="concept-visual-map" aria-label="Visual concept map for ${_escapeHtml(concept.title)}">
        <figcaption><span class="concept-map-kicker">CONCEPT MAP</span><strong>How the ideas connect</strong></figcaption>
        <div class="concept-map-core">${_escapeHtml(concept.title)}</div>
        <div class="concept-map-branches" role="list">
          ${points.map((point, index) => `<div class="concept-map-branch" role="listitem"><span class="concept-map-index">${index + 1}</span><span>${_escapeHtml(point)}</span></div>`).join("")}
        </div>
        <p class="concept-map-hint">Start with the main idea, then follow each connected part.</p>
      </figure>`;
  }

  function openVisualModal(concept, format) {
    const modal = document.getElementById("visual-asset-modal");
    if (!modal) return;
    _activeConcept = concept;

    document.getElementById("vam-title").textContent = `${concept.title} — Visual Learning`;
    modal.style.display = "flex";

    // Set active button
    document.querySelectorAll("#vam-format-bar .vf-btn").forEach(b => {
      b.classList.toggle("active", b.getAttribute("data-format") === format);
    });

    // Wire switcher buttons inside modal
    document.querySelectorAll("#vam-format-bar .vf-btn").forEach(b => {
      b.onclick = () => {
        const newFmt = b.getAttribute("data-format");
        document.querySelectorAll("#vam-format-bar .vf-btn").forEach(x => x.classList.remove("active"));
        b.classList.add("active");
        _loadVisualFormat(concept, newFmt);
      };
    });

    const closeBtn = document.getElementById("vam-close-btn");
    if (closeBtn) closeBtn.onclick = () => {
      modal.style.display = "none";
      _stopAnimation();
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    };

    _loadVisualFormat(concept, format);
  }

  async function _loadVisualFormat(concept, format, forceGeneration = false) {
    const stage = document.getElementById("vam-stage");
    const content = document.getElementById("vam-content");
    const statusText = document.getElementById("vam-stage-status");
    const animControls = document.getElementById("vam-anim-controls");
    if (!content) return;

    _stopAnimation();
    animControls.style.display = "none";
    const visualName = format === "video" ? "narrated slides" : format;
    statusText.textContent = `Generating ${visualName}...`;

    // Render loading spinner
    content.innerHTML = `
      <div class="visual-job-progress">
        <div class="vj-spinner"></div>
        <p style="font-size:13px;color:var(--text2);">Preparing ${visualName} for ${_escapeHtml(concept.title)}...</p>
      </div>
    `;

    try {
      const res = await Api.requestVisual(concept.concept_id, {
        format,
        forceGeneration,
      });

      // Check confirmation policy
      if (res.status === "confirmation_required") {
        _showConfirmationModal(concept, res.message, () => {
          _loadVisualFormat(concept, "video", true);
        }, () => {
          _loadVisualFormat(concept, "diagram", false);
        });
        return;
      }

      // Check if job is async (e.g. video)
      if (res.status === "queued" || res.status === "processing") {
        _pollVisualJob(res.job_id, concept, format);
        return;
      }

      // Ready asset
      if (res.asset) {
        _displayAsset(concept, format, res.asset);
      }
    } catch (err) {
      statusText.textContent = "Generation Failed";
      content.innerHTML = `
        <div style="text-align:center;padding:2rem;">
          <p style="color:var(--red);font-weight:600;margin-bottom:0.5rem;">Visual generation encountered an issue.</p>
          <p style="color:var(--text2);font-size:13px;">${_escapeHtml(err.message)}</p>
          <button class="btn btn-secondary" style="margin-top:1rem;" type="button" onclick="UI.openVisualModal(UI.getActiveConcept(), 'diagram')">Switch to Diagram</button>
        </div>
      `;
    }
  }

  function _pollVisualJob(jobId, concept, format) {
    const content = document.getElementById("vam-content");
    const statusText = document.getElementById("vam-stage-status");

    let progress = 10;
    const interval = setInterval(async () => {
      try {
        const job = await Api.getVisualJobStatus(jobId);
        progress = Math.max(progress, job.progress || 10);
        statusText.textContent = `Processing (${job.stage || "generating"})...`;

        content.innerHTML = `
          <div class="visual-job-progress">
            <div class="vj-spinner"></div>
            <p style="font-size:14px;color:var(--text);font-weight:600;margin-bottom:4px;">
              Generating ${format === "video" ? "NARRATED SLIDES" : format.toUpperCase()}: ${_escapeHtml(concept.title)}
            </p>
            <span style="font-size:12px;color:var(--teal);text-transform:uppercase;letter-spacing:0.5px;">
              Stage: ${_escapeHtml(job.stage || "processing")}
            </span>
            <div class="vj-track">
            <div class="vj-fill" style="width: ${Math.max(0, Math.min(100, Number(progress) || 0))}%;"></div>
            </div>
            <span style="font-size:11px;color:var(--text3);">${progress}% completed</span>
          </div>
        `;

        if (job.status === "completed" && job.asset) {
          clearInterval(interval);
          _displayAsset(concept, format, job.asset);
        } else if (job.status === "failed") {
          clearInterval(interval);
          statusText.textContent = "Failed";
          content.innerHTML = `<p style="color:var(--red);">Job failed: ${_escapeHtml(job.error_code || "Unknown error")}</p>`;
        }
      } catch (e) {
        clearInterval(interval);
      }
    }, 800);
  }

  function _displayAsset(concept, format, asset) {
    const content = document.getElementById("vam-content");
    const statusText = document.getElementById("vam-stage-status");
    const animControls = document.getElementById("vam-anim-controls");
    const metadata = asset.metadata || {};

    statusText.textContent = `${format === "video" ? "NARRATED SLIDES" : format.toUpperCase()} Ready`;

    if (format === "diagram") {
      content.replaceChildren();
      const canvas = document.createElement("div");
      canvas.className = "diagram-canvas";
      canvas.style.width = "100%";
      canvas.style.textAlign = "center";
      const svg = typeof metadata.svg === "string" && metadata.svg.length <= 100_000 && /^\s*<svg\b/i.test(metadata.svg)
        ? metadata.svg : "";
      if (svg) {
        const safeSvg = _parseSafeDiagramSvg(svg);
        if (safeSvg) canvas.append(document.importNode(safeSvg, true));
        else {
          const fallback = document.createElement("p");
          fallback.textContent = "The diagram could not be displayed. Use the text description below.";
          canvas.append(fallback);
        }
      } else {
        const fallback = document.createElement("p");
        fallback.textContent = "The diagram could not be displayed. Use the text description below.";
        canvas.append(fallback);
      }
      content.append(canvas);
      if (metadata.text_alternative) {
        const details = document.createElement("details");
        details.className = "visual-text-alternative";
        const summary = document.createElement("summary");
        summary.textContent = "Read a text description";
        const description = document.createElement("p");
        description.textContent = String(metadata.text_alternative).slice(0, 4000);
        details.append(summary, description);
        content.append(details);
      }
    } else if (format === "animation") {
      animControls.style.display = "flex";
      _startAnimation(metadata);
    } else if (format === "video") {
      _displayVideoPlayer(concept, metadata);
    }
  }

  function _parseSafeDiagramSvg(svgText) {
    try {
      if (typeof svgText !== "string" || svgText.length > 200000) return null;
      const parsed = new DOMParser().parseFromString(svgText, "image/svg+xml");
      const root = parsed.documentElement;
      if (!root || root.localName !== "svg" || root.namespaceURI !== "http://www.w3.org/2000/svg" || parsed.querySelector("parsererror")) return null;
      const allowedElements = new Set(["svg", "rect", "text", "path", "defs", "marker", "g", "circle", "line", "polyline", "polygon"]);
      const allowedAttributes = new Set([
        "xmlns", "viewBox", "width", "height", "role", "aria-label", "x", "y", "x1", "y1", "x2", "y2",
        "text-anchor", "fill", "font-family", "font-weight", "font-size", "d", "stroke", "stroke-width",
        "rx", "ry", "points", "markerWidth", "markerHeight", "refX", "refY", "orient", "marker-end", "id",
      ]);
      let visitedNodes = 0;
      const clean = node => {
        visitedNodes += 1;
        if (visitedNodes > 2000 || node.namespaceURI !== "http://www.w3.org/2000/svg") {
          node.remove();
          return;
        }
        for (const child of Array.from(node.children)) {
          if (!allowedElements.has(child.localName) || child.namespaceURI !== "http://www.w3.org/2000/svg") {
            child.remove();
            continue;
          }
          for (const attribute of Array.from(child.attributes)) {
            const name = attribute.name;
            const value = attribute.value;
            let valid = allowedAttributes.has(name);
            if (name === "xmlns") valid = value === "http://www.w3.org/2000/svg";
            if (["fill", "stroke"].includes(name)) valid = /^(?:#[0-9a-f]{3,8}|none|white|black|transparent)$/i.test(value);
            if (name === "marker-end") valid = /^url\(#[a-z0-9_-]+\)$/i.test(value);
            if (name === "id") valid = /^[a-z0-9_-]{1,40}$/i.test(value);
            if (!valid) child.removeAttribute(name);
          }
          clean(child);
        }
        for (const attribute of Array.from(node.attributes)) {
          const name = attribute.name;
          const value = attribute.value;
          let valid = allowedAttributes.has(name);
          if (name === "xmlns") valid = value === "http://www.w3.org/2000/svg";
          if (name === "fill") valid = /^(?:#[0-9a-f]{3,8}|none|white|black|transparent)$/i.test(value);
          if (name === "stroke") valid = /^(?:#[0-9a-f]{3,8}|none|white|black|transparent)$/i.test(value);
          if (name === "marker-end") valid = /^url\(#[a-z0-9_-]+\)$/i.test(value);
          if (name === "id") valid = /^[a-z0-9_-]{1,40}$/i.test(value);
          if (!valid) node.removeAttribute(name);
        }
      };
      clean(root);
      return root;
    } catch {
      return null;
    }
  }

  function _startAnimation(animData) {
    _activeAnimData = animData;
    _activeAnimStage = 0;
    const stages = Array.isArray(animData.stages) ? animData.stages.filter(stage => stage && typeof stage === "object").slice(0, 100) : [];
    const content = document.getElementById("vam-content");
    const speedSelect = document.getElementById("anim-speed-select");
    if (!content || !stages.length) {
      if (content) content.innerHTML = _visualTextAlternative(animData.text_alternative || "No animation steps are available for this concept.");
      return;
    }

    function renderStage(idx) {
      if (idx < 0 || idx >= stages.length) return;
      _activeAnimStage = idx;
      const st = stages[idx];
      const visualState = st.visual_state && typeof st.visual_state === "object" ? st.visual_state : {};
      const stageColor = /^#[0-9a-f]{6}$/i.test(String(st.color || "")) ? st.color : "#64748b";
      const stageNumber = Number.isFinite(Number(st.step)) ? Math.max(1, Math.floor(Number(st.step))) : idx + 1;
      const stageBadge = _escapeHtml(st.state_badge || "In progress");

      if (visualState.kind === "binary_search") {
        const state = visualState;
        const values = Array.isArray(state.values) ? state.values.slice(0, 100) : [];
        const items = values.map((value, index) => {
          const isFound = index === state.found_index;
          const isMid = index === state.mid;
          const excluded = index < state.low || index > state.high;
          const tags = [];
          if (index === state.low) tags.push("low");
          if (index === state.high) tags.push("high");
          if (isMid) tags.push("mid");
          if (isMid && excluded && !isFound) tags.push("discarded");
          if (isFound) tags.push("found");
          return `
            <div class="binary-search-item ${isFound ? "is-found" : isMid ? "is-mid" : ""} ${excluded && !isFound ? "is-excluded" : ""}" role="listitem">
              <span class="binary-search-index">index ${index}</span>
              <strong>${_escapeHtml(value)}</strong>
              <span class="binary-search-tags">${tags.map(_escapeHtml).join(" · ") || "in range"}</span>
            </div>`;
        }).join("");
        content.innerHTML = `
          <section class="binary-search-visual" aria-live="polite">
            <div class="binary-search-step">Step ${stageNumber} of ${stages.length}: ${stageBadge}</div>
            <h4>${_escapeHtml(st.title)}</h4>
            <p>${_escapeHtml(st.description)}</p>
            <div class="binary-search-array" role="list" aria-label="Sorted values and current search range">${items}</div>
            <p class="binary-search-target">Target: <strong>${_escapeHtml(state.target)}</strong></p>
          </section>
          ${_visualTextAlternative(animData.text_alternative)}`;
        return;
      }

      content.innerHTML = `
        <div style="width:100%;max-width:600px;text-align:center;padding:1rem;">
            <div style="display:inline-block;padding:4px 12px;border-radius:12px;background:${stageColor}22;color:${stageColor};border:1px solid ${stageColor}44;font-size:12px;font-weight:700;margin-bottom:0.75rem;">
            Step ${stageNumber} of ${stages.length}: ${stageBadge}
          </div>
          <h4 style="font-family:var(--font-display);font-size:1.2rem;color:var(--text);margin-bottom:0.5rem;">
            ${_escapeHtml(st.title)}
          </h4>
          <p style="font-size:13px;color:var(--text2);margin-bottom:1.5rem;line-height:1.6;">
            ${_escapeHtml(st.description)}
          </p>
          <div style="display:flex;align-items:center;justify-content:center;gap:12px;margin-bottom:1rem;">
            <div style="padding:12px 18px;border-radius:8px;background:${visualState.input_active ? 'var(--teal)' : 'var(--surface2)'};color:${visualState.input_active ? '#080a10' : 'var(--text2)'};font-weight:600;font-size:13px;">
              Input State
            </div>
            <span style="color:var(--text3);">then</span>
            <div style="padding:12px 18px;border-radius:8px;background:${visualState.processing_active ? 'var(--accent)' : 'var(--surface2)'};color:#fff;font-weight:600;font-size:13px;">
              Active Transformation
            </div>
            <span style="color:var(--text3);">then</span>
            <div style="padding:12px 18px;border-radius:8px;background:${visualState.output_active ? '#10b981' : 'var(--surface2)'};color:${visualState.output_active ? '#fff' : 'var(--text2)'};font-weight:600;font-size:13px;">
              Validated Invariant
            </div>
          </div>
          <div style="font-size:12px;color:var(--teal);font-style:italic;">
            Status: ${_escapeHtml(visualState.status_text || "")}
          </div>
        </div>
        ${_visualTextAlternative(animData.text_alternative)}
      `;
    }

    renderStage(0);

    const prevBtn = document.getElementById("anim-prev-btn");
    const nextBtn = document.getElementById("anim-next-btn");
    const playBtn = document.getElementById("anim-play-btn");
    const resetBtn = document.getElementById("anim-reset-btn");

    if (prevBtn) prevBtn.onclick = () => renderStage(Math.max(0, _activeAnimStage - 1));
    if (nextBtn) nextBtn.onclick = () => renderStage(Math.min(stages.length - 1, _activeAnimStage + 1));
    if (resetBtn) resetBtn.onclick = () => { _stopAnimation(); renderStage(0); };

    let isPlaying = false;
    if (playBtn) playBtn.onclick = () => {
      isPlaying = !isPlaying;
      playBtn.textContent = isPlaying ? "Pause" : "Play";
      if (isPlaying) {
        const speed = parseFloat(speedSelect?.value || "1");
        const intervalMs = Math.round(2000 / speed);
        _activeAnimationTimer = setInterval(() => {
          if (_activeAnimStage < stages.length - 1) {
            renderStage(_activeAnimStage + 1);
          } else {
            renderStage(0);
          }
        }, intervalMs);
      } else {
        _stopAnimation();
      }
    };
  }

  function _visualTextAlternative(text) {
    if (!text) return "";
    return `<details class="visual-text-alternative"><summary>Read a text description</summary><p>${_escapeHtml(text)}</p></details>`;
  }

  function _stopAnimation() {
    if (_activeAnimationTimer) {
      clearInterval(_activeAnimationTimer);
      _activeAnimationTimer = null;
    }
    const playBtn = document.getElementById("anim-play-btn");
    if (playBtn) playBtn.textContent = "Play";
  }

  function _displayVideoPlayer(concept, videoData) {
    const content = document.getElementById("vam-content");
    const scenes = Array.isArray(videoData.scenes)
      ? videoData.scenes.filter(scene => scene && typeof scene === "object").slice(0, 20)
      : [];
    if (!scenes.length) {
      content.textContent = "Narrated slides are unavailable. Return to the lesson text and diagram.";
      return;
    }
    let currentSceneIdx = 0;

    function renderScene(idx) {
      if (idx >= scenes.length) idx = 0;
      currentSceneIdx = idx;
      const sc = scenes[idx];
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
      const sceneNumber = Number.isFinite(Number(sc.scene_number)) ? Math.max(1, Math.floor(Number(sc.scene_number))) : idx + 1;

      content.innerHTML = `
        <div class="video-explainer-card">
          <div class="video-slide-display">
            <span style="font-size:11px;color:var(--teal);text-transform:uppercase;font-weight:700;margin-bottom:4px;">
              Scene ${sceneNumber} of ${scenes.length}
            </span>
            <div class="video-slide-title">${_escapeHtml(sc.heading)}</div>
            <div class="video-slide-sub">${_escapeHtml(sc.subheading)}</div>
          </div>
          <div class="video-captions-box">
            <strong>Narration</strong> "${_escapeHtml(sc.narration)}"
          </div>
          <div style="display:flex;justify-content:center;gap:10px;margin-top:1.25rem;">
            <button class="btn btn-secondary" style="font-size:12px;padding:6px 14px;" type="button" id="vid-prev-scene">Previous scene</button>
            <button class="btn btn-primary" style="font-size:12px;padding:6px 14px;" type="button" id="vid-play-audio">Speak narration</button>
            <button class="btn btn-secondary" style="font-size:12px;padding:6px 14px;" type="button" id="vid-next-scene">Next scene</button>
          </div>
        </div>
      `;

      document.getElementById("vid-prev-scene").onclick = () => renderScene(Math.max(0, currentSceneIdx - 1));
      document.getElementById("vid-next-scene").onclick = () => renderScene(Math.min(scenes.length - 1, currentSceneIdx + 1));
      const speakButton = document.getElementById("vid-play-audio");
      speakButton.hidden = videoData.voiceover_enabled === false;
      speakButton.disabled = !("speechSynthesis" in window && "SpeechSynthesisUtterance" in window);
      speakButton.title = speakButton.disabled ? "Browser speech is not available. Read the narration text shown above." : "Read this scene aloud using browser speech";
      speakButton.onclick = () => {
        if ("speechSynthesis" in window) {
          window.speechSynthesis.cancel();
          const utterance = new SpeechSynthesisUtterance(sc.narration);
          utterance.rate = 1.0;
          if (/^[a-z]{2}(?:-[A-Z]{2})?$/.test(videoData.language || "")) utterance.lang = videoData.language;
          window.speechSynthesis.speak(utterance);
        } else {
          showToast("Speech synthesis not supported in this browser.", "info");
        }
      };
    }

    renderScene(0);
  }

  function _showConfirmationModal(concept, message, onProceed, onCancel) {
    const modal = document.getElementById("visual-confirm-modal");
    const desc = document.getElementById("visual-confirm-desc");
    const proceedBtn = document.getElementById("vc-proceed-btn");
    const cancelBtn = document.getElementById("vc-cancel-btn");
    if (!modal) return;

    desc.textContent = message || "A diagram or animation may explain this concept more clearly. Create narrated slides anyway?";
    modal.style.display = "flex";

    proceedBtn.onclick = () => {
      modal.style.display = "none";
      if (onProceed) onProceed();
    };

    cancelBtn.onclick = () => {
      modal.style.display = "none";
      if (onCancel) onCancel();
    };
  }

  function renderCompetencyRibbon(competencies, container) {
    if (!competencies || competencies.length === 0 || !container) return;
    let ribbon = document.getElementById("interview-competency-bar");
    if (!ribbon) {
      ribbon = document.createElement("div");
      ribbon.id = "interview-competency-bar";
      ribbon.className = "competency-ribbon";
      container.prepend(ribbon);
    }
    ribbon.innerHTML = `<span class="competency-ribbon-label">Competencies:</span>`;

    competencies.forEach(c => {
      const pill = document.createElement("div");
      pill.className = "comp-pill";
      const mastery = c.mastery_score !== null && c.mastery_score !== undefined ? Math.round(c.mastery_score * 100) : null;
      pill.innerHTML = `
        <span class="comp-mastery-dot ${mastery >= 70 ? 'high' : (mastery >= 40 ? 'med' : '')}"></span>
        <span>${_escapeHtml(c.skill)}</span>
        <span style="font-size:9px;color:var(--text3);text-transform:uppercase;">[${_escapeHtml(c.target_depth || "intermediate")}]</span>
        ${mastery !== null ? `<span style="color:var(--teal);font-weight:700;">${mastery}%</span>` : ""}
      `;
      ribbon.appendChild(pill);
    });
  }

  function renderAdaptiveEvaluationCard(evalData, nextAction, nextQuestion) {
    const wrap = document.createElement("div");
    wrap.className = "adaptive-eval-card";

    const boundedScore = (value, fallback) => {
      const number = Number(value);
      return Number.isFinite(number) ? Math.max(0, Math.min(10, number)) : fallback;
    };
    const score = boundedScore(evalData.score, 7);
    const correctness = boundedScore(evalData.correctness, 7);
    const depth = boundedScore(evalData.depth, 6);
    const reasoning = boundedScore(evalData.reasoning, 7);
    const clarity = boundedScore(evalData.clarity, 7);
    const communication = boundedScore(evalData.communication, 7);
    const strengthsHtml = (Array.isArray(evalData.strengths) ? evalData.strengths : [])
      .slice(0, 8)
      .map(s => `<li style="color:var(--green);margin-bottom:3px;">${_escapeHtml(s)}</li>`)
      .join("");
    const gapsHtml = (Array.isArray(evalData.gaps) ? evalData.gaps : [])
      .slice(0, 8)
      .map(g => `<li style="color:var(--red);margin-bottom:3px;">To improve: ${_escapeHtml(g)}</li>`)
      .join("");

    wrap.innerHTML = `
      <div class="adaptive-eval-header">
        <span style="font-family:var(--font-display);font-weight:700;color:var(--text);">
          Technical Answer Evaluation
        </span>
        <span style="font-size:14px;font-weight:700;color:${score >= 7 ? 'var(--teal)' : 'var(--amber)'};">
          Score: ${score}/10
        </span>
      </div>
      <div class="eval-score-grid">
        <div class="eval-dim-box">
          <div class="eval-dim-score">${correctness}</div>
          <div class="eval-dim-label">Correctness</div>
        </div>
        <div class="eval-dim-box">
          <div class="eval-dim-score">${depth}</div>
          <div class="eval-dim-label">Depth</div>
        </div>
        <div class="eval-dim-box">
          <div class="eval-dim-score">${reasoning}</div>
          <div class="eval-dim-label">Reasoning</div>
        </div>
        <div class="eval-dim-box">
          <div class="eval-dim-score">${clarity}</div>
          <div class="eval-dim-label">Clarity</div>
        </div>
        <div class="eval-dim-box">
          <div class="eval-dim-score">${communication}</div>
          <div class="eval-dim-label">Comm</div>
        </div>
      </div>
      ${strengthsHtml ? `<ul style="list-style:none;padding:0;font-size:12px;margin-bottom:6px;">${strengthsHtml}</ul>` : ""}
      ${gapsHtml ? `<ul style="list-style:none;padding:0;font-size:12px;margin-bottom:8px;">${gapsHtml}</ul>` : ""}
      <div style="margin-top:8px;padding-top:8px;border-top:1px solid var(--border);font-size:12px;color:var(--accent3);">
        <strong>Interviewer Action:</strong> ${_escapeHtml(nextAction || "Adaptive Progression")}
      </div>
    `;
    return wrap;
  }

  function openRoadmapDayModal(dayData, onToggleProgress, onSubmitPractice, onSubmitQuiz, onScheduleDay) {
    const modal = document.getElementById("roadmap-resource-modal");
    const titleEl = document.getElementById("rrm-title");
    const bodyEl = document.getElementById("rrm-body");
    if (!modal) return;

    titleEl.textContent = `Day ${dayData.day_number}: ${dayData.topic}`;
    const resources = dayData.resources || [];
    const isDemo = CONFIG.MOCK_MODE || dayData.demo === true;
    const quiz = dayData.assessment?.questions?.[0];
    const quizAttempts = dayData.quiz_attempts || [];
    const completion = dayData.completion || {};

    const resHtml = resources.map(r => {
      const resourceId = r.id || r.resource_id;
      const completed = r.progress?.status === "completed";
      const resourceUrl = _safeExternalHttpUrl(r.canonical_url || r.url);
      const linkMarkup = resourceUrl
        ? `<a href="${_escapeHtml(resourceUrl)}" target="_blank" rel="noopener noreferrer" class="res-title-link">${_escapeHtml(r.title)}</a>`
        : `<span class="res-title-link">${_escapeHtml(r.title)} (link unavailable)</span>`;
      const actionMarkup = resourceUrl
        ? `<a href="${_escapeHtml(resourceUrl)}" target="_blank" rel="noopener noreferrer" class="res-action-btn">Open resource</a>`
        : `<span class="res-action-btn" aria-disabled="true">Link unavailable</span>`;
      return `
      <div class="verified-resource-card ${r.is_primary ? 'is-primary' : ''}">
        <div class="res-main-info">
          <div class="res-badges-row">
            ${isDemo ? '<span class="free-guarantee-badge">Demo sample</span>' : ''}
            ${r.is_primary ? '<span style="font-size:10px;font-weight:700;background:#edf4e9;color:var(--accent3);padding:2px 6px;border-radius:4px;">Recommended</span>' : ''}
            <span class="res-provider-tag">${_escapeHtml(r.provider || "Official Documentation")}</span>
          </div>
          ${linkMarkup}
          <span style="font-size:11px;color:var(--text3);">About ${r.duration_minutes || 30} minutes · ${_escapeHtml(r.level || 'beginner')}</span>
        </div>
        <div>
          ${actionMarkup}
          <button type="button" class="res-progress-btn" data-resource-id="${_escapeHtml(resourceId || "")}" data-status="${completed ? "in_progress" : "completed"}">
            ${completed ? "Mark not complete" : "Mark complete"}
          </button>
        </div>
      </div>
    `;
    }).join("");

    bodyEl.innerHTML = `
      <div style="margin-bottom:1rem;">
        <strong style="color:var(--text);font-size:13px;">Learning Objective:</strong>
        <p style="color:var(--text2);font-size:13px;margin-top:2px;">${_escapeHtml(dayData.objective || "Master core concepts.")}</p>
      </div>

      ${onScheduleDay ? `<form id="roadmap-schedule-form" style="display:flex;align-items:end;gap:8px;flex-wrap:wrap;margin:0 0 1rem;padding:10px;border:1px solid var(--border);border-radius:10px;">
        <label for="roadmap-scheduled-date" style="font-size:12px;color:var(--text2);">Study date</label>
        <input id="roadmap-scheduled-date" type="date" value="${_escapeHtml(dayData.scheduled_date || "")}" style="padding:7px;border:1px solid var(--border);border-radius:7px;background:var(--bg);color:var(--text);">
        <button type="submit" class="res-progress-btn">Save date</button>
        ${dayData.scheduled_date ? '<button type="button" id="roadmap-schedule-clear" class="res-progress-btn">Clear date</button>' : ""}
      </form>` : ""}

      ${resources.length ? `
        <div style="margin-bottom:0.6rem;">
          <strong style="font-size:13px;color:var(--text);">${isDemo ? "Sample resource" : "Best matching resource"}</strong>
          ${!isDemo ? '<p style="font-size:11px;color:var(--text3);margin-top:3px;">Page reachability and pricing have not been checked; confirm before relying on the link.</p>' : ''}
        </div>
        <div class="resource-list-wrap">${resHtml}</div>
      ` : `
        <div class="resource-empty-state" role="status">
          <strong>No closely matched resource found</strong>
          <p>Use this day’s practice task and quiz; we won’t fill the list with unrelated links.</p>
        </div>
      `}

      ${dayData.practice_task ? `
        <div style="margin-top:1.25rem;background:var(--bg3);border:1px solid var(--border);border-radius:var(--r2);padding:1rem;">
          <strong style="color:var(--teal);font-size:13px;">Practice task</strong>
          <p style="color:var(--text);font-size:13px;margin-top:4px;line-height:1.5;">${_escapeHtml(dayData.practice?.prompt || dayData.practice_task)}</p>
          ${dayData.practice?.expected_evidence ? `<p style="color:var(--text2);font-size:12px;margin-top:8px;"><strong>Expected evidence:</strong> ${_escapeHtml(dayData.practice.expected_evidence)}</p>` : ""}
          ${dayData.practice?.skill_tags?.length ? `<p style="color:var(--text3);font-size:11px;margin-top:6px;">Skills: ${dayData.practice.skill_tags.map(_escapeHtml).join(", ")} · ${_escapeHtml(dayData.practice.difficulty || "beginner")}</p>` : ""}
          ${dayData.practice?.hints?.length ? `<details style="margin-top:8px;font-size:12px;"><summary style="cursor:pointer;color:var(--teal);">Show hints</summary><ul>${dayData.practice.hints.map(hint => `<li>${_escapeHtml(hint)}</li>`).join("")}</ul></details>` : ""}
          ${dayData.practice?.rubric?.length ? `<div style="margin-top:8px;font-size:12px;color:var(--text2);"><strong>Review checklist</strong><ul>${dayData.practice.rubric.map(item => `<li>${_escapeHtml(item.criterion)}</li>`).join("")}</ul></div>` : ""}
          <form id="roadmap-practice-form" style="margin-top:10px;">
            <label for="roadmap-practice-submission" style="display:block;font-size:12px;color:var(--text2);margin-bottom:5px;">Your work or evidence</label>
            <textarea id="roadmap-practice-submission" maxlength="20000" required rows="5" style="width:100%;resize:vertical;">${_escapeHtml(dayData.practice_attempts?.[dayData.practice_attempts.length - 1]?.submission_text || "")}</textarea>
            <button type="submit" id="roadmap-practice-submit" class="res-progress-btn" style="margin-top:8px;">${isDemo ? "Save demo work" : "Get feedback"}</button>
            <span style="font-size:11px;color:var(--text3);margin-left:8px;">${isDemo ? "Demo mode saves this work locally; it does not generate AI feedback." : "AI feedback is formative guidance; retry any time."}</span>
          </form>
          ${(dayData.practice_attempts || []).length ? `<div style="margin-top:12px;font-size:12px;color:var(--text2);"><strong>Attempts (${dayData.practice_attempts.length})</strong>${[...dayData.practice_attempts].reverse().map(attempt => `<details style="margin-top:6px;"><summary style="cursor:pointer;">Attempt ${attempt.attempt_number} · ${_escapeHtml(attempt.created_at || "saved")}</summary><p style="white-space:pre-wrap;overflow-wrap:anywhere;">${_escapeHtml(attempt.submission_text)}</p>${attempt.feedback ? `<p><strong>Feedback:</strong> ${_escapeHtml(attempt.feedback)}</p>` : ""}</details>`).join("")}</div>` : ""}
        </div>
      ` : ""}

      ${quiz ? `
        <div style="margin-top:1rem;background:var(--bg3);border:1px solid var(--border);border-radius:var(--r2);padding:1rem;">
          <strong style="color:var(--accent);font-size:13px;">Day quiz · version ${dayData.assessment.version}</strong>
          <p style="color:var(--text);font-size:13px;margin-top:6px;line-height:1.5;">${_escapeHtml(quiz.prompt)}</p>
          ${quiz.expected_evidence ? `<p style="color:var(--text2);font-size:12px;margin-top:6px;"><strong>Look for:</strong> ${_escapeHtml(quiz.expected_evidence)}</p>` : ""}
          ${completion.completed ? '<p style="margin-top:8px;color:var(--accent3);font-weight:700;">Day completed: practice, required resource, and quiz evidence are present.</p>' : `
            <div style="margin-top:8px;font-size:11px;color:var(--text2);">
              Practice ${completion.practice_submitted ? "✓" : "○"} · Resource ${completion.required_resource_completed ? "✓" : "○"} · Quiz ${completion.quiz_passed ? "✓" : "○"}
            </div>
          `}
          <form id="roadmap-quiz-form" data-version="${Number(dayData.assessment.version) || 1}" data-question-id="${_escapeHtml(quiz.id)}" style="margin-top:10px;">
            <label for="roadmap-quiz-answer" style="display:block;font-size:12px;color:var(--text2);margin-bottom:5px;">Your answer</label>
            <textarea id="roadmap-quiz-answer" maxlength="6000" required rows="4" style="width:100%;resize:vertical;"></textarea>
            <button type="submit" id="roadmap-quiz-submit" class="res-progress-btn" style="margin-top:8px;">Submit answer</button>
            <span style="font-size:11px;color:var(--text3);margin-left:8px;">Passing score: ${Number(dayData.assessment.pass_score) || 6}/10 · ${isDemo ? "Demo mode saves answers without grading." : "AI feedback is a study aid."}</span>
          </form>
          ${quizAttempts.length ? `<div style="margin-top:12px;font-size:12px;color:var(--text2);"><strong>Quiz attempts (${quizAttempts.length})</strong>${[...quizAttempts].reverse().map(attempt => `<details style="margin-top:6px;"><summary style="cursor:pointer;">Attempt ${attempt.attempt_number} · ${attempt.demo ? "not graded (demo)" : `${attempt.score}/10 · ${attempt.passed ? "passed" : "retry"}`}</summary><p style="white-space:pre-wrap;overflow-wrap:anywhere;">${_escapeHtml(attempt.answer_text)}</p><p>${_escapeHtml(attempt.feedback)}</p></details>`).join("")}</div>` : ""}
        </div>
      ` : ""}
    `;

    modal.style.display = "flex";
    bodyEl.querySelectorAll(".res-progress-btn[data-resource-id]").forEach(button => {
      button.onclick = async () => {
        if (!onToggleProgress || !button.dataset.resourceId) return;
        const priorLabel = button.textContent;
        button.disabled = true;
        button.textContent = "Saving...";
        try {
          const updatedDay = await onToggleProgress(button.dataset.resourceId, button.dataset.status);
          if (updatedDay) openRoadmapDayModal(updatedDay, onToggleProgress, onSubmitPractice, onSubmitQuiz, onScheduleDay);
        } catch (error) {
          button.disabled = false;
          button.textContent = priorLabel;
          showToast(error.message || "Could not update resource progress.", "error");
        }
      };
    });
    const practiceForm = document.getElementById("roadmap-practice-form");
    if (practiceForm) practiceForm.onsubmit = async event => {
      event.preventDefault();
      const textarea = document.getElementById("roadmap-practice-submission");
      const button = document.getElementById("roadmap-practice-submit");
      const submissionText = textarea?.value || "";
      if (!onSubmitPractice || !submissionText.trim()) return;
      button.disabled = true;
      button.textContent = "Reviewing...";
      try {
        const updatedDay = await onSubmitPractice(submissionText);
        if (updatedDay) {
          const latest = updatedDay.practice_attempts?.[updatedDay.practice_attempts.length - 1];
          showToast(latest?.status === "evaluated"
            ? `Formative feedback ready (${latest.score}/10). Review it below and retry any time.`
            : "Demo attempt saved; AI feedback is unavailable in demo mode.", "success");
          openRoadmapDayModal(updatedDay, onToggleProgress, onSubmitPractice, onSubmitQuiz, onScheduleDay);
        }
      } catch (error) {
        button.disabled = false;
        button.textContent = isDemo ? "Save demo work" : "Get feedback";
        showToast(error.message || "Could not save practice attempt.", "error");
      }
    };
    const quizForm = document.getElementById("roadmap-quiz-form");
    if (quizForm) quizForm.onsubmit = async event => {
      event.preventDefault();
      const textarea = document.getElementById("roadmap-quiz-answer");
      const button = document.getElementById("roadmap-quiz-submit");
      const answerText = textarea?.value || "";
      if (!onSubmitQuiz || !answerText.trim()) return;
      button.disabled = true;
      button.textContent = "Checking...";
      try {
        const updatedDay = await onSubmitQuiz({
          quizVersion: Number(quizForm.dataset.version),
          questionId: quizForm.dataset.questionId,
          answerText,
        });
        if (updatedDay) {
          const latest = updatedDay.quiz_attempts?.[updatedDay.quiz_attempts.length - 1];
          showToast(latest?.demo ? "Answer saved in demo mode; it was not graded." :
            (latest?.passed ? `Quiz passed: ${latest.score}/10.` : `Review the feedback and retry (${latest?.score ?? "?"}/10).`),
            latest?.passed ? "success" : "info");
          openRoadmapDayModal(updatedDay, onToggleProgress, onSubmitPractice, onSubmitQuiz, onScheduleDay);
        }
      } catch (error) {
        button.disabled = false;
        button.textContent = "Submit answer";
        showToast(error.message || "Could not submit quiz answer.", "error");
      }
    };
    const scheduleForm = document.getElementById("roadmap-schedule-form");
    if (scheduleForm) scheduleForm.onsubmit = async event => {
      event.preventDefault();
      const dateInput = document.getElementById("roadmap-scheduled-date");
      const submit = scheduleForm.querySelector('button[type="submit"]');
      if (!onScheduleDay || !dateInput?.value) return;
      submit.disabled = true;
      try {
        const updatedDay = await onScheduleDay(dateInput.value);
        if (updatedDay) {
          showToast("Study date saved.", "success");
          openRoadmapDayModal(updatedDay, onToggleProgress, onSubmitPractice, onSubmitQuiz, onScheduleDay);
        }
      } catch (error) {
        submit.disabled = false;
        showToast(error.message || "Could not schedule this day.", "error");
      }
    };
    const clearSchedule = document.getElementById("roadmap-schedule-clear");
    if (clearSchedule) clearSchedule.onclick = async () => {
      clearSchedule.disabled = true;
      try {
        const updatedDay = await onScheduleDay(null);
        if (updatedDay) {
          showToast("Study date cleared.", "success");
          openRoadmapDayModal(updatedDay, onToggleProgress, onSubmitPractice, onSubmitQuiz, onScheduleDay);
        }
      } catch (error) {
        clearSchedule.disabled = false;
        showToast(error.message || "Could not clear this study date.", "error");
      }
    };
    const closeBtn = document.getElementById("rrm-close-btn");
    if (closeBtn) closeBtn.onclick = () => modal.style.display = "none";
  }

  function getActiveConcept() {
    return _activeConcept;
  }

  return {
    safeMarkdown: _renderMarkdown,
    renderMessages,
    renderSidebar,
    renderTracker,
    renderRoadmapDays,
    renderStreak,
    renderNotifications,
    setNotifDot,
    showToast,
    setEnvBadge,
    showFile,
    clearFile,
    showConceptProgress,
    showWeekendBanner,
    // Blueprint v1
    renderConceptViewer,
    openVisualModal,
    renderCompetencyRibbon,
    renderAdaptiveEvaluationCard,
    openRoadmapDayModal,
    getActiveConcept,
  };
})();
