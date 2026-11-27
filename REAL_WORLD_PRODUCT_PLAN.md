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

## Current implementation boundary

The repository currently contains a Flask/SQLite-or-PostgreSQL backend and a
vanilla JavaScript frontend with account auth, chat, roadmap generation,
structured concepts, visual job endpoints, and interview workflows. Several
parts are prototypes: roadmap quiz/practice completion is not wired through,
visual fallbacks are generic, browser speech is not a live voice agent, and the
shared learner profile is not yet an end-to-end feature. Ship these as limited
features until their complete workflows and ownership checks are in place.
