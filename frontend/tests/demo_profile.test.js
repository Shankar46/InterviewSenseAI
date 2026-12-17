const { JSDOM } = require("jsdom");
const fs = require("fs");
const path = require("path");

const dom = new JSDOM("<!doctype html>", { url: "http://localhost/", runScripts: "outside-only" });
dom.window.CONFIG = { MOCK_MODE: true, BACKEND_URL: "http://127.0.0.1:5000" };
dom.window.fetch = async () => { throw new Error("Demo profile must not call the backend"); };
dom.window.Store = { getChatIds: () => ["demo-chat"] };
dom.window.eval(fs.readFileSync(path.join(__dirname, "../scripts/api.js"), "utf8") + "\nwindow.Api = Api;");

async function run() {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const profile = await dom.window.Api.getStudentProfile();
  assert(profile.profile.full_name === "Demo Student", "demo profile should show the sample learner identity");
  assert(profile.evidence_profile_enabled === false && profile.stats.concepts_completed === 0, "demo profile must not invent learner evidence");
  const diagram = await dom.window.Api.requestVisual("demo-concept", { format: "diagram" });
  assert(diagram.asset.metadata.svg.includes('xmlns="http://www.w3.org/2000/svg"'), "demo diagram must declare the SVG namespace required by the safe renderer");
  const visualLesson = await dom.window.Api.createLearningSession({
    chatId: "visual-demo-chat", topic: "Explain photosynthesis with a visual explanation and a simple real-life example.",
    subject: "Biology", mode: "Explain", sourceText: "", notesText: "Demo explanation",
  });
  assert(visualLesson.concepts[0].title === "Photosynthesis: key idea", "demo concepts should extract a readable topic from a visual-learning prompt");
  assert(visualLesson.concepts[0].key_points[0] === "Leaves absorb sunlight" && visualLesson.concepts[0].key_points[2] === "Oxygen is released", "the demo concept map should contain topic-relevant visual steps");

  await dom.window.Api.setStudentProfileConsent(true);
  assert((await dom.window.Api.getStudentProfile()).evidence_profile_enabled, "demo consent should persist locally");
  const lesson = await dom.window.Api.createLearningSession({ chatId: "demo-chat", topic: "Recursion", subject: "Computer science", mode: "notes" });
  const concept = lesson.concepts[0];
  const reviewResult = await dom.window.Api.submitConceptReview(concept.concept_id, { answerText: "A recursive function calls itself with a smaller input until a base case.", recallRating: "hard" });
  assert(reviewResult.review.interval_days === 3, "a hard self-rating should schedule the demo review in three days");
  const progress = await dom.window.Api.getStudentProfile();
  assert(progress.reviews_upcoming.length === 1 && progress.concept_evidence[0].recall_attempts[0].answer_text.includes("base case"), "saved demo recall should appear as scheduled, learner-reported profile evidence");
  assert(progress.reviews_upcoming[0].chat_id === "demo-chat", "the saved review should remember which study chat owns the concept");
  assert(progress.next_action.title.includes(concept.title) && progress.next_action.basis === "Your saved recall schedule", "demo progress next step should follow its saved recall evidence");
  const savedReviews = JSON.parse(dom.window.localStorage.getItem("isai-demo:reviews:demo_student"));
  savedReviews[0].next_due_at = new Date(Date.now() - 86400000).toISOString();
  dom.window.localStorage.setItem("isai-demo:reviews:demo_student", JSON.stringify(savedReviews));
  const dueReviews = await dom.window.Api.getDueConceptReviews();
  assert(dueReviews.reviews.length === 1 && dueReviews.reviews[0].chat_id === "demo-chat", "a due demo review should return its source chat for the review action");

  const interview = await dom.window.Api.startAdaptiveInterview({ chatId: "demo-chat", role: "Backend engineer", company: "Example Co" });
  let questionId = interview.current_question.question_id;
  for (let index = 0; index < 3; index += 1) {
    const answer = await dom.window.Api.submitAdaptiveAnswer("demo-chat", { questionId, answerText: "I would compare the options, explain my trade-offs, and measure whether the solution improved reliability." });
    questionId = answer.next_question?.question_id;
  }
  const interviewHistory = await dom.window.Api.getAdaptiveInterviewHistory();
  assert(interviewHistory.length === 1 && interviewHistory[0].status === "completed" && interviewHistory[0].answer_count === 3, "completed demo interview should appear in the performance history");
  assert((await dom.window.Api.getStudentProfile()).interviews.length === 1, "completed demo interview should appear in consented profile evidence");

  const goal = await dom.window.Api.createStudentGoal({ title: "Finish Python foundations", targetDate: "2027-02-15" });
  assert(goal.status === "active" && goal.target_date === "2027-02-15", "demo goal should preserve its initial state and target date");
  await dom.window.Api.updateStudentGoal(goal.id, { title: "Build a Python portfolio", status: "paused", target_date: null });
  const goals = (await dom.window.Api.getStudentGoals()).goals;
  assert(goals.length === 1 && goals[0].title === "Build a Python portfolio" && goals[0].status === "paused" && goals[0].target_date === null, "demo goal edits should persist in local storage");

  const exportBlob = await dom.window.Api.downloadPersonalData();
  const exportText = await new Promise((resolve, reject) => {
    const reader = new dom.window.FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(reader.error);
    reader.readAsText(exportBlob);
  });
  const exported = JSON.parse(exportText);
  assert(exported.goals.length === 1 && exported.goals[0].id === goal.id, "demo export should include locally saved goals");
  await dom.window.Api.deleteStudentGoal(goal.id);
  assert((await dom.window.Api.getStudentGoals()).goals.length === 0, "demo goal deletion should persist");
  await dom.window.Api.clearStudentEvidence();
  const cleared = await dom.window.Api.getStudentProfile();
  assert(cleared.evidence_profile_enabled === false && cleared.stats.concepts_completed === 0, "clearing demo evidence should disable the profile and clear evidence");
  assert(cleared.reviews_upcoming.length === 0 && (await dom.window.Api.getDueConceptReviews()).reviews.length === 0, "clearing demo assessment evidence should remove recall attempts and their review schedule");
  console.log("PASS demo learner profile, privacy, export, and goal actions stay local and persistent");
}

run().catch(error => { console.error(error); process.exitCode = 1; });
