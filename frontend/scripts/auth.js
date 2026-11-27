// frontend/scripts/auth.js
// Handles user authentication, credential validation, token storage, and logout.

const Auth = (() => {
  let isLoginMode = true;
  let token = null;
  let username = null;
  let displayName = null;

  // ── DOM selectors ──────────────────────────────────────────
  const screen = document.getElementById("auth-screen");
  const cardTitle = document.getElementById("auth-card-title");
  const cardSub = document.getElementById("auth-card-subtitle");
  const form = document.getElementById("auth-form");
  const submitBtn = document.getElementById("auth-submit-btn");
  const toggleMsg = document.getElementById("auth-toggle-msg");
  const toggleBtn = document.getElementById("auth-toggle-btn");
  const identifierInput = document.getElementById("auth-identifier");
  const identifierLabel = document.getElementById("auth-identifier-label");
  const fullNameGroup = document.getElementById("auth-name-group");
  const fullNameInput = document.getElementById("auth-full-name");
  const phoneGroup = document.getElementById("auth-phone-group");
  const phoneInput = document.getElementById("auth-phone");
  const passwordInput = document.getElementById("auth-password");

  const gateway = document.getElementById("gateway");
  const appEl = document.getElementById("app");

  // ── Getters ────────────────────────────────────────────────
  function getToken() {
    if (!token) token = localStorage.getItem("isai_auth_token");
    return token;
  }

  function getUsername() {
    if (!username) username = localStorage.getItem("isai_auth_username");
    return username;
  }

  // ── Authentication Checks ──────────────────────────────────
  async function checkAuth() {
    if (CONFIG.MOCK_MODE) {
      username = "demo_student";
      displayName = "Demo Student";
      updateUserBadges(displayName);
      hideScreen();
      return true;
    }

    const localToken = getToken();
    const localUser = getUsername();

    if (!localToken || !localUser) {
      logoutCleanly(false); // Make sure local storage is cleaned up
      showScreen();
      return false;
    }

    try {
      // Validate the token with the server
      const res = await fetch(CONFIG.BACKEND_URL + "/api/auth/me", {
        method: "GET",
        headers: {
          "Authorization": `Bearer ${localToken}`
        }
      });

      if (res.ok) {
        const data = await res.json();
        username = data.username;
        displayName = data.full_name || username;
        localStorage.setItem("isai_auth_username", username);
        updateUserBadges(displayName);
        hideScreen();
        return true;
      } else {
        // Token is invalid/expired
        logoutCleanly(false);
        showScreen();
        return false;
      }
    } catch (err) {
      console.warn("[Auth] Server health/auth check failed:", err);
      // Fail closed: a network error here could mean the token was revoked
      // and we just can't reach the server to confirm it, or it could mean
      // the user is briefly offline. We do NOT grant access on an
      // unverifiable token — show a retry-aware auth screen instead of
      // silently trusting whatever is in localStorage.
      UI.showToast("Could not verify your session. Please check your connection and try again.", "warning");
      showScreen();
      return false;
    }
  }

  // ── Screen Visibility ──────────────────────────────────────
  function showScreen() {
    document.documentElement.classList.add("landing-mode");
    document.body.classList.add("landing-mode");
    if (screen) screen.classList.remove("hidden");
    if (gateway) gateway.classList.add("gw-hidden");
    if (appEl) appEl.classList.remove("active");
    if (identifierInput) identifierInput.value = "";
    if (fullNameInput) fullNameInput.value = "";
    if (phoneInput) phoneInput.value = "";
    if (passwordInput) passwordInput.value = "";
  }

  function hideScreen() {
    document.documentElement.classList.remove("landing-mode");
    document.body.classList.remove("landing-mode");
    if (screen) screen.classList.add("hidden");
    if (gateway) gateway.classList.remove("gw-hidden");
  }

  // ── Mode Switch ────────────────────────────────────────────
  function setMode(loginMode) {
    isLoginMode = loginMode;
    // Tell the browser which kind of password this is, so its password manager can
    // offer to GENERATE a strong one when signing up and to FILL one when signing in.
    passwordInput.setAttribute("autocomplete", isLoginMode ? "current-password" : "new-password");
    passwordInput.placeholder = isLoginMode ? "Enter your password" : "At least 8 characters";
    identifierInput.type = isLoginMode ? "text" : "email";
    identifierInput.name = isLoginMode ? "identifier" : "email";
    identifierInput.autocomplete = isLoginMode ? "username" : "email";
    identifierInput.placeholder = isLoginMode ? "Email address or username" : "you@example.com";
    identifierLabel.textContent = isLoginMode ? "Email or username" : "Email address";
    fullNameGroup.hidden = isLoginMode;
    phoneGroup.hidden = isLoginMode;
    fullNameInput.required = !isLoginMode;
    if (isLoginMode) {
      cardTitle.textContent = "Welcome Back";
      cardSub.textContent = "Sign in to pick up where you left off.";
      submitBtn.querySelector("span").textContent = "Sign In";
      toggleMsg.textContent = "New to InterviewSense?";
      toggleBtn.textContent = "Create an account";
    } else {
      cardTitle.textContent = "Create your account";
      cardSub.textContent = "Start building your learning path today.";
      submitBtn.querySelector("span").textContent = "Sign Up";
      toggleMsg.textContent = "Already have an account?";
      toggleBtn.textContent = "Sign In";
    }
  }

  function toggleMode() {
    setMode(!isLoginMode);
  }

  // ── Submit Handling ────────────────────────────────────────
  async function handleSubmit(e) {
    e.preventDefault();

    if (CONFIG.MOCK_MODE) {
      UI.showToast("Sign-in is unavailable in local demo mode.", "info");
      return;
    }

    const identifier = identifierInput.value.trim();
    const pVal = passwordInput.value;       // exactly as typed: never trimmed (spaces are part of a password)
    const fullName = fullNameInput.value.trim();
    const phone = phoneInput.value.trim();

    if (!identifier || !pVal || (!isLoginMode && !fullName)) {
      UI.showToast(isLoginMode ? "Email or username and password are required." : "Full name, email, and password are required.", "warning");
      return;
    }

    // Quick format checks apply to NEW accounts only. Signing in must accept whatever the
    // account was created with; the server is the real judge of both.
    if (!isLoginMode) {
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(identifier)) {
        UI.showToast("Enter a valid email address.", "warning");
        return;
      }
      if (fullName.length < 2 || fullName.length > 100) {
        UI.showToast("Enter a full name between 2 and 100 characters.", "warning");
        return;
      }
      if (pVal.length < 8) {
        UI.showToast("Password must be at least 8 characters.", "warning");
        return;
      }
    }

    submitBtn.disabled = true;
    submitBtn.querySelector("span").textContent = isLoginMode ? "Signing In..." : "Signing Up...";

    const formBody = new FormData();
    if (isLoginMode) {
      formBody.append("identifier", identifier);
    } else {
      formBody.append("full_name", fullName);
      formBody.append("email", identifier);
      if (phone) formBody.append("phone", phone);
    }
    formBody.append("password", pVal);

    try {
      const path = isLoginMode ? "/api/auth/login" : "/api/auth/register";
      const res = await fetch(CONFIG.BACKEND_URL + path, {
        method: "POST",
        body: formBody
      });

      const data = await res.json();

      if (res.ok) {
        // Both sign-in and sign-up return a session: signing up logs you straight in
        // (it used to bounce you back to the form to type everything again).
        const wasSignUp = !isLoginMode;
        token = data.token;
        username = data.username;
        displayName = data.full_name || username;
        localStorage.setItem("isai_auth_token", token);
        localStorage.setItem("isai_auth_username", username);
        Store.rehydrate();

        updateUserBadges(displayName);
        hideScreen();
        UI.showToast(wasSignUp ? `Account created. Welcome, ${displayName}!` : `Welcome back, ${displayName}!`, "success");
        if (wasSignUp) toggleMode();          // next visit to this screen starts in sign-in mode
      } else {
        UI.showToast(data.message || "Authentication failed.", "warning");
      }
    } catch (err) {
      console.error(err);
      UI.showToast("Could not connect to the authentication server.", "warning");
    } finally {
      submitBtn.disabled = false;
      submitBtn.querySelector("span").textContent = isLoginMode ? "Sign In" : "Sign Up";
    }
  }

  // ── Badge management ───────────────────────────────────────
  function updateUserBadges(uname) {
    const topbarDisplay = document.getElementById("topbar-username-display");
    const gatewayDisplay = document.getElementById("gateway-username-display");
    if (topbarDisplay) topbarDisplay.textContent = uname;
    if (gatewayDisplay) gatewayDisplay.textContent = uname;
  }

  // ── Logout cleaner ─────────────────────────────────────────
  function logoutCleanly(sendRequest = true) {
    if (typeof Interview !== "undefined") Interview.stopVoice();
    const curToken = CONFIG.MOCK_MODE ? null : getToken();

    // Clear local token state
    token = null;
    username = null;
    displayName = null;
    if (!CONFIG.MOCK_MODE) {
      localStorage.removeItem("isai_auth_token");
      localStorage.removeItem("isai_auth_username");
    }

    // CRITICAL: Wipe chat histories from localStorage to prevent session spillover
    Store.clearAll();

    // Call server to invalidate session
    if (sendRequest && curToken && !CONFIG.MOCK_MODE) {
      fetch(CONFIG.BACKEND_URL + "/api/auth/logout", {
        method: "POST",
        headers: {
          "Authorization": `Bearer ${curToken}`
        }
      }).catch(() => { });
    }

    // Reset UI Badges and transition back to Auth screen
    updateUserBadges("");
    showScreen();
    if (sendRequest) UI.showToast("Logged out successfully.", "info");
  }

  // ── Event binding ──────────────────────────────────────────
  function init() {
    if (form) form.addEventListener("submit", handleSubmit);
    if (toggleBtn) toggleBtn.addEventListener("click", toggleMode);
    document.querySelectorAll("[data-auth-mode]").forEach(button => {
      button.addEventListener("click", () => {
        setMode(button.dataset.authMode === "login");
        if (button.hasAttribute("data-auth-scroll") && form && form.scrollIntoView) {
          form.scrollIntoView({ behavior: "smooth", block: "center" });
        }
      });
    });

    // Logout actions
    const logoutBtn = document.getElementById("logout-btn");
    const gatewayLogoutBtn = document.getElementById("gateway-logout-btn");

    if (logoutBtn) logoutBtn.onclick = () => logoutCleanly(true);
    if (gatewayLogoutBtn) gatewayLogoutBtn.onclick = () => logoutCleanly(true);
  }

  return {
    init,
    checkAuth,
    getToken,
    getUsername,
    logout: () => logoutCleanly(true)
  };
})();