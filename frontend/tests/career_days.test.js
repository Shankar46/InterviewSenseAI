// Verify the real roadmap UI keeps the selected day attached to its click
// handler and displays that day's own modal content.
const { JSDOM } = require("jsdom");
const fs = require("fs");
const path = require("path");

const dom = new JSDOM(`<!doctype html><body>
  <div id="messages-wrap"></div>
  <div id="roadmap-resource-modal" style="display:none">
    <h3 id="rrm-title"></h3>
    <div id="rrm-body"></div>
    <button id="rrm-close-btn" type="button">Close</button>
  </div>
  <div id="toast-container"></div>
</body>`, { runScripts: "outside-only", url: "http://localhost/" });

dom.window.CONFIG = { MOCK_MODE: false };
dom.window.eval(fs.readFileSync(path.join(__dirname, "../scripts/ui.js"), "utf8") + "\nwindow.UI = UI;");

const days = [
  { day_number: 1, topic: "Python syntax", objective: "Use variables", estimated_minutes: 90, resources: [] },
  { day_number: 2, topic: "Python loops", objective: "Repeat a task", estimated_minutes: 90, resources: [] },
];
const opened = [];
dom.window.UI.renderRoadmapDays(
  { role: "Python Developer", total_days: 2, days },
  [{ day: 1, status: "pending" }, { day: 2, status: "pending" }],
  selection => opened.push(selection),
);

const cards = [...dom.window.document.querySelectorAll(".career-day-card")];
cards[1].click();
if (opened.length !== 1 || opened[0].day !== 2) {
  throw new Error(`Day 2 click selected ${opened[0]?.day ?? "nothing"}`);
}

dom.window.UI.openRoadmapDayModal({
  ...days[1],
  id: "day-two-id",
  demo: true,
  practice_task: "Write a loop that prints three names.",
  practice: { prompt: "Write a loop that prints three names.", expected_evidence: "Three names appear." },
  assessment: { questions: [] },
  scheduled_date: "2026-12-20",
}, null, null, null, async () => null);

if (dom.window.document.getElementById("rrm-title").textContent !== "Day 2: Python loops") {
  throw new Error("The modal did not show the selected Day 2 title.");
}
if (!dom.window.document.getElementById("rrm-body").textContent.includes("Write a loop that prints three names.")) {
  throw new Error("The modal did not show Day 2's practice task.");
}
if (dom.window.document.getElementById("roadmap-scheduled-date")?.value !== "2026-12-20") {
  throw new Error("The modal did not restore the saved study date.");
}
if (dom.window.document.getElementById("roadmap-practice-submit")?.textContent !== "Save demo work") {
  throw new Error("Demo practice must not promise AI feedback that it cannot generate.");
}
if (!dom.window.document.getElementById("rrm-body").textContent.includes("does not generate AI feedback")) {
  throw new Error("Demo practice must explain that work is saved locally without AI feedback.");
}

console.log("PASS clicking D2 selects Day 2");
console.log("PASS the day modal displays Day 2's title and practice task");
console.log("PASS the day modal restores its saved study date");
console.log("PASS demo practice clearly explains its local-only behavior");
