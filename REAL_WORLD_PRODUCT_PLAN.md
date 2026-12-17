# Zora student application: product plan

## Product promise

Zora should help a student move from a learning goal to demonstrated ability:
choose a goal, study a concept, practise it, get useful feedback, and see evidence
of progress. AI output is a study aid; it must not be presented as verified fact,
guaranteed employment advice, or a substitute for the student's own work.

## Student modules

1. **Account and learner profile** — private account, accessible preferences,
   subject and level, weekly availability, goals, and export/delete controls.
2. **Study workspace** — topic or supported document input, readable notes,
   source attribution, concept map, glossary, and saved sessions that reopen
   across chats and devices.
3. **Practice studio** — short recall questions, worked examples, coding or
   subject exercises, hints that do not reveal solutions immediately, and
   submissions with feedback and retry history.
4. **Learning visuals** — concept-specific diagrams or simulations with
   controls, captions, keyboard support, and a text explanation. Label generated
   previews accurately; do not call a slide deck a video.
5. **Study plan** — adjustable weekly schedule and daily modules. A day is done
   only after its learning activity, practice evidence, and assessment meet the
   stated completion rule. Let students reschedule missed days.
6. **Career pathways** — role skills, transparent resource links, projects,
   milestones, and interview practice. Show whether pricing and availability
   were checked and when; unknown means unknown.
7. **Interview practice** — technical and behavioral tracks, role-relevant
   questions, answer review, coding prompts where appropriate, and a report that
   explains its limits. Browser speech is optional, turn-based transcription.
8. **Progress and portfolio** — a skill graph backed by completed work, quiz
   results, concept mastery, and interview practice. Allow private export and
   student-controlled sharing.

## Required task contract

Every practice task should store its prompt, skill tags, difficulty, expected
evidence, rubric, hints, attempt history, and completion state. Every quiz should
store versioned questions, answer feedback, score, pass threshold, and attempt
date. Student code and uploaded documents are private by default. The interface
must distinguish generated suggestions from curated or externally checked
content.

## Delivery sequence

### Phase A — trustworthy foundations (current priority)

- Enforce ownership on every chat, roadmap, learning session, upload, and
  progress write.
- Make concepts unique per session and restore saved learning sessions.
- Stop claiming links are free or reachable without evidence; return no match
  when the catalogue has no relevant result.
- Validate request sizes and shapes, use generic client errors, and rate-limit
  expensive generation endpoints.
- Add recovery-safe jobs, bounded queues, and observable failure states before
  presenting generated media as ready.

### Phase B — complete learning loop

- Implement persisted practice submissions, quizzes, retries, and day completion
  rules end to end.
- Make roadmap progress derive from all required activities, not resource clicks.
- Add concept-specific visual templates and accessible text alternatives.
- Restore sessions and progress on chat switch, reload, and another device.

### Phase C — useful learner profile and interviews

- Build a consent-aware skill profile from evidence across study, practice, and
  interview modules; correct active/completed counts.
- Separate behavioral interview competencies from technical ones, enforce a
  global question cap, avoid repeats, and retain user-provided resume context
  only with clear controls.
- Keep voice interaction explicitly turn-based until streaming, review, and
  interruption handling exist.

### Phase D — production readiness

- Add operational monitoring, backup/restore, migration checks, abuse controls,
  deployment secrets management, and incident procedures.
- Validate accessibility, privacy retention/deletion, mobile behavior, and
  performance with real student workflows.
- Add automated regression coverage for ownership, data integrity, generation
  failures, learning completion, and cross-device restoration.

## Implementation status (2026-12-17)

The repository contains a Flask backend, SQLite/PostgreSQL adapters, and a
vanilla JavaScript client. The implementation now covers authenticated account
and chat ownership, structured study sessions, saved concept progress, persisted
roadmap practice and quiz attempts, completion rules, specialized visual
templates with text alternatives, adaptive interview tracks, and resource
matching that returns no result when relevance is weak. The student profile is
opt-in and private; an authenticated JSON export and account deletion are
available. Practice retries retain formative feedback, and students can assign
or clear a date for a roadmap day. Visual jobs have a bounded per-process queue,
expose failure states, and stale jobs are marked failed after restart. The UI
describes generated narrated slides accurately and keeps resource pricing and
availability unknown until those details are actually checked.

Additional student workflow and trust improvements include a Home next action
that prioritizes due recall or resumes the latest saved Study chat; editable,
private learner goals; concept evidence details with saved self-rated recall;
separate quiz and interview averages; bounded visual request options; response
security headers and private API no-store behavior. SVG diagrams are sanitized
before DOM insertion, external resource links require HTTP(S), and the visual
viewer no longer loads the unused third-party Mermaid script. These controls
reduce specific risks but are not a substitute for a deployment security review.

These are repository-level implementation claims; automated and manual workflow
checks are still required before release. The following production tasks require
deployment configuration or real-user validation and are not complete in this
codebase alone:

- Configure and exercise database backup, restore, and migration recovery on
  the actual production database. No production database or backup target is
  configured in this repository.
- Connect operational metrics, alerting, log retention, incident response, and
  secret rotation to the deployment environment. The local health route checks
  database readiness only.
- Validate keyboard and screen-reader flows, mobile layouts, data retention,
  and performance with representative student data and devices.
- Define an explicit retention schedule for inactive accounts and uploaded or
  interview material. Account deletion is available, but automatic retention
  windows are not configured.
- Validate persistence across a real second device and browser session. The
  application supports server-side restoration, but that infrastructure path
  must be exercised in the deployment environment.
- Confirm exact page reachability, account requirements, region restrictions,
  and pricing for learning links. The current verifier checks URL syntax and
  publisher domain only.

Do not describe the product as production-ready until these deployment checks
and real student workflows pass.

## Local release validation

On Windows, from the repository root:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest -q
npm.cmd run test:frontend
```

If `python` fails because `.venv\pyvenv.cfg` points to a missing WindowsApps
Python, keep that environment intact and create a verification environment once
Python 3.11 is installed:

```powershell
py -3.11 -m venv .venv-verify
.\.venv-verify\Scripts\python.exe -m pip install -r requirements.txt pytest
.\.venv-verify\Scripts\python.exe -m pytest -q
```

The current agent environment has this broken interpreter reference, so the
backend suite and live Flask behavior have not yet been verified here.

Then use a fresh account in the browser and complete this workflow against the
running backend: confirm Home offers the first lesson for a new learner; after
creating a saved Study chat, confirm it offers that exact latest chat; after a
recall becomes due, confirm Home prioritizes review and starts a prompt for the
due concept. Then create a Python roadmap; open Day 1 and Day 2 and confirm their
topics and practice prompts differ; verify Day 1 has no PostgreSQL resource;
schedule and clear a study date; submit practice work and review its feedback;
retry the practice; submit a weak quiz answer and then a passing answer; confirm
the day remains incomplete until all required evidence is present; switch chats
and reload to verify progress restoration; enable the private profile and
confirm its evidence counts; download the account export and confirm it contains
the saved work but no password hash or login token. Use a second account to
confirm it cannot read or change the first account's roadmap, profile, or export.

Also complete a Study lesson from an uploaded excerpt. Verify the lesson shows
the exact excerpt it used, records a recall answer and self-rating, schedules the
next review, and gives feedback on that answer. Open **My progress** as a page,
not a dialog; inspect the dated attempts and due/upcoming reviews. Turn profile
consent off and confirm the evidence summary disappears while due reviews remain
available. Export, clear assessment evidence, then verify the profile turns off
and the lesson and roadmap content remains. Confirm the cleared answer, score,
and recall rows are absent from the export. Do not wait for an artificial date
advance in production; use the backend test fixture to verify due-date behavior.

From **My progress**, add the goal "Build a Python portfolio app" with a target
date. Edit its title and date, clear the date, pause it, resume it, then mark it
complete. Add and delete a disposable second goal. Verify goals are still
visible with analytics consent off, appear in the account export, and survive
**Clear assessment evidence**.

For production, run backup/restore and migration recovery against the selected
database service, verify alert delivery and secret rotation, and test with the
target mobile devices and assistive technologies before release.
