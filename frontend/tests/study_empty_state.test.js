// Run: npm run test:frontend
// Covers the first-use Study landing state and its safe prompt handoff.
const { JSDOM } = require("jsdom");
const path = require("path");
const fs = require("fs");
const root = path.join(__dirname, "..");
const dom = new JSDOM(`<body><div id="messages-wrap"></div><textarea id="user-input"></textarea></body>`, {
  runScripts: "outside-only",
  pretendToBeVisual: true,
  url: "http://localhost/",
});
const w = dom.window;
w.eval(fs.readFileSync(path.join(root, "vendor/marked-9.1.6.min.js"), "utf8"));
w.eval(fs.readFileSync(path.join(root, "vendor/dompurify-3.4.17.min.js"), "utf8"));
w.eval(fs.readFileSync(path.join(root, "scripts/ui.js"), "utf8") + "\nwindow.UI = UI;");
let failed = 0;
const check = (name, ok, detail = "") => {
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${ok ? "" : ` -> ${detail}`}`);
  if (!ok) failed++;
};

w.UI.renderMessages([], "study");
const state = w.document.querySelector(".study-empty-state");
check("first-use Study view describes explain, visualize, and practice", Boolean(state) && /Understand it\. See it\. Use it\./.test(state?.textContent) && /visual explanation/i.test(state?.textContent), state?.textContent);
check("first-use Study view has visual lesson preview and three sample prompts", Boolean(state?.querySelector(".study-preview")) && state?.querySelectorAll(".study-prompt").length === 3);
state?.querySelector(".study-prompt")?.click();
check("sample prompt fills composer without submitting", /visual example/i.test(w.document.getElementById("user-input").value) && w.document.activeElement.id === "user-input", w.document.getElementById("user-input").value);
w.document.getElementById("user-input").value = "";
w.UI.renderMessages([], "career");
check("career empty state remains mode-specific", Boolean(w.document.querySelector(".empty-state")) && !w.document.querySelector(".study-empty-state"));
console.log(failed ? `\n${failed} FAILED` : "\nall Study empty-state checks passed");
process.exit(failed ? 1 : 0);
