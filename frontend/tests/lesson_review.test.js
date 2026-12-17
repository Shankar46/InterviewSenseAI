const { JSDOM } = require("jsdom");
const fs = require("fs");
const path = require("path");

const dom = new JSDOM(`<!doctype html><body>
  <div id="messages-wrap"></div>
  <textarea id="user-input"></textarea><button id="send-btn" type="button">Send</button>
  <div id="toast-container"></div>
</body>`, { runScripts: "outside-only", url: "http://localhost/" });
let savedReview = null;
let sends = 0;
dom.window.CONFIG = { MOCK_MODE: false };
dom.window.requestAnimationFrame = callback => callback();
dom.window.Store = { currentId: "study-chat-1" };
dom.window.Api = { submitConceptReview: async (conceptId, payload) => {
  savedReview = { conceptId, ...payload };
  return { review: { interval_days: payload.recallRating === "again" ? 1 : payload.recallRating === "hard" ? 3 : 7 } };
} };
dom.window.document.getElementById("send-btn").addEventListener("click", () => sends++);
dom.window.eval(fs.readFileSync(path.join(__dirname, "../scripts/ui.js"), "utf8") + "\nwindow.UI = UI;");
const answerBubble = dom.window.document.createElement("div");
answerBubble.className = "bubble";
const answerIntro = dom.window.document.createElement("p");
answerIntro.textContent = "A loop visits each list item in order.";
const explanationHeading = dom.window.document.createElement("h2");
explanationHeading.textContent = "Explanation";
answerBubble.append(answerIntro, explanationHeading);
dom.window.document.getElementById("messages-wrap").append(answerBubble);

dom.window.UI.renderConceptViewer([{
  concept_id: "concept-1", title: "List iteration", definition: "Reading list items one at a time.",
  explanation: "A loop assigns each next item before running its body.",
  learning_objective: "Explain how a loop visits each list item.", key_points: ["The loop variable receives the current item."],
  visual_recommendation: { recommended: ["diagram"] },
}, {
  concept_id: "concept-2", title: "Loop outcome", definition: "Each item is processed once.",
  explanation: "The loop finishes after it reaches the final item.", key_points: ["The body runs for each item.", "The loop ends when no items remain."],
}], dom.window.document.getElementById("messages-wrap"), { visualHost: answerBubble });

async function run() {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const appShell = new JSDOM(fs.readFileSync(path.join(__dirname, "../index.html"), "utf8")).window.document;
  const progressPage = appShell.getElementById("student-progress-page");
  assert(progressPage?.closest("#app"), "the progress dashboard should be an in-app destination");
  assert(!progressPage.hasAttribute("aria-modal"), "the progress dashboard should not behave like a popup dialog");
  assert(appShell.getElementById("topbar-profile-btn"), "learners should be able to open progress from their workspace");
  assert(appShell.getElementById("student-profile-title")?.textContent === "Learning analysis", "the profile destination should be clearly named as a learning analysis dashboard");
  assert(appShell.getElementById("student-profile-skill-analysis") && appShell.getElementById("student-analysis-title"), "the dashboard should reserve a first-class performance analysis section");
  assert(appShell.getElementById("student-analysis-title").compareDocumentPosition(appShell.getElementById("student-goals-title")) & dom.window.Node.DOCUMENT_POSITION_FOLLOWING, "performance analysis should appear before goal settings");
  assert(appShell.getElementById("home-learning-next") && appShell.getElementById("home-learning-action"), "home should expose a continue-or-review learning action");
  assert(appShell.getElementById("student-profile-clear-evidence"), "learners should have a visible control to erase analyzed assessment evidence");
  assert(appShell.getElementById("student-goal-form") && appShell.getElementById("student-goal-date"), "learners should be able to set an optional dated goal from progress");
  assert(!appShell.querySelector("#student-profile-stats .mastery-score"), "the profile should not present an unvalidated aggregate mastery score");
  assert(dom.window.document.querySelector(".concept-visual-map"), "the inline visual map should render with the concept");
  assert(answerBubble.querySelector(".lesson-visual-summary .concept-visual-map"), "the visual explanation should appear directly under the tutor answer");
  assert(answerBubble.querySelector(".lesson-visual-summary").compareDocumentPosition(answerBubble.querySelector("h2")) & dom.window.Node.DOCUMENT_POSITION_FOLLOWING, "the visual should appear before the longer explanation so it is visible earlier on mobile");
  assert(!dom.window.document.querySelector(".concept-card-body .concept-visual-map"), "the same visual should not be buried or duplicated in the detail panel");
  assert(dom.window.document.querySelector(".lesson-check-form"), "the recall check should appear in the lesson");
  assert(dom.window.document.querySelector(".lesson-source-note").textContent.includes("no reference document was attached"), "the lesson should make its source boundary visible");
  dom.window.document.getElementById("lesson-check-answer").value = "The loop variable gets each value in sequence, then the body runs.";
  dom.window.document.querySelector('input[name="lesson-recall-rating"][value="hard"]').checked = true;
  dom.window.document.querySelector(".lesson-check-form").dispatchEvent(new dom.window.Event("submit", { bubbles: true, cancelable: true }));
  await new Promise(resolve => setTimeout(resolve, 0));
  assert(savedReview?.conceptId === "concept-1" && savedReview.recallRating === "hard", "the chosen recall rating and concept should be persisted");
  assert(dom.window.document.getElementById("user-input").value.includes("The loop variable gets each value"), "the learner's answer should be sent as the tutor feedback prompt");
  assert(sends === 1, "the tutor follow-up should be triggered once after the review saves");
  dom.window.document.querySelectorAll(".concept-tab-btn")[1].click();
  assert(answerBubble.querySelector(".concept-map-core")?.textContent === "Loop outcome", "changing concept tabs should update the inline visual explanation");
  const sourced = dom.window.document.createElement("div");
  dom.window.UI.renderConceptViewer([{
    concept_id: "concept-2", title: "Source safety", definition: "A second sample definition.",
    explanation: "A second sample explanation long enough to render this concept card.",
    key_points: ["Source context stays text."], visual_recommendation: { recommended: ["diagram"] },
  }], sourced, { sourceExcerpt: "Course note <script>bad()</script>" });
  assert(sourced.querySelector(".lesson-source-note blockquote")?.textContent.includes("<script>bad()</script>"), "the learner should be able to inspect the exact source excerpt");
  assert(!sourced.querySelector(".lesson-source-note script"), "uploaded source text must stay escaped");
  console.log("PASS inline visual, saved recall schedule, and tutor feedback are connected");
}

run().catch(error => { console.error(error); process.exitCode = 1; });
