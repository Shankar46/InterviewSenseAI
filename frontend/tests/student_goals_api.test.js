const { JSDOM } = require("jsdom");
const fs = require("fs");
const path = require("path");

const dom = new JSDOM("<!doctype html><body></body>", { runScripts: "outside-only", url: "http://localhost/" });
const requests = [];
dom.window.CONFIG = { BACKEND_URL: "http://localhost", MOCK_MODE: false };
dom.window.fetch = async (url, options = {}) => {
  requests.push({ url: String(url), method: options.method || "GET", body: options.body && JSON.parse(options.body) });
  const goal = { id: "goal-1", title: "Build a Python app", target_date: "2027-03-15", status: "active" };
  return {
    ok: true,
    status: 200,
    headers: { get: () => null },
    json: async () => ({ goal, goals: [goal], deleted: true }),
  };
};
dom.window.eval(fs.readFileSync(path.join(__dirname, "../scripts/api.js"), "utf8") + "\nwindow.Api = Api;");

async function run() {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  await dom.window.Api.getStudentGoals();
  await dom.window.Api.createStudentGoal({ title: "Build a Python app", targetDate: "2027-03-15" });
  await dom.window.Api.updateStudentGoal("goal-1", { status: "paused", target_date: null });
  await dom.window.Api.deleteStudentGoal("goal-1");
  assert(requests.map(item => item.method).join(",") === "GET,POST,PATCH,DELETE", "goal actions must use the matching private API routes");
  assert(requests[1].body.target_date === "2027-03-15", "goal creation must send its target date");
  assert(requests[2].url.endsWith("/api/v1/profile/goals/goal-1") && requests[2].body.target_date === null, "goal updates must support clearing an optional date");
  assert(requests.every(item => item.url.includes("/api/v1/profile/goals")), "goal requests must use the account-scoped profile routes");
  console.log("PASS student goal API sends create, edit, status, and delete requests");
}

run().catch(error => { console.error(error); process.exitCode = 1; });
