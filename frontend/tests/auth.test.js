// Run: npm install && npm run test:frontend
// Drives the REAL frontend/scripts/auth.js in jsdom with a stubbed fetch, to guard the
// sign-up / sign-in behaviour: sign-up signs you in, passwords are never trimmed,
// the browser is told whether the password is new or existing, and errors are shown.
const { JSDOM } = require("jsdom");
const fs = require("fs");
const path = require("path");

const HTML = `<body>
  <button type="button" id="landing-signin" data-auth-mode="login" data-auth-scroll>Sign in</button>
  <button type="button" id="landing-signup" data-auth-mode="signup" data-auth-scroll>Get started</button>
  <div id="auth-screen"><h2 id="auth-card-title">Welcome Back</h2><p id="auth-card-subtitle"></p>
    <form id="auth-form">
      <div id="auth-name-group" hidden><input type="text" id="auth-full-name"></div>
      <label id="auth-identifier-label"></label><input type="text" id="auth-identifier" autocomplete="username">
      <div id="auth-phone-group" hidden><input type="tel" id="auth-phone"></div>
      <input type="password" id="auth-password" autocomplete="current-password" placeholder="Enter your password">
      <button type="submit" id="auth-submit-btn"><span>Sign In</span></button>
    </form>
    <span id="auth-toggle-msg"></span><button type="button" id="auth-toggle-btn">Sign Up</button></div>
  <div id="gateway" class="gw-hidden"></div><div id="app"></div>
  <span id="topbar-username-display"></span></body>`;

let failures = 0;
const check = (name, ok, extra = "") => {
  console.log((ok ? "PASS " : "FAIL ") + name + (ok ? "" : "  -> " + extra));
  if (!ok) failures++;
};
const tick = () => new Promise(r => setTimeout(r, 0));

function makeEnv(respond) {
  const dom = new JSDOM(HTML, { runScripts: "outside-only", url: "http://localhost/" });
  const w = dom.window;
  const env = { w, toasts: [], calls: [], rehydrated: 0 };
  w.CONFIG = { BACKEND_URL: "http://api" };
  w.UI = { showToast: (m, t) => env.toasts.push([m, t]) };
  w.Store = { rehydrate: () => env.rehydrated++, clearAll: () => {} };
  w.fetch = async (url, opts = {}) => {
    const body = opts.body && typeof opts.body.get === "function"
      ? {
        identifier: opts.body.get("identifier"),
        email: opts.body.get("email"),
        full_name: opts.body.get("full_name"),
        phone: opts.body.get("phone"),
        password: opts.body.get("password"),
      } : null;
    env.calls.push({ url, body });
    const { status = 200, json = {} } = respond(url) || {};
    return { ok: status >= 200 && status < 300, status, json: async () => json };
  };
  w.eval(fs.readFileSync(path.join(__dirname, "../scripts/auth.js"), "utf8") + "\nwindow.Auth = Auth;");
  w.Auth.init();
  const $ = id => w.document.getElementById(id);
  env.$ = $;
  env.toSignUp = () => $("auth-toggle-btn").click();
  env.submit = async (user, pass, fullName = "Taylor Person", phone = "") => {
    $("auth-identifier").value = user;
    $("auth-full-name").value = fullName;
    $("auth-phone").value = phone;
    $("auth-password").value = pass;
    $("auth-form").dispatchEvent(new w.Event("submit", { cancelable: true, bubbles: true }));
    await tick(); await tick();
  };
  return env;
}

(async () => {
  const page = new JSDOM(fs.readFileSync(path.join(__dirname, "../index.html"), "utf8")).window.document;
  check("public landing layout is active in the initial HTML before JavaScript starts",
    page.documentElement.classList.contains("landing-mode") && page.body.classList.contains("landing-mode"));

  let e = makeEnv(() => ({ status: 401, json: {} }));
  await e.w.Auth.checkAuth();
  check("first visit shows the landing page without a logout toast",
    e.$("auth-screen").classList.contains("hidden") === false &&
    e.w.document.documentElement.classList.contains("landing-mode") &&
    e.w.document.body.classList.contains("landing-mode") &&
    !e.toasts.some(t => /Logged out successfully/.test(t[0])));

  // 1. Sign-up signs you in
  e = makeEnv(() => ({ status: 201, json: { status: "ok", token: "tok123", username: "member_123", full_name: "Taylor Person" } }));
  e.toSignUp();
  await e.submit("taylor@example.com", "a-good-passphrase");
  check("sign-up calls the register endpoint", e.calls.length === 1 && e.calls[0].url === "http://api/api/auth/register", JSON.stringify(e.calls));
  check("sign-up sends the profile and email", e.calls[0].body.full_name === "Taylor Person" && e.calls[0].body.email === "taylor@example.com");
  check("optional phone is omitted when blank", e.calls[0].body.phone === null);
  check("sign-up stores the session token", e.w.localStorage.getItem("isai_auth_token") === "tok123");
  check("sign-up stores the stable internal username", e.w.localStorage.getItem("isai_auth_username") === "member_123");
  check("sign-up hides the auth screen (you are in)", e.$("auth-screen").classList.contains("hidden"));
  check("sign-up restores app document overflow", !e.w.document.documentElement.classList.contains("landing-mode"));
  check("sign-up shows the app gateway", !e.$("gateway").classList.contains("gw-hidden"));
  check("sign-up greets the new user by full name", e.toasts.some(t => /Account created.*Taylor Person/.test(t[0])), JSON.stringify(e.toasts));
  check("sign-up displays the full name in the app badge", e.$("topbar-username-display").textContent === "Taylor Person");
  check("sign-up reloads stored chats for the new user", e.rehydrated === 1);
  check("form goes back to sign-in mode for next time", e.$("auth-card-title").textContent === "Welcome Back");

  // 2. The browser is told what kind of password this is
  e = makeEnv(() => ({ status: 401, json: { message: "x" } }));
  check("sign-in mode: autocomplete=current-password", e.$("auth-password").getAttribute("autocomplete") === "current-password");
  e.toSignUp();
  check("sign-up mode: autocomplete=new-password (lets the browser suggest a strong one)", e.$("auth-password").getAttribute("autocomplete") === "new-password");
  check("sign-up mode asks for full name and optional phone", !e.$("auth-name-group").hidden && !e.$("auth-phone-group").hidden && e.$("auth-full-name").required);
  check("sign-up mode uses an email field", e.$("auth-identifier").type === "email" && e.$("auth-identifier").name === "email");
  check("sign-up mode: placeholder states the minimum", /8 characters/.test(e.$("auth-password").placeholder));
  e.toSignUp();
  check("back to sign-in: autocomplete=current-password again", e.$("auth-password").getAttribute("autocomplete") === "current-password");
  e.$("landing-signup").click();
  check("landing sign-up CTA switches to account creation", e.$("auth-card-title").textContent === "Create your account" && e.$("auth-password").getAttribute("autocomplete") === "new-password");
  e.$("landing-signin").click();
  check("landing sign-in CTA switches back to sign-in", e.$("auth-card-title").textContent === "Welcome Back" && e.$("auth-password").getAttribute("autocomplete") === "current-password" && e.$("auth-name-group").hidden && e.$("auth-identifier").type === "text");

  // 3. Passwords are sent exactly as typed
  e = makeEnv(() => ({ status: 200, json: { token: "t", username: "u" } }));
  await e.submit("  spaced  ", "  my pass phrase  ");
  check("login identifier is trimmed", e.calls[0].body.identifier === "spaced", JSON.stringify(e.calls[0].body));
  check("password is NOT trimmed", e.calls[0].body.password === "  my pass phrase  ", JSON.stringify(e.calls[0].body));

  // 4. Client-side rules apply to sign-up only
  e = makeEnv(() => ({ status: 201, json: { token: "t", username: "u" } }));
  e.toSignUp();
  await e.submit("valid@example.com", "short12");
  check("sign-up: 7-character password is stopped before any request", e.calls.length === 0 && e.toasts.some(t => /at least 8/.test(t[0])), JSON.stringify(e.toasts));
  await e.submit("valid@example.com", "long-enough-pass", "A");
  check("sign-up: short full name is stopped before any request", e.calls.length === 0);
  await e.submit("not-an-email", "long-enough-pass");
  check("sign-up: invalid email is stopped before any request", e.calls.length === 0);

  e = makeEnv(() => ({ status: 200, json: { token: "t", username: "olduser" } }));
  await e.submit("olduser", "old123");        // 6 chars: legal when the account was created
  check("sign-in: an old 6-character password is still sent to the server", e.calls.length === 1);

  // 5. Server messages reach the user and nothing is stored
  for (const [label, status, message] of [
    ["email taken (409)", 409, "An account with that email already exists."],
    ["weak password (400)", 400, "That password is too common. Pick something harder to guess."],
    ["locked out (429)", 429, "Too many failed attempts. Try again in 15 minutes."],
    ["wrong password (401)", 401, "Invalid username or password."],
  ]) {
    e = makeEnv(() => ({ status, json: { status: "error", message } }));
    if (status !== 401 && status !== 429) e.toSignUp();
    await e.submit(status === 401 || status === 429 ? "someuser" : "some@example.com", "some-password-1");
    check(`${label}: message is shown`, e.toasts.some(t => t[0] === message), JSON.stringify(e.toasts));
    check(`${label}: no token is stored`, e.w.localStorage.getItem("isai_auth_token") === null);
    check(`${label}: the screen stays and the form is kept`,
      !e.$("auth-screen").classList.contains("hidden") && e.$("auth-password").value === "some-password-1");
    check(`${label}: the button works again`, e.$("auth-submit-btn").disabled === false);
  }

  console.log(failures ? `\n${failures} FAILED` : "\nall auth flow checks passed");
  process.exit(failures ? 1 : 0);
})();
