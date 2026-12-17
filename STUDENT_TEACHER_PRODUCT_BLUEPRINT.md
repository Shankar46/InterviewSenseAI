# Student Teacher: Greenfield Product Blueprint

## Product premise

Build one dependable learning companion that helps a student understand a
concept, practise it, get useful feedback, and remember it later. The product
should feel like a teacher guiding a lesson, not a collection of AI buttons.

It should support the learner's agency. The AI proposes explanations and
practice; the learner does the thinking and can challenge, change, or dismiss
the guidance. It must be clear when an answer is generated, what source material
it used, and what the system does not know.

## Start with one student and one job

Initial audience hypothesis: college students learning technical subjects and
preparing for assessments or practical projects. This is a discovery hypothesis,
not a proven market choice. Interview students and tutors before committing to
the first subject, age group, curriculum, or assessment format.

The first job to solve is: “I am stuck on a topic. Help me understand it, show
me how it works, check whether I can use it, and help me pick up where I left
off.” Do not start by building separate Notes, Tutor, Explainer, Career, and
Dashboard products.

## The core lesson loop

Every student question should be able to enter the same guided loop:

1. **Understand the need.** Ask what the learner is trying to do, their level,
   and what part is confusing. Use a short diagnostic question when useful.
2. **Explain the idea.** Give a direct answer in clear steps, connect it to what
   the learner already knows, and show sources when the answer depends on supplied
   material or factual references.
3. **Show it.** Put an appropriate visual inside the explanation when it will
   help: a labeled diagram for relationships, a step-through animation for a
   process, a graph for data, or a runnable example for code. The learner should
   not have to leave the answer to discover that visual learning exists.
4. **Let the learner manipulate it.** Offer controls that match the concept:
   next step, pause, reset, change a value, compare cases, or reveal a layer.
   Use a static diagram when interaction adds no learning value.
5. **Check understanding.** Ask one short recall or application question. Let
   the learner answer before revealing a worked solution.
6. **Respond to the evidence.** Identify what was correct, explain one specific
   gap, and offer a hint or a new example. Do not treat time spent or button
   clicks as proof of mastery.
7. **Continue later.** Save the topic, explanation, visual state, attempts, and
   next review. Offer a small spaced review when the learner returns.

Evidence-informed design choices: combine graphics with verbal explanations,
use active retrieval throughout learning, and pair answers with corrective,
actionable feedback. These practices are supported by the [IES practice guide](https://ies.ed.gov/ncee/WWC/PracticeGuide/1/Published) and the [EEF feedback evidence review](https://educationendowmentfoundation.org.uk/education-evidence/teaching-learning-toolkit/Feedback). This evidence does not guarantee that an AI implementation will improve outcomes; the product must measure that with real learners.

## What the student sees

### Home: “Continue learning”

- One prominent next step and a short explanation of why it is next.
- Resume the last lesson, start a new topic, or review something due.
- A small progress summary based on actual practice and recall evidence.
- A clear control to pause reminders and change the plan.

Avoid a wall of statistics, empty day grids, and equal-weight cards for unrelated
AI tools. A dashboard is useful only when it helps the student decide what to do
next.

### Lesson: teacher and visual in one workspace

- A conversation where the learner asks in their own words.
- The answer, worked example, and visual appear together in the lesson flow.
- A compact lesson outline shows where the learner is: question, explanation,
  practice, review.
- Visuals have keyboard-accessible controls, captions, and a text description.
- Follow-up actions are contextual: “show another example,” “make the diagram
  interactive,” “explain this step,” or “quiz me.”

### Student insight dashboard: “How am I doing?”

This is a first-class destination from Home and the lesson workspace. Its job is
to help the learner understand their progress and choose a useful next action.
It is an analysis view, not a wall of decorative counters.

- **Concept map:** group concepts into “Ready to use,” “Still practising,” and
  “Review needed.” Each label opens the evidence behind it: recent recall
  answers, practice attempts, and dates. With too little evidence, say “Not
  enough evidence yet” instead of guessing.
- **Learning trend:** show performance on comparable checks over time. Separate
  first attempts from retries, and show when a review was completed. Do not
  imply that more time in the app means more learning.
- **Strengths and sticking points:** name specific ideas the learner has applied
  successfully and recurring misconceptions that appear in their work. Let the
  learner correct or dismiss an inferred pattern.
- **Retention check:** distinguish “answered correctly today” from “recalled it
  after a delay.” A recent answer is not proof of durable mastery.
- **Next-step recommendation:** give one action with a reason and a direct link,
  such as “Practise list indexing; your last two answers mixed up index and
  value.” The learner can accept, edit, or dismiss it.
- **Plan health:** show what the learner planned, completed, rescheduled, or
  paused. Keep these as planning facts, not a judgment about ability.
- **Controls and explanation:** filter by subject or date, see how each label
  was calculated, and export, correct, or delete the evidence used.

Avoid streak pressure, unexplained mastery percentages, diagnoses, peer
rankings, and predictions of success based on sparse activity data. Student
access, transparency, valid use, and accountability are core learning-analytics
design requirements in [Jisc's code of practice](https://www.jisc.ac.uk/guides/code-of-practice-for-learning-analytics?lang=en).
Research on student-facing dashboards also cautions that showing a dashboard
alone does not guarantee learning gains; test whether its recommendations lead
to useful study actions and better delayed recall ([dashboard meta-analysis](https://www.sciencedirect.com/science/article/pii/S1096751626000461)).

## Visual learning is part of the answer

The answer-generation contract should return structured lesson content, not only
a paragraph plus separate visual buttons. A lesson can contain:

```json
{
  "explanation": [],
  "worked_example": {},
  "visual": {
    "kind": "sequence | graph | comparison | concept_map | simulation",
    "data": {},
    "controls": [],
    "caption": "",
    "text_alternative": ""
  },
  "check_for_understanding": {},
  "sources": []
}
```

Choose the visual based on the content. Validate the structured data and render
it through known components; do not execute arbitrary generated HTML or
JavaScript. Keep the explanation usable if visual generation fails. Complex
animations can load asynchronously, but the student should get an immediate
fallback diagram and a visible status.

## “Live monitoring” should mean coaching with consent

Default live signals should be learning events the student expects: current
lesson, answers submitted, hints used, reviews due, and voluntary check-ins such
as “Are you stuck?” or “Take a break?” The student can pause tracking and see
what is saved.

Do not use a webcam, microphone, keystroke tracking, attention score, or emotion
inference to claim that a student is focused or learning. If schools later need
teacher visibility, design a separate, transparent, consent-based educator view
with minimum necessary data and clear deletion controls. UNESCO's student AI
framework emphasizes human agency, privacy, transparency, and human
accountability; those principles should shape the product from the beginning
([UNESCO framework](https://www.unesco.org/en/articles/ai-competency-framework-students)).

## How I would build it

### Stage 0 — discover the real problem

- Interview students and tutors across a narrow age group and one subject.
- Observe how they currently get unstuck and where they abandon a lesson.
- Test low-fidelity lesson screens, including the inline visual interaction.
- Choose one measurable learning outcome with educators before writing more
  product code.

### Stage 1 — one excellent lesson

- Topic input and supported document input with clear source boundaries.
- Source-grounded explanation, one worked example, and an inline visual.
- A short retrieval/application check, feedback, and retry.
- Save and restore the lesson on another session/device.
- Accessibility, privacy controls, and failure states from the first release.

### Stage 2 — adaptive learning over time

- Record evidence by concept with recency and confidence, not a hidden learner
  personality profile.
- Schedule short reviews from actual errors and successful recall.
- Let learners change difficulty, pace, and reminder preferences.
- Measure delayed recall and transfer to a new example, not just completion.

### Stage 3 — projects and real skills

- Add guided projects with milestones, artifacts, rubrics, and reflection.
- Build a private portfolio from student work and explicit feedback.
- Add role or career plans only after the core study loop is useful and reliable.

### Stage 4 — educator collaboration, if students need it

- Co-design teacher views with schools and learners.
- Share only explicit, relevant learning evidence with the student's knowledge.
- Set retention, access, and deletion policies before any school pilot.

## System design

- **Responsive client:** lesson flow, accessible visual components, local draft
  recovery, explicit loading/error/empty states.
- **Learning API:** accounts, lesson sessions, sources, practice attempts,
  visual jobs, review scheduling, and export/delete controls.
- **Teaching orchestrator:** selects explanation, example, visual type, and
  next check from the learning goal and observed evidence.
- **Source layer:** retrieves from learner-provided material or trusted
  references, tracks provenance, and clearly separates quotes from generated
  explanation.
- **Visual renderer:** validated schemas mapped to deterministic diagrams,
  interactive charts, code examples, or step-based simulations.
- **Evidence store:** append-only attempts and corrections, with a small
  explainable learner model derived from that evidence.
- **Safety and operations:** rate limits, content limits, queue bounds,
  observable failures, migrations, backups, and data deletion verification.

Keep model providers behind a service boundary. The pedagogical contract and
visual component schema should remain stable when a model changes.

## How to know it works

Run real student tasks, not only route tests. For each lesson, record whether the
learner can:

- explain the concept in their own words after the lesson;
- solve a new example without copying the worked example;
- identify which part they still do not understand;
- return later and recall the key idea;
- recover when the model or visual generator fails.

Track task success, delayed recall, hint use, repeated misconceptions, lesson
completion, accessibility failures, and learner trust. Compare a text-only lesson
with the integrated visual lesson for the same concept before claiming the
visuals help. Evaluate the insight dashboard separately: can learners explain
why a concept needs review, choose an appropriate action, and improve on a
delayed check compared with the same lesson without the dashboard?

## Honest view of the current prototype

The existing code has useful pieces—structured explanations, concept cards,
visual endpoints, quizzes, and progress storage—but they are wired as separate
steps. The integrated concept card is now requested after every explanatory
Study notes turn and contains a visual map plus an optional richer generated
visual. Career mode remains a separate workflow. The remaining system is still
a prototype; data contracts and learner outcomes need validation before the
blueprint can be considered complete.

## Implemented slice in this repository (December 2026)

- Every explanatory Study turn now requests a structured lesson concept card;
  each concept includes a visual concept map and can open the existing generated
  diagram or animation. This extraction is a second model-backed request, so it
  adds latency and may consume an additional shared-key quota unit.
- The concept card includes a recall answer and self-rating. Each attempt is
  saved by account and concept, then sent to the tutor for feedback. The learner
  rating is not an AI grade. “Again” schedules one day, “hard” three days, and
  “easy” seven days; repeated easy recall doubles the prior interval up to 30
  days. The dashboard lists due and upcoming reviews and prepares a tutor-led
  recall prompt when the learner selects one.
- When a student uploads material, the learning session stores the excerpt
  actually passed to the explanation flow. The lesson can reveal that exact
  excerpt, labels when no reference was attached, includes it in personal data
  export, and removes it when the lesson chat is deleted. The app still does
  not retrieve and verify external citations.
- “My progress” is a full workspace page, not a popup. When the learner opts in, the
  profile API returns saved evidence counts, dated activity, and a next action
  that cites its evidence basis. Turning the profile off withholds these
  summaries. Per-concept details show the lesson status and up to three saved
  recall answers with the student's self-rating and schedule. They explicitly
  say recall is not independently graded. The unsupported aggregate mastery
  average was removed, and quiz and interview averages remain separate instead
  of being blended into a learner ranking. This remains an evidence history,
  not a validated mastery or retention model.
- The learner can clear saved recall, practice, quiz, and interview score
  evidence from this page. The action turns the evidence profile off and
  preserves lesson material and career plans; it requires explicit confirmation.
- Learners can create account-private study goals with optional target dates,
  edit them, pause/resume them, mark them complete, delete them, and export them. Goals
  remain available when analytics consent is off and survive evidence clearing.
  A goal is planning information, not evidence of ability.
- Home now prioritizes due recall, otherwise offers the latest saved Study
  conversation, and gives new learners a first-lesson action. It uses saved
  session titles and review dates; it does not infer attention or ability.
- Browser trust hardening removes executable content from rendered SVG diagrams,
  accepts only HTTP(S) resource links, bounds visual-generation inputs, and adds
  baseline security headers plus no-store for API responses. These are tested
  regression controls, not a claim that all deployment risks are covered.
- The existing career roadmap, resource completion, quiz attempts, account
  export, and opt-in controls remain the current implementation of the other
  blueprint areas. Web-verified citations, guardian/teacher views, and
  production operations need further work before
  this can be called the complete blueprint.

### Real learner acceptance run

After restarting the backend and serving the updated frontend, sign in as a
test learner with profile consent disabled first. In Study, upload a short
course handout and ask “Explain how a Python `for` loop processes a list, with
a tiny example.” Confirm the answer is followed by a concept map and the source
notice says an uploaded excerpt was used; open its diagram, close it, then write a two-sentence
recall answer and choose “I recalled it with effort.” Confirm the next-review
date is shown, the tutor responds to that specific reasoning, and the chat
survives a reload. In **My progress**, confirm the concept appears under
“Scheduled next.” This checks the lesson-to-recall-to-feedback path, not just
that buttons render. Confirm the dashboard distinguishes first attempts from
retries, the uploaded excerpt appears in the lesson export, and deleting the
test lesson removes its excerpt.

Then open **My progress**, enable the private profile, and complete one roadmap
practice submission and one quiz attempt. Reopen the dashboard: check that
counts and dates correspond to those actual submissions, and that the
recommendation says what evidence it used. Disable consent and verify those
summaries disappear; re-enable it and verify the saved records return. Use a
second test account to confirm it cannot see the first account's dashboard.
Export the test data, use **Clear assessment evidence**, and verify the profile
turns off, assessment answers disappear, and lesson/roadmap content remains.
Create a goal such as "Build a Python portfolio app" with a target date. Verify
it appears with that date, pause and resume it, mark it complete, and delete a
second disposable goal. Repeat with analytics consent off and confirm the goal
still appears; verify export includes goals and clearing assessment evidence
preserves them.
Record any mismatch, response latency, model/provider errors, and whether a
learner can explain the recommendation. Do not claim the learning design is
effective based on this single walkthrough; delayed recall and comparison with
a text-only lesson require a small, consented learner study.
