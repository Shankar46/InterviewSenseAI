const { JSDOM } = require("jsdom");
const fs = require("fs");
const path = require("path");

const dom = new JSDOM(`<!doctype html><body>
  <div id="visual-asset-modal"><h2 id="vam-title"></h2><button id="vam-close-btn"></button>
    <div id="vam-format-bar"></div><div id="vam-stage-status"></div><div id="vam-stage"></div>
    <div id="vam-anim-controls"></div><div id="vam-content"></div>
    <button id="anim-prev-btn"></button><button id="anim-next-btn"></button><button id="anim-play-btn"></button><button id="anim-reset-btn"></button>
  </div>
  <div id="roadmap-resource-modal"><h2 id="rrm-title"></h2><div id="rrm-body"></div><button id="rrm-close-btn"></button></div>
</body>`, { runScripts: "outside-only", url: "http://localhost/" });
dom.window.CONFIG = { MOCK_MODE: false };
dom.window.Api = { requestVisual: async (_id, options) => ({ asset: { metadata: options.format === "animation" ? {
  text_alternative: "Animation alternative.",
  stages: [{ step: '<img src=x onerror="window.pwned=8">', state_badge: '<svg onload="window.pwned=9">Bad</svg>', title: '<img src=x onerror="window.pwned=10">', description: "Safe description", visual_state: { status_text: "Safe status" } }],
} : {
  title: "Safe diagram",
  svg: '<svg xmlns="http://www.w3.org/2000/svg"><script>window.pwned=1</script><image onerror="window.pwned=2" href="x"/><g xmlns="http://evil.example"><text>foreign</text></g></svg>',
  text_alternative: "A safe description.",
} } }) };
dom.window.eval(fs.readFileSync(path.join(__dirname, "../scripts/ui.js"), "utf8") + "\nwindow.UI = UI;");

async function run() {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  dom.window.UI.openVisualModal({ concept_id: "concept-1", title: '<img src=x onerror="window.pwned=3">' }, "diagram");
  await new Promise(resolve => setTimeout(resolve, 0));
  const content = dom.window.document.getElementById("vam-content");
  const svg = content.querySelector("svg");
  assert(Boolean(svg), "safe generated SVG should still render as a visual diagram");
  assert(!content.querySelector("script, image, foreignObject, [onerror], [onclick], [href]"), "SVG active content must be removed before rendering");
  assert(content.querySelector(".visual-text-alternative p")?.textContent === "A safe description.", "text alternative must remain available after sanitizing SVG");
  assert(dom.window.document.getElementById("vam-title").textContent.includes("<img"), "concept titles must render as text");
  assert(dom.window.pwned === undefined, "visual payload and model titles must not execute");
  dom.window.UI.openVisualModal({ concept_id: "concept-1", title: "Animation" }, "animation");
  await new Promise(resolve => setTimeout(resolve, 0));
  const animation = dom.window.document.getElementById("vam-content");
  assert(!animation.querySelector("img, svg, script"), "untrusted animation step metadata must remain inert");
  assert(animation.textContent.includes("<img") && animation.textContent.includes("<svg"), "untrusted animation labels should remain readable as text");
  assert(dom.window.pwned === undefined, "animation payload must not execute");
  dom.window.UI.openRoadmapDayModal({
    day_number: 1,
    topic: "Security",
    objective: "Inspect resource links safely.",
    resources: [
      { id: "evil", title: "Evil link", canonical_url: "javascript:window.pwned=4" },
      { id: "ok", title: "Safe link", canonical_url: "https://example.org/course" },
    ],
  });
  const links = [...dom.window.document.querySelectorAll("#rrm-body a")];
  assert(links.length === 2 && links.every(link => ["http:", "https:"].includes(new URL(link.href).protocol)), "resource links must reject executable URL schemes");
  assert(dom.window.document.querySelector("#rrm-body").textContent.includes("Link unavailable"), "blocked resource links should be explained to the learner");
  assert(dom.window.pwned === undefined, "resource URLs must not execute");
  const evaluation = dom.window.UI.renderAdaptiveEvaluationCard({
    score: '<img src=x onerror="window.pwned=5">',
    correctness: "<svg onload=alert(1)>",
    strengths: "not an array",
    gaps: ["<script>window.pwned=6</script>"],
  }, "<img src=x onerror=window.pwned=7>");
  dom.window.document.body.append(evaluation);
  assert(!evaluation.querySelector("img, svg, script"), "unvalidated interview scores and feedback must render as safe text");
  assert(evaluation.textContent.includes("7/10"), "invalid interview score values should use the safe fallback");
  assert(dom.window.pwned === undefined, "interview evaluation data must not execute");
  console.log("PASS model title and SVG payload remain inert in visual viewer");
}

run().catch(error => { console.error(error); process.exitCode = 1; });
