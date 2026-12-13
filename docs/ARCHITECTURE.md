# Mockingbird architecture

> Current-state guide for version 1.3.0, updated 13/12/2026.
>
> Checked on 13/12/2026 against the 1.3.0 code: HEAD `9613e3c` plus the release commit's version
> bump. Only what changed since 1.2.2 was re-checked. `git diff 431eccc..9613e3c` touches
> `api/main.py`, the new `api/notes.py` and `app/library.py`, the `app/` modules `detour`,
> `direction`, `export`, `report`, `review`, `runner` (the closing reply only), `settings` and
> `transcript`, and the interface. The parts of sections 1, 2.5, 4, 6.3, 7, 8, 9.2, 10, 11, 12
> (the test count), 16 and 17 that describe them were updated. Everything else was not re-read
> for this update and stands as checked against the 1.2.2 code (commit `431eccc`) on 09/12/2026,
> apart from the Stage 3 records kept in section 12 (its module table and 12.1). The turn loop
> was first written up on the Stage 3 working state (base commit `788ac3a`, 29/08/2026).
> Measurements are from when each part was built and were not re-run for this update.

## 1. Purpose in one page

Mockingbird is a locally hosted mock-interview coach for software-engineering roles. It runs a
structured interview, asks bounded follow-up questions, records how each decision was reached, and
produces evidence-backed feedback from the candidate's own words.

The architecture is built around one deliberate constraint: the language model may propose and
phrase a conversational move, but deterministic Python owns consent, pacing, budgets, durable
state, evidence grounding and scoring.

```text
candidate
    |
    v
browser or CLI --> Runner --> deterministic policy and guards --> candidate-visible speech
                      |                    |
                      |                    +--> budgets, focus, intent, phase rules
                      |
                      +--> interviewer model (local or cloud): bounded turn proposal and quotes
                      |
                      +--> closing questions: a document's own sentences, or a decline
                      |
                      +--> local session files --> observations --> arithmetic score --> report
```

This is not a general autonomous-agent loop. `Runner.submit()` is the explicit orchestrator, and
the model's six-action JSON object is advisory input to that orchestrator.

### What is implemented

- Six interview fields (software engineering, data analytics, product management, UX design,
  project management and a general behavioural interview), each from its own template, and a
  planner that produces a plan from a job description or from a stock template at a chosen
  length.
- Field detection with a quoted reason, questions written from the description's uncovered
  duties in fixed slots behind code checks, and the description kept with the plan and every
  interview made from it.
- Text interviews in the browser, and in the terminal through `python -m app.cli`.
- llama-server integration with structured output, enum posteriors, timing and health checks.
- Exact-identity, Qwen3-4B-Instruct-2507 runtime with a measured 35-word speech cap.
- Deterministic consent, refusal, clarification, repetition, speech and budget controls.
- Focus-aware creative probing, hypothetical-design tense repair and one action-locked
  speech-only repair before template fallback.
- Candidate-question routing that keeps questions out of answer evidence.
- Per-answer background observation extraction for live pacing.
- Offline grounded extraction, deterministic scoring and plain-text reporting.
- Append-only decision records, transcript/session snapshots and provenance.
- A curated question bank over a closed competency vocabulary, model-generated questions
  that stay unaskable until a person approves them, and a plan review surface.
- Replay, calibration, transcript, planning and report harnesses under `tools/`.
- A voice channel: one WebSocket carries microphone PCM up and synthesised speech down, the
  interviewer speaks its own lines, tap-to-talk records the answer, and a barge-in cuts the line
  where the candidate cut it and keeps the remainder struck through rather than deleting it.
- Speech recognition read in slices *while the answer is still being given*, so the wait after
  the candidate stops is about 2 s rather than the ~18 s a single pass over a long answer costs.
  The transcript lands in an editable box and is never scored without the candidate seeing it.
- Each answer's recording named on the turn it belongs to, so a report can find one answer's
  audio instead of matching timestamps against a directory of them.
- Fluency measured from the waveform at report time: syllable nuclei, speech and articulation
  rate, pauses at a 200 ms floor, mean length of run, pitch and intensity, and words per minute
  when a transcript is present. Reported as observation and never as a score contributor.
- Playback of the candidate's own answers in the report, with every pause drawn on the track
  and the longer ones offered as seek targets.
- A cap on how long one press-to-talk turn may run, so a microphone left open ends the turn
  the normal way instead of recording until something else stops it.
- Live mode, FR-26's opt-in beside tap-to-talk: the microphone opens when the interviewer
  finishes, the server ends the answer after a pause the candidate chooses (Silero VAD through
  sherpa-onnx, silence length only), and the transcript is sent without a press. Half-duplex,
  so the candidate's voice never interrupts the interviewer and no false-barge-in guard is
  needed; any pause long enough to be the end is read at once, so its cost lands inside the wait.
- Progress across interviews: the same criteria laid out for every session that has been read,
  with the denominators kept and deliberately no trend line -- the scores are a model reading
  and how far two readings of one interview drift has not been measured.
- The storage disclosure and a working delete. The history page names the real directory, the
  interview and recording counts and the size, and whether anything leaves the machine --
  that last derived from the provider in use, so 9.5's cloud port changes the wording rather
  than making a hardcoded reassurance false. Deleting an interview removes its recordings
  with it, and the running interview is refused.
- A cloud provider port (1.1.0): `CloudClient` beside the local `LlamaServer`, over any
  OpenAI-compatible API (OpenAI, OpenRouter, Gemini, Groq), chosen in Settings for a whole
  interview and recorded on it. A report is built by the recorded provider unless the candidate
  explicitly switches. The key is DPAPI-encrypted and never returned; usage and cost are counted
  per session by a `Metered` wrapper.
- Running without an NVIDIA GPU (1.1.0): a first-run setup page, llama.cpp's CPU build, LFM3
  hearing on the processor behind a speed check, and Piper speaking.
- Six voices (1.1.0): LFM3 female and male, and four Piper voices in-process through
  sherpa-onnx, chosen and previewed in Settings and recorded per session.
- Correction after the interview (1.1.0, FR-31): each spoken answer reviewed against its
  recording before the first report, corrections kept in `corrections.json` and laid over the
  answers only for scoring.
- Comparing two interviews from their reports, Markdown export, and cloud-written example
  answers for the weakest responses (1.1.0).
- A release workflow that builds a draft GitHub release from a version tag (1.1.0).
- Questions the candidate asks at the close, answered from documents (1.2.0, read whole since
  1.2.2): the plan's role notes when it has them, then the plan and `config/about.md`. Only a
  quote found in one passage is spoken, as that passage's own sentences; anything else is
  declined (section 6.3).
- A hold check (1.2.0): a reply that only buys time, such as "Let me think", gets "Take your
  time." and no follow-up is spent (section 6.2).
- The follow-up floor (1.2.0): a first answer that says only "we", or only claims an outcome,
  gets one follow-up even when the model chose to move on (section 6.8).
- Extract first on outcome turns (R5, 1.2.2): an outcome given in this very answer is extracted
  before the decision, so it is not asked for again (section 6.4).
- Atomic JSON writes: the session files, the live snapshot, settings and the saved plan are
  written beside their target and swapped in, so a reader never sees half a file (section 9.2).
- A closing that stays open for a "should I" question or a request to repeat (1.2.3): only a
  repeat request, a request to move on or a stop counts as having nothing to ask, and a repeat
  request hears the closing question again (section 6.3).
- The plan library (1.2.4): plans kept to reuse, one file each in `data/plans/`, opened on the
  plan page or started directly. Saving freezes the questions a model wrote, so every reuse asks
  the same reviewed set. A plan exports as a file, with the job description and the role notes
  each optional, and imports as a new library plan (`app/library.py`).
- The Signal redesign (1.2.4): one navigation bar, a plum side column on the paper pages, a
  report read one question at a time, and shared `Dropdown`, `ActionMenu` and `Hint` controls
  (section 4.2).
- Role notes written on the plan page (1.3.0): up to 1,000 words, typed in or added from a PDF,
  a Word .docx or a text file (`api/notes.py`), and checked in the box before they are saved.
  They are kept across a field switch and with the plan in the library, and the cloud
  acknowledgement names them (version 2, since 1.2.4). The closing reads them without list
  markers, answers a question about money only with a sentence that holds an amount, and names
  the section it quoted in History and the HTML export (section 6.3).

### What is not implemented

- A semantic turn detector. 11.7 planned Smart Turn v3 for live mode; replayed over recorded
  answers it called 7 of 10 mid-answer pauses finished, so the end is decided by silence length
  alone. Tap-to-talk stays the default for the reason 12.6 gives: a false cut truncates the
  answer being scored.
- Voice barge-in in live mode. The talk button and Space still cut the interviewer off.
- Correcting a live-mode transcript before it is sent. Live mode sends what it heard; the
  correction happens after the interview, before scoring (FR-31, D10), because editing during a
  scored interview is ruled out (FR-35).
- A provider per path (FR-38 in full). One provider holds a whole interview.
- The pre-flight audio wizard: loop-back test, device picker, empirical echo detection and a
  persisted choice. The permission gate explains before it prompts; the rest is not built.
- Word-level alignment, and so seeking to a word in the transcript. Playback seeks to pauses,
  which are known exactly; a position guessed from word count would land ten seconds out on a
  ninety-second answer and play the wrong sentence under a cursor that looks precise.
- Validation of the mid-clause pause heuristic against annotated speech. The syllable method
  carries a published 85-90% agreement; the pause classifier carries nothing of the sort.
- A hosted service. The web interface runs only on this machine, on `127.0.0.1`.
- Answers to the candidate's own questions mid-interview. They are deferred with "Noted --
  let's finish this one first."; only the closing phase answers questions.
- The report `rules` stamp (V1.3 D5), deferred on 03/12/2026. A cached report is rebuilt when a
  file beside it is newer, not when a scoring rule changes (section 10).
- Durable command serialisation, idempotency or event replay. `_LIVE_LOCK` makes requests take
  turns inside one process, and nothing more (section 13).
- A general agent framework. This is intentionally not planned as the next step.

## 2. Architectural principles

### 2.1 The model proposes; Python decides

The normal turn model returns a schema-constrained object with four required fields:

| Field | Meaning | Final authority |
|---|---|---|
| `act` | Proposed action: `advance`, `probe`, `reask`, `clarify`, `skip` or `end` | Python may preserve, downgrade, upgrade or replace it |
| `say` | Proposed next sentence | Guards may strip, shorten, regenerate or replace it |
| `ok` | Whether the current reply fully answers the question | Recorded only; no guard has read it since the move to qwen, and Python decides pacing |
| `ask` | Candidate question copied verbatim, otherwise empty | Grounded against the utterance before use |

Python alone owns the consequences of an action. It verifies stop and skip intent, constrains
follow-ups, decides when evidence is complete, records the transition and updates durable state.

When a final probe is empty or misses the requested focus, a separate speech-repair schema exposes
only `say`. The second response therefore cannot re-decide `act`, `ok` or `ask`; Python retains the
already resolved action and accepts the wording only after deterministic length, focus, repetition
and single-question checks.

### 2.2 Extract facts, then score them

The model is not asked whether an answer was good. It is asked to quote concrete parts of the
answer. Behavioural and technical answers use `situation`, `action` and `result`. The design answer
uses `approach`, `alternative`, `tradeoff` and `failure_mode`.

Every returned quote is checked against the candidate's answer. Ungrounded or very short quotes
are dropped. Three further observations are deterministic text checks: first-person language,
specific figures and measurement language. `app/score.py` then converts those observations into
criterion booleans and totals using ordinary arithmetic.

The boundary is important:

```text
model-mediated reading                  deterministic calculation
----------------------                  -------------------------
find a situation quote     --------->   sets_context = bool(quote)
find an action quote        --------->   describes_action = bool(quote)
find a result quote         --------->   states_outcome = bool(quote)
                                             |
regex facts ------------------------------->|--> per-criterion totals
```

Design observations are described but intentionally not scored. Mentioning a topic is not reliable
evidence that the candidate reasoned about it well.

### 2.3 Live and assessment channels are separate

Only `runner.live_view()` is intended for the candidate-facing channel. It contains speech,
question progress and completion status. It excludes `ok`, posteriors, guard names, score fields and
other assessment signals that could change how a candidate answers. The browser's
`_session_state` (section 3) follows the same rule.

### 2.4 A question is asked only if a person wrote or approved it

FR-2 allows the model to write questions and FR-6 requires every scripted question to be asked
verbatim. Both hold only while the text has been read by someone, so a question carries a
`source` -- where the text came from, which never changes -- and a `status`, which is whether
it may be asked at all. Generation produces `proposed`, only approval changes status, and both
selection and review refuse anything unapproved. Approving never rewrites `source`, so a
generated question stays marked as one for good. The shipped bank is read-only to the app;
approved generated questions live in `data/bank_local.json`, merged at load, so an upgrade
cannot replace them.

The competency vocabulary is closed for the same reason `rubric_criteria` is validated at
load: a planner free to invent a name produces a tag nothing matches, and the failure is
silent -- a competency the description asked for simply never appears in the plan.

### 2.5 Local-first and standard-library-only runtime

The text interview requires Python 3.12 but has no third-party runtime dependencies. It uses
`asyncio`, `urllib`, `json`, dataclasses and local files. The browser needs the `web` extra
(FastAPI, uvicorn, and pypdf, which reads role notes from a PDF in `api/notes.py`) and speech
needs the `voice` extra; pytest and research dependencies are optional. The cloud port keeps to the same rule: `CloudClient` speaks HTTPS through `urllib`,
and the key is encrypted through Windows DPAPI with `ctypes`, so cloud mode adds no dependency
either.

The external processes are up to three `llama-server` instances, started together by
`python -m app.servers`: the language model on `http://127.0.0.1:8091`, the voice on 8092 and
the embedder on 8093, which always runs on the CPU. `servers.plan(mode)` picks them: local mode
starts all three. Cloud mode starts no language model: it starts the embedder, plus the voice
on a card that can hold it, or on the CPU when answers are spoken.

## 3. Runtime topology

```text
Process A: terminal application                    Process B: llama-server (qwen)
-----------------------------------------------   -------------------------------
app.cli                                            exact alias and model file
  preflight ------------------------------------> /props
  canary ---------------------------------------> /v1/chat/completions (timings)
  warm prompt cache ----------------------------> /v1/chat/completions
  Runner.submit()
    decide structured turn ---------------------> /v1/chat/completions + logprobs
    background observation ---------------------> /v1/chat/completions
    refresh completed-question history --------> /v1/chat/completions
  local persistence
    data/sessions/<session-id>/
```

The browser surface adds one process and changes nothing below it:

```text
Process C: browser                Process D: uvicorn                 Process B: llama-server
-------------------------------   --------------------------------   --------------------
SvelteKit SPA (adapter-static)
  fetch /api/... --------------->  api.main
                                     _guard -> app.* domain calls --> as Process A above
                                     resume.write(data/live_session.json)
  GET /, /_app/*, /fonts/* ----->  static host over ui/build
```

In cloud mode Process B is the vendor's OpenAI-compatible API. There is no server to inspect, so
the preflight and the canary are skipped and the first call is the check.

The API is a layer over the runtime, never a parallel implementation of it. `app/` imports
nothing from `api/`, with one exception: `app/launch.py`, the installed entry point, imports
`api.main` inside `main()` to serve it under uvicorn. Nothing on the interview path imports
`api/`, and the text path stays standard-library-only, so the same Runner runs a terminal
interview. The terminal passes it no detour corpus and no embedder, so there a closing question
is noted rather than answered (section 6.3) and the checks that use the embedder fall back to
what they do without it.

The HTTP layer owns three things the terminal did not need:

- mapping domain refusals onto status codes in `_guard` (`SetupRequired` to 409,
  `ProviderError` to 503, `ValueError` and `IndexError` to 400, `KeyError` to 404);
- carrying the Runner between stateless requests through `app/resume.py`. `_LIVE_LOCK` makes
  start, answer and leave take turns, and `_PENDING` holds an extraction still in flight until
  the next answer folds it in. A failed answer leaves the snapshot as it was, so it can be sent
  again;
- deciding what the candidate is allowed to see.

That last one is an invariant, not a preference. `_session_state` builds the live payload by
listing the fields it will send rather than by removing the ones it will not, so `ok`, the guard
names and the posterior cannot reach the interview surface even by accident. Section 12's rule
that no assessment appears mid-session is therefore enforced at the boundary, and the page could
not render a judgement if it tried.

It also owns one latency concern the terminal never had. `app/cli.py` prefills llama.cpp's
prefix cache before asking the first question; the browser did not, so every interview in the UI
ran turn 0 cold. `_warm()` now fires that same warm-up from `session_start` and deliberately does
not await it: the delay it removes is the one *after* the candidate has spoken, and they spend
far longer composing a first answer than the warm-up needs, so it finishes inside time that was
being spent anyway. Awaiting it would only move the same wait onto the button that starts the
interview. Measured on qwen with this contract, the warm-up costs 411 ms against a cold cache
and 43 ms against a warm one, so it takes roughly 370 ms off the candidate's first answer.
Failures are swallowed, because it is an optimisation and a genuinely unreachable model is
already reported by the real call.

`127.0.0.1` is intentional. Using `localhost` previously attempted IPv6 before IPv4 and added a
large client-side stall that server timing could not see.

The provider port uses two endpoints:

- `/v1/chat/completions` supplies structured output, token log probabilities, and the server's
  own `timings`, which the canary reads.
- `/props` supplies the alias and the model file, both checked to verify the exact product model.

Every turn sends a 1.1 repeat penalty, the default of the runtime every measurement behind the
contract was taken on; `llama-server` defaults to none. With it, decisions matched on 176 of 178
fixtures and real answers, and the remaining wording differences were near-ties.

## 4. Component map

### 4.1 Runtime modules

| Module | Responsibility | Main inputs | Main outputs |
|---|---|---|---|
| [`app/cli.py`](../app/cli.py) | Terminal entry point, preflight, warm-up and interview loop | Plan path, stdin, the model server | Candidate speech and session paths |
| [`app/runner.py`](../app/runner.py) | Owns the turn loop, precedence, state transitions and dispatch | Candidate utterance, plan, provider, state | `TurnOutcome`, persisted turn |
| [`app/contract.py`](../app/contract.py) | Normal turn and speech-only repair schemas, prompts and severity utility | Current question, answer, summary | Structured model request |
| [`app/provider.py`](../app/provider.py) | The provider port: `LlamaServer` (llama-server transport, metrics, posteriors, exact model identity) and `CloudClient` (OpenAI-compatible vendors, per-model capability profiles, rate-limit retries, keys redacted from errors); `current()` from Settings, `for_session()` from the record, `Metered` usage | System/user prompts and schema | `Completion`, `ProviderError` or `SetupRequired` |
| [`app/settings.py`](../app/settings.py) | `data/settings.json`: interviewer mode, vendor and model, the versioned acknowledgement (version 2 since 1.2.4, which names the role notes, so anyone who agreed to version 1 is asked again), voice, first-run setup and the hearing check | Settings page writes | Validated settings |
| [`app/secret.py`](../app/secret.py) | The cloud API key, encrypted with Windows DPAPI through `ctypes`; outside OneDrive for a source checkout | A key from the Settings page | Ciphertext on disk; the key only to the provider |
| [`app/hardware.py`](../app/hardware.py) | Which NVIDIA GPU there is (`nvidia-smi`) and whether it can hold the local model or the voice | The system | Memory in MiB, or none |
| [`app/servers.py`](../app/servers.py) | Starts the `llama-server` processes with their measured flags, on the GPU or the CPU build; `python -m app.servers` | Model files under `models/`, the chosen mode | Servers on 8091, 8092 and 8093 |
| [`app/download.py`](../app/download.py) | First-run downloads in groups (core, local, voice, cuda, cpu, one per Piper voice): every model and runtime pinned to an exact revision and SHA-256; Parselmouth from PyPI, hash-pinned | Network, or local copies via `--from` | Files under `models/` and `runtime/` |
| [`app/supervisor.py`](../app/supervisor.py) | Downloads and server starts in the background, behind the setup page; imported only by the launcher | The chosen mode | Progress for `/api/setup` |
| [`app/launch.py`](../app/launch.py) | What the installed shortcut runs: serve the app at once, send a first start to `/setup`, then get the chosen mode ready | An install folder | A running app; closing the window stops it |
| [`app/intent.py`](../app/intent.py) | Clause-aware control parsing | Candidate utterance | stop, continue, skip or unclear |
| [`app/direction.py`](../app/direction.py) | Separates candidate questions from answers, spots a reply that only buys time (`is_holding`), and in the closing tells a question from a request to hear the line again (`asks_anything`, `asks_to_repeat`) | Candidate utterance | Role decision, optional answer prefix, a hold, or a repeat request |
| [`app/detour.py`](../app/detour.py) | The candidate's questions at the close: role notes read whole, a keyword check that only declines `[cannot answer]` sections, then the plan and `config/about.md` read whole; a quote is spoken only when `observe._grounded` finds it in one passage. List markers are dropped and each item ended as a sentence (`_item`), and a question about money takes a notes quote only when it holds an amount (`asks_amount`) | The question and `corpus(plan)` | That passage's own sentences and a citation, or None to decline |
| [`app/guards.py`](../app/guards.py) | Validates model proposal and sanitises speech | Raw model JSON and utterance | `Guarded` effective proposal |
| [`app/focus.py`](../app/focus.py) | Chooses and classifies request types; names what a first answer still owes (`floor`); supplies session-distinct and design-safe fallbacks | Answer, criteria, used focuses | Focus instruction, classification, floor or fallback line |
| [`app/budget.py`](../app/budget.py) | Per-question allowance and shared overflow pool | Phase cap, pool and progress | `Allowance` |
| [`app/fields.py`](../app/fields.py) | The closed set of interview fields, read from `config/fields.json` | Field id | `Field`: label, template, prompt arm, kinds, case follow-up, lexicon |
| [`app/bank.py`](../app/bank.py) | Curated questions over a closed competency vocabulary; the approved/proposed gate | Bank file | `Bank`, or a load error naming what is wrong |
| [`app/planner.py`](../app/planner.py) | Reads a description into cited competencies; selects, generates and assembles a plan | Description text or a stock kind, and a `Bank` | `JobSpec`, a proposed `Question`, or an `Assembled` plan |
| [`app/review.py`](../app/review.py) | The operations a person performs on a plan before it runs, including the role notes (`set_notes`: at most 12,000 characters, `NOTES_CAP_CHARS`, beside the 1,000-word cap; `plain_letters` turns typeset ligatures U+FB00 to U+FB06 into letters so a quote can match), the bank questions a round could hold, the plan as saved (`reviewed_plan`) and its link to a library plan (`linked`). A question the library froze is not replaced (`replaceable_row`) | `Draft` and one edit | A revalidated `Draft` |
| [`app/library.py`](../app/library.py) | The plan library (1.2.4): one JSON file per plan in `data/plans/`, swapped in whole; save as new or over the plan it came from, rename, duplicate, delete, mark used. Saving freezes the questions a model wrote. Export is the library file itself, with the job description and the role notes each optional (no description also drops the quoted duties); import takes a `mockingbird-plan` file of at most 2 MB and version 1 as a new plan with a new id | The draft's reviewed plan and a name, or an exported file | Library records, the list of entries, an export's file name and text |
| [`app/history.py`](../app/history.py) | Maintains a short summary of completed questions | Closed questions and answers | Prompt history |
| [`app/result_check.py`](../app/result_check.py) | Conservative pacing-only result check | Extracted result quote | Whether text states change/completion |
| [`app/session.py`](../app/session.py) | Plan validation (including the 1,000-word cap on role notes), state types and local persistence; `write_atomic` swaps each JSON file in whole | Plan and `SessionState` | JSON/JSONL session files |
| [`app/provenance.py`](../app/provenance.py) | Best-effort reproducibility snapshot | Git, Python, model metadata | Revision, contract and environment fields |
| [`app/observe.py`](../app/observe.py) | Grounded quote extraction and observation cache | Completed answers and shape | `Observation` objects |
| [`app/embed.py`](../app/embed.py) | OPTIONAL local sentence similarity for probe de-duplication; returns None when the embedding model is absent | Two probe texts | Cosine similarity or None |
| [`app/score.py`](../app/score.py) | Deterministic criterion arithmetic | Observations and criteria map | `QuestionScore` and `Report` |
| [`app/report.py`](../app/report.py) | Evidence-led candidate feedback: `build` makes sections of typed blocks, with the field template's advice, its `advice_priority` order and the case wording; `to_text` prints them, `from_text` reads an old cached text back; `about` reads what the interview was made from (field, questions written from the description, the description, and since 1.2.4 the library plan's name) from its snapshot each time it is served | Scores, observations, close reasons, the plan snapshot | The report's structure, its plain text, and `about` |
| [`app/corrections.py`](../app/corrections.py) | Answers corrected after the interview: `corrections.json` holds only changed answers with their originals, laid over the answers for scoring; a correction whose original moved is skipped | Session record, edits | The answers as scored, and the list of changes |
| [`app/compare.py`](../app/compare.py) | Two interviews side by side from their reports as scored; questions paired by wording, except that a question written from a description pairs only within its own plan; a note when the plans or fields differ | Two reports and session records | Criteria, questions and delivery for both, each side's field |
| [`app/examples.py`](../app/examples.py) | Example answers for up to three of the weakest scored responses, written by the cloud model under a strict schema; `examples.json` | A report, the cloud provider | Labelled examples, never scored |
| [`app/transcript.py`](../app/transcript.py) | The interview line by line from `transcript.json`: each question once, then its answers (with any correction beside what was heard) and the interviewer's replies; the dialogue only, no decision fields apart from the document a closing reply quoted (`_source`, read from its `detour-source:` guard, 1.3.0) | Session record, transcript turns, corrections | Lines for History's Transcript view, the question review and the HTML export's "what was said" |
| [`app/export.py`](../app/export.py) | One interview as a self-contained HTML file, a JSON sidecar, or Markdown, each naming the field, the library plan it came from, the questions written from the description with their duties, and the description itself; the HTML labels a closing reply that quoted a document "Interviewer, quoting <source>" | Report, session record, transcript | The file |
| [`app/depth_signals.py`](../app/depth_signals.py) | Regex facts used by focus and observations | Answer text | Depth-signal booleans |
| [`app/resume.py`](../app/resume.py) | Carries a live Runner between processes; `FIELDS` is the guarded list a test compares against the Runner's own attributes | `Runner` | Self-describing snapshot, including the plan |
| [`app/audio.py`](../app/audio.py) | PCM framing, the voice wire protocol, and where to cut a growing answer so a slice ends in a pause | Wire frames, raw samples | Frames, `Utterance`, `Speech`, the heard/unheard split |
| [`app/speech.py`](../app/speech.py) | The TTS port: the chosen voice from `config/voices.json`, LFM3-Audio where its model is on a GPU and Piper otherwise; records which voice spoke and why | A line to say | Float32 mono at the engine's rate |
| [`app/piper.py`](../app/piper.py) | The Piper voices, in-process through sherpa-onnx's VITS, one loaded speaker per process | A line to say | Float32 at the voice's own rate |
| [`app/listen.py`](../app/listen.py) | The ASR port: a protocol onto LFM3-Audio, one slice at a time | A slice of speech | Verbatim text |
| [`app/lfm3.py`](../app/lfm3.py) | LFM3-Audio-2B through one resident `llama-server` on `127.0.0.1:8092`: recognition over `/v1/chat/completions`, speech over `/tts`; started by `app/servers.py` | Audio slices, lines | Text, 24 kHz float32 |
| [`app/endpoint.py`](../app/endpoint.py) | Live mode's endpointer: Silero VAD windows, speech spans, and the pause that ends an answer | 16 kHz frames as they arrive | Ended or not, where the current pause began |
| [`app/delivery.py`](../app/delivery.py) | Fluency from the waveform: syllables, rates, pauses and where they fall. Observation only (FR-36) | Answer samples, optionally a word count | `Delivery`, or the reason it could not be measured |

`audio.py`, `speech.py`, `listen.py`, `lfm3.py`, `endpoint.py` and `delivery.py` are the one place `app/`
reaches past the standard library, and they need the `voice` extra. Nothing on the text path imports them, so a text
interview still runs on the standard library alone -- `tests/test_nfr.py` enforces that in a
subprocess rather than trusting the claim.

### 4.2 The browser surface

| Area | Role |
|---|---|
| [`api/main.py`](../api/main.py) | The HTTP layer: plan, review, session, report, answer-audio, progress, storage-disclosure and delete endpoints; settings, key, setup and voices; corrections, the transcript, compare, examples and the HTML, JSON and Markdown exports; the domain-refusal mapping, and the static host for `ui/build`, which answers an unknown `/api/` path with a JSON 404 rather than the app shell. Since 1.2.4 the plan library under `/api/library` (list, save or update, open, use, rename, duplicate, delete, export, and import as the raw body) and `GET /api/bank` for "Add from the bank"; an interview started from a library plan marks it used. Since 1.3.0 `PUT /api/plan/notes`, `POST /api/notes/extract` (the file as the raw body, its name in the query, nothing saved), `notes_cap` in the plan state, and role notes kept when the field is switched |
| [`api/notes.py`](../api/notes.py) | Role notes read from a file for the notes box (1.3.0): `extract(name, data)` takes .txt, .md and .markdown as text; .docx through `zipfile` and `ElementTree` (paragraphs, Title and Heading styles as Markdown headings, numbered and bulleted paragraphs as "- " items, tables as " \| " rows); and PDF through pypdf, at most 40 pages, where `pdf_headings` and `pdf_lists` mark headings and unbulleted list lines the PDF does not mark. Files over 10 MB, .doc files, password-protected PDFs and PDFs with no text layer are refused with a sentence saying what to do instead. It lives in `api/` so `app/` stays standard library |
| [`api/origin.py`](../api/origin.py) | Refuses a state-changing request, and the voice socket, when its `Origin` is another site's; the key endpoint also requires a custom header |
| [`api/voice.py`](../api/voice.py) | The voice socket at `/api/voice`. Control is JSON, audio is raw int16. Speech is streamed in a task so the receive loop stays free, because a barge-in that cannot be heard until the agent stops talking is not a barge-in |
| [`ui/static/worklets/mic-capture.js`](../ui/static/worklets/mic-capture.js) | Captures at the device rate and resamples to the 16 kHz the recogniser wants, with an anti-alias filter, off the main thread |
| [`ui/src/lib/audio/transport.js`](../ui/src/lib/audio/transport.js) | The browser half: capture, the monotonic playback cursor that keeps bursty delivery inaudible, barge-in, and device changes |
| [`ui/src/lib/audio/voice.svelte.js`](../ui/src/lib/audio/voice.svelte.js) | The phase machine the interview reads: off, idle, listening, tail, reading, thinking, speaking |
| [`ui/src/lib/VoiceBar.svelte`](../ui/src/lib/VoiceBar.svelte) | The control strip. The state indicator and the talk control are one object, every state carries a text label, and the label is the `aria-live` target |
| [`ui/src/lib/Progress.svelte`](../ui/src/lib/Progress.svelte) | Criteria across the interviews that have been read. Reads cached reports only, because scoring one is a minutes-long model pass; says how many have not been read |
| [`ui/src/lib/Playback.svelte`](../ui/src/lib/Playback.svelte) | Answer playback in the report. One audio element for the whole list, so starting one answer stops the last; pauses drawn on the track and the longest offered as jumps |
| [`ui/src/lib/theme.css`](../ui/src/lib/theme.css) | Every design token, in the Signal palette since 1.2.4. Two rooms, `document` and `studio`, selected by `data-room` on the root element; components read role tokens only, never the raw scale |
| [`ui/src/lib/live.svelte.js`](../ui/src/lib/live.svelte.js) | Whether a session is on air and at which question, shared by the header and the interview so the header's Resume link never lags a request behind; also the interviewer mode and the report last opened |
| [`ui/src/lib/Header.svelte`](../ui/src/lib/Header.svelte) | The one navigation bar (1.2.4): Plan, Library, Interview, Report, History and Settings, cut to Plan, Interview and Report while an interview runs, with a Resume link or the interviewer mode on the right |
| [`ui/src/lib/Dropdown.svelte`](../ui/src/lib/Dropdown.svelte), [`ActionMenu.svelte`](../ui/src/lib/ActionMenu.svelte), [`Hint.svelte`](../ui/src/lib/Hint.svelte) | The shared controls (1.2.4): option lists, a popover menu of secondary actions, and a short explanation on hover, focus or click, each placed by `position.js` |
| [`ui/src/lib/QuestionReview.svelte`](../ui/src/lib/QuestionReview.svelte) | The report read one question at a time (1.2.4): a question list (`QuestionList.svelte`) beside Evidence, Transcript and Delivery tabs. The transcript shows a correction beside what was heard and, since 1.3.0, the document a closing reply quoted; `AnswerClip.svelte` plays one answer with bars drawn from its recording |
| [`ui/src/lib/SignalWave.svelte`](../ui/src/lib/SignalWave.svelte) | The wave on the plan page, in the interview and in the voice bar: rose gold for the interviewer, coral for the candidate, and still when reduced motion is set |
| [`ui/src/routes/+page.svelte`](../ui/src/routes/+page.svelte) | Plan, as a numbered running order with per-phase durations taken from `planner._per_question`; Save to library, or Update for a plan opened from it. Since 1.3.0 the Role notes box after the plan: Save notes, Add a file or drop one (its text added under a `# From <file>` heading, to check before saving), a word count against 1,000, a line in cloud mode saying the notes go to the provider, and a prompt before leaving with unsaved notes |
| [`ui/src/routes/library/+page.svelte`](../ui/src/routes/library/+page.svelte) | The plan library (1.2.4): each saved plan with its field, question count, whether it holds a description and notes, and when it was last used; Start interview, Open in plan (Start asks first when it would end a running interview, Open when it would replace unsaved edits), Rename, Duplicate, Export with the description and the notes each optional, Delete, and Import plan |
| [`ui/src/routes/session/+page.svelte`](../ui/src/routes/session/+page.svelte) | The interview. Renders dialogue and nothing else; Leave ends it early through `/api/session/leave`, which needs no model, keeps what was answered and unlocks Settings |
| [`ui/src/routes/history/+page.svelte`](../ui/src/routes/history/+page.svelte) | Past sessions with their field, and the report laid out from its structure (sections of typed blocks) plus the rubric as data and `about` (the field, the questions written from the description, the description on request); a Transcript view of every line in order; the review of what was heard, example answers, and the "Compare two" selection. Since 1.2.4 a report is read one question at a time in `QuestionReview`, with an Overview of the whole report, and an interview from a library plan names it; since 1.3.0 a closing reply that quoted a document says "Quoting <source>" |
| [`ui/src/routes/history/compare/+page.svelte`](../ui/src/routes/history/compare/+page.svelte) | Two interviews side by side, with each side's field and the questions written from a description marked |
| [`ui/src/routes/settings/+page.svelte`](../ui/src/routes/settings/+page.svelte) | The interviewer (local or cloud, key, acknowledgement, connection test), the voice picker with previews, and speech recognition; locked while an interview runs |
| [`ui/src/routes/setup/+page.svelte`](../ui/src/routes/setup/+page.svelte) | The first start: what GPU was found, the choice of mode, and download progress |
| [`tests/test_theme.py`](../tests/test_theme.py) | Parses `theme.css` and fails when any text token drops below 4.5:1 on the ground it is used on |

The design carries the product's own separation rather than decorating it. Since the Signal
redesign (1.2.4) the plan, library, report, history and settings pages share warm paper with a
plum side column, and the interview turns the whole screen to a dark studio ground, so which
room you are in is visible before you read a word. Colour is load-bearing and rationed: coral
and red mark recording and the action to take, amber means proposed and not yet approved, and
nothing signals quality anywhere, because a green tick beside an answer would be an assessment
leaking into a surface that must not carry one.

### 4.3 Configuration and tools

| Area | Role |
|---|---|
| [`config/interview_swe_general.json`](../config/interview_swe_general.json) | Current plan, phases, question text, caps, focus ladders and rubric metadata. Also the template every generated plan takes its phase configuration from |
| [`config/question_bank.json`](../config/question_bank.json) | Curated questions, the closed competency vocabulary and the phase each competency belongs to; each competency and question is `shared` or belongs to one field, and each competency names its O*NET work activities |
| [`config/fields.json`](../config/fields.json) and `config/interview_<field>.json` | Each field's label, template, prompt arm, stock kinds, O*NET occupations and importance ranks, case follow-up and lexicon; each template's phases, rubric, advice and advice order |
| [`config/about.md`](../config/about.md) | How Mockingbird works, for the questions asked at the close; a heading that ends in `[cannot answer]` marks a section that only declines |
| [`config/cloud_models.json`](../config/cloud_models.json) | The measured cloud models, each with its gate results, latency and date |
| [`config/voices.json`](../config/voices.json) | The voice catalogue: engine, licence, the non-commercial flag, package URL, SHA-256 and size |
| [`installer/release_notes.py`](../installer/release_notes.py) and [`.github/workflows/release.yml`](../.github/workflows/release.yml) | The release workflow and its tag check and notes: a draft release with the installer, from a `v<version>` tag |
| [`tools/plan_review.py`](../tools/plan_review.py) | Terminal surface for planning and review; a command per action with disk state, so each step is its own process |
| [`tools/live_candidate.py`](../tools/live_candidate.py) | Turn-at-a-time human-driven harness with disk state; least scripted drift |
| [`tools/stage2_report.py`](../tools/stage2_report.py) | Offline extraction, scoring and report generation |
| [`tools/render_transcript.py`](../tools/render_transcript.py) | Human-readable transcript page |
| [`tools/render_report.py`](../tools/render_report.py) | Rendered report output |
| [`tools/probe_audit.py`](../tools/probe_audit.py) | Audits session decision records as retained, repaired or substituted speech with transformation diagnostics |
| Private ignored harnesses | Historical `stage1_*`, `tier1_*` and `tier2_*` experiments kept locally for development evidence |

## 5. Session start, end to end

`app.cli.run()` establishes the runtime in this order:

1. Take the interviewer chosen in Settings from `provider.current()`: the local `LlamaServer`
   for the exact alias `qwen3-4b-instruct-2507`, or a `CloudClient`.
2. For the local model, read the served model and refuse to start unless both its alias and its
   file are the product's. A cloud model has no server to inspect, so steps 2 and 3 are skipped
   and its first call is the check.
3. Run the canary unless disabled. It checks prefill time, decode throughput and transport
   overhead separately.
4. Load and validate the interview plan.
5. Warm the real turn system prompt so the first candidate turn is not a cold-cache measurement.
6. Capture provenance and create the session directory.
7. Construct `Runner` with the 35-word cap and an injected per-answer observation function. The
   terminal passes no detour corpus and no embedder (section 3).
8. Ask the current scripted question.
9. Repeatedly read one non-empty utterance and call `Runner.submit()`.
10. Print only candidate-safe `Spoken` fields.
11. On completion, print status and file locations. Ctrl+C records an abandoned checkpoint.

## 6. One live turn, systematically

The important architecture is the ordering inside `Runner.submit()`. Later rules can only see the
result of earlier ones, so the sequence is policy, not incidental control flow.

### 6.1 Settle background evidence

The previous answer's pending observation task is awaited first. Extraction failure is caught and
ignored so optional enrichment cannot end the interview. For STAR-paced phases, newly found
`situation`, `action` and `result` parts update `seen`; a pacing-only check rejects result text that
does not state a change or completion. When the settle comes from R5's extract-first (6.4), a
result that is only claimed, such as "after that it went well" (`depth_signals.only_claimed`),
is dropped too.

### 6.2 Resolve pending control states

Two runner-owned mini-states outrank a normal model turn:

- `awaiting_confirm`: read stop, skip, continue or unclear without a model call. An unclear
  three-way answer is narrowed once to a yes/no stop question.
- `awaiting_skip_offer`: accept the skip, escalate a stop response to confirmation, or grant one
  more clarification attempt.

These states cost no model call and cannot silently convert a bare affirmative into an unsafe end.

Then the hold check. A reply that only buys time ("Let me think", "Right, I'll make that
clearer", "Give me a second"), read by `direction.is_holding`, gets "Take your time." or "Sure,
no rush." as a `clarify`. It costs no model call and spends no follow-up, and it works at most
`HOLD_LIMIT` = 2 times per question. It runs before the closing phase's branch, which would
otherwise read "Let me think" as having no questions and end the interview.

### 6.3 Apply phase-specific routing

Outside the closing phase, a candidate question about the role is deferred ("Noted -- let's
finish this one first.") and kept apart from answer evidence. When the part before a trailing
question has at least eight words (`ANSWER_PART_MIN_WORDS`), it is kept as answer text and sent
for extraction.

A `user_questions` phase never calls the turn model. `_user_questions_turn` reads the reply with
`direction.asks_anything`, which is looser than the mid-interview check on purpose: the
candidate was just asked what they would like to know. A question goes onto `questions_asked`,
never into the answers, so it cannot reach the extractor or the rubric. `detour.answer` then
answers it or declines:

1. Role notes, when the plan has them (`role_notes`, at most 1,000 words, written on the plan
   page since 1.3.0), are read whole in one call (`NOTES_SYSTEM`). A question asking how much
   money something pays or costs (`asks_amount`: "how much" with a pay or cost word, or "what
   is" with a pay word, but not "what's the pay like?") takes a notes quote only when it holds
   a digit or a currency sign. Otherwise it goes on to step 2 as if the notes gave nothing, so
   "What is the salary?" no longer gets "Salary packaging and an employee share plan."
2. When they give nothing, `find()` matches the question's rarer words against the passages of
   the plan and `config/about.md`. A best match at or above `MIN_SCORE` = 0.22 on a
   `[cannot answer]` section declines with no model call. This is the only job keyword matching
   still has.
3. Otherwise the plan and `about.md` are read whole in one call (`ABOUT_SYSTEM`), with the
   `[cannot answer]` sections left out.

Each read asks the model to copy one or two sentences word for word (`SCHEMA` `{quote}`,
`max_tokens` 320). `quoted()` checks the quote with `observe._grounded` against one passage, or
two adjacent ones under one heading; the passage holding the most of it is taken as its source,
and `_sentences_around` speaks that passage's own whole sentences. The model never composes the
answer. The notes and `about.md` are cut into passages by `_split`, at headings and blank
lines, and since 1.3.0 `_item` drops a list marker ("- ", "* ", "• ", "1. ", "2) ") from each
line and ends the item as a sentence, so an item is not spoken with its dash and "- Python" and
"- Go" do not run together. The citation is the document and the passage's heading, such as
"your notes, The team". It goes on the decision record as `detour-source:<cite>`, not into
speech. Since 1.3.0 `transcript._source` reads it back, so History's transcript and the
question review show "Quoting your notes, The team" under the reply, and the HTML export labels
it "Interviewer, quoting your notes, The team". An empty quote, a quote found in no one
passage, or a provider, value, key or OS error declines with the line the runner already had
(`QUESTION_NOTED`). Without a corpus (the terminal, or
`MOCKINGBIRD_NO_DETOUR` set) every question is declined that way with no model call.

The reply ends with "Anything else?" until the phase's `detour_budget` questions have been asked
(3 in every shipped template), then with "Thanks -- that's everything from me." Since 1.2.3,
`asks_anything` no longer reads every mid-interview clarifying phrase as having nothing to ask:
only a request to hear the line again (`asks_to_repeat`: "say that again", "do you mean",
"could you repeat"), a request to move on, or a stop does. A spoken "should I" or "shall I" now
opens a question, so "What should I do if a patient starts going downhill?" is answered rather
than closing the interview. A reply with no question asks to stop, which starts confirmation;
asks to repeat, which hears the closing question again with no model call
(`closing-repeat->reask`); or ends the phase with that closing line. The detour has its own system prompt, and what it says never enters the history the turn
prompt renders, so the next turn keeps llama.cpp's prefix cache. V1.3's D22 and D23 chose reading
whole over one keyword-picked passage after measuring both.

### 6.4 Choose follow-up intent

`focus.next_focus()` chooses what a probe should ask about. Its precedence is:

1. Missing signals in the current answer.
2. The phase's declared rubric criteria, still outstanding, asked in the ladder's order.
3. The phase-specific focus ladder.
4. A global fallback ladder.

Used focuses are excluded, preventing the same request type from consuming multiple turns. If the
candidate explicitly has no example, focus steering is disabled and rephrasing is left to `reask`.

Two orderings exist and step 2 follows the second. `rubric_criteria` is the order an answer is
SCORED in and leads with `sets_context` in every scored phase; `focus_ladder` is the order an
interviewer ASKS in and ranks `CONTEXT` low or omits it. Selecting in scoring order made the
ladder unreachable whenever a criterion was unmet, so `CONTEXT` won nearly every fallback turn.

A criterion is outstanding only if its focus is unused AND the observation part that satisfies it
is not in `seen` (`SATISFIED_BY` in `app/focus.py`): `sets_context` by `situation`,
`describes_action` by `action`, `states_outcome` by `result`. This is what stops the interviewer
asking for evidence an earlier answer already supplied. Criteria with no extracted part, such as
`first_person`, are never skipped by it. Parts are extracted off the live path, so `seen` reflects
the answers before the current one; the current utterance is covered by step 1, which runs first.

ROLE is the exception that needs no extraction. Once the candidate has said "I", "my" or "me" on
the question, in this answer or an earlier one, ROLE counts as used (`focus.answered`, the check
that scores `first_person`). That covers all four steps, including the "we" signal in step 1: a
later answer about the outcome that says "we" no longer asks which parts were theirs.

R5, extract first. Because `seen` lags one answer behind, an outcome given in this very answer
used to be asked for straight after it was said. So when the chosen focus is OUTCOME on a
STAR-paced question and the answer reads as a change (`result_check.states_change`),
`_extract_first` runs this answer's extraction before the decision. It waits up to
`EXTRACT_FIRST_S` = 2.5 s, folds the result into `seen` and picks the focus again; the guard
names `extracted-first` or `extracted-first-><focus>` record it. A slower extraction stays
pending and folds at the next turn, and the answer is never extracted twice. Measured on
03/12/2026, this adds about 1.2 s median on 5 of 8 OUTCOME turns, and `wall_ms` includes the
wait.

### 6.5 Ask the model for one constrained proposal

The request combines the system contract, optional focus instruction, completed-question summary,
current scripted question and candidate utterance. The provider requests strict JSON and records an
action posterior from the enum token position.

### 6.6 Run proposal guards

`guards.apply()` performs the following effective pipeline:

1. Invalid or missing JSON becomes a regenerating `probe` fallback.
2. Invented questions on closing actions are removed, and the action always stands. `ok` no
   longer decides this or anything else: read as a contradiction, it cost qwen four of its five
   misses on correct advances.
3. Ungrounded `end`, `clarify` and `skip` actions are downgraded.
4. Candidate-grounded refusal and cannot-answer language upgrades eligible actions to `skip` and
   `reask` respectively.
5. A repeated probe/reask requests one regeneration.
6. Candidate-text echoes and prompt labels are removed.
7. Hedged openings are rewritten more directly.
8. Closing-action speech is discarded.
9. Multi-sentence speech keeps the actual question where possible, then applies a hard character
   cap.

### 6.7 Bound retries and speech adaptation

A turn makes at most three model calls, counted in the decision record's `model_calls`: one
decision call, at most one retry of it (a regeneration or a shortening, never both), and at most
one speech-only call (an empty or off-focus repair, the floor's line or the design rewording in
6.8). R5's extraction in 6.4 is not counted there. The story-fit check (`observe.fits_question`)
would add one more, but the product passes the runner no `fit_fn`, so it never runs.

- A repeated or malformed first turn response gets one full-turn regeneration. A second semantic
  repetition advances rather than looping; malformed output keeps the safe probe fallback.
- Guard 3's repeat test compares characters, and short questions share most of theirs. When the
  embedder says the line differs from every line already asked on this question
  (`_distinct_from_asked`), the line is kept and no regeneration runs
  (`char-repeat->kept-distinct`). Without the embedder the old behaviour stands.
- A first line past the 35-word cap gets one full-turn shortening retry. It is accepted only
  when the action is unchanged, speech is present and the result fits the cap. Compound
  questions are NOT trimmed: a two-part question is ordinary interviewer behaviour.
- After consent, clarification, budget and pacing decisions are final, a hypothetical design probe
  with a recognised past premise is rewritten through a finite deterministic transform. An unsafe
  or repeated transform uses a future-conditional design template and costs no model call.
- An off-focus line is not automatically discarded. The focus check is empty for two different
  reasons, and only one of them is a fault: a line that classifies to a request type already
  spent on this question is the model repeating itself and is refused unless the embedder
  clears it (below), while a line the
  classifier cannot NAME is kept when it is a single question, within the cap, at least ten
  words and not already spoken. The requested focus is charged either way, so the ladder still
  advances and no turn can silently ask the same kind of thing twice.
- A final `probe` whose speech is empty, or off-focus and too terse to keep, gets one
  speech-only completion through `SPEECH_SCHEMA`. It is accepted only when the line is one
  direct question within the cap, asks about a focus this question has not already spent, and
  repeats neither the current/rejected line nor prior session speech. It runs under a deadline
  (`REPAIR_GRACE_S` = 1.3 s locally, 2.5 s on a cloud provider); past it the turn stops waiting.
  On a story question, after an answer of 30 words or more, the focus template is given as an
  example for the model to reword for this story. A failed attempt falls through to the next
  unspoken reviewed focus template.
- A line that classifies only to focuses already spent on this question is kept when the
  embedder says it asks something different from every line already asked
  (`spent-focus->kept-distinct`). A three-part question (`focus.is_form`) is treated as over the
  cap and worded again for the one focus.

The speech-repair prompt deliberately does not quote rejected or previously spoken lines. The first
live implementation showed the model copied negative examples; repetition is now described only as
a validator rule. `reask` retains its existing deterministic fallback to the scripted question.

### 6.8 Apply runner-owned policy

After the guards and retry, the runner may still override the proposal, in this order:

1. A stop request that the model missed starts confirmation.
2. A clarification request that the model missed becomes `clarify` (`asks_what_i_meant` or
   `offers_a_choice`). An either/or question gets "Your choice -- take whichever you can say
   most about, and tell me which."
3. Repeated clarification offers a consensual skip, then eventually auto-skips after the additional
   attempt is exhausted (`CLARIFY_LIMIT` = 2, plus `CLARIFY_EXTRA` = 1 after a declined offer).
4. Per-question follow-up cap and shared pool turn a `probe` or `reask` past them into
   `advance`. A design or case question has a hard cap and never draws on the pool.
5. On a STAR-paced question, all three parts in `seen`, or two answers in a row with nothing new
   (`STALL_LIMIT` = 2), advance it.
6. A design or case question (observation shape `design`) about to advance with a part missing
   (`focus.design_gap`) gets one follow-up within its own cap. The field's case line is reworded
   for this answer by one speech-only call with no interview history (`_reword_case_line`),
   checked for one question, length, a past premise and repeats. A rewording that fails is
   spoken as the reference line.
7. The follow-up floor. When the model itself chose to advance on a story question with no
   follow-up used yet, `focus.floor` names what the first answer still owes: ROLE for "we" with
   no "I", OUTCOME for an outcome only claimed with no figure anywhere, MEASURE for a figure
   with no account of how it was known, or size in vague words with no figure. The first of
   `FLOOR_LIVE` (ROLE, OUTCOME) is asked, once per question and charged to its own cap. Its
   line comes from a speech-only call and is kept only when it asks for that focus (`FLOOR_KEEPS`, where OUTCOME also accepts MEASURE);
   otherwise a template is spoken. An advance the code forced is never floored, and the
   decision record's `floor` field lists what was named.
8. A design probe with a past premise is made future-conditional, or replaced with a design
   template (6.7).
9. Empty probe speech is repaired through the action-locked schema or replaced with a reviewed
   template, and the line is checked against the requested focus (6.7).
10. A probe that asks again, in new words, what the last probe on this question asked
    (`focus.rewords`) becomes an advance (`redundant-probe->advance`).
11. Only now, with the follow-up certain to be dispatched, is the pool charged (`pool-draw`).

### 6.9 Dispatch, record and continue

The effective action maps to one handler. The handler produces speech and says whether the question
or session closed. The runner then:

1. Appends a `Turn` to in-memory transcript state.
2. Appends a decision record to `decisions.jsonl`.
3. Closes and rolls question state when required.
4. Updates terminal session status.
5. Writes transcript and session snapshots.
6. Returns a candidate-safe `TurnOutcome`.
7. Starts per-answer observation in the background when the question remains open and is
   STAR-paced, unless R5 already extracted this answer.

Although `session.checkpoint()` is documented as question-boundary persistence, the current runner
calls it after every dispatched turn. Each JSON file is written beside its target and swapped in
(`session.write_atomic`), so a reader never sees half a file. `transcript.json` and
`session.json` are still two separate swaps, and `decisions.jsonl` is appended with no fsync, so
a crash between them can leave the files one step apart.

## 7. Common scenario paths

| Candidate input | Deterministic path | Typical effective outcome |
|---|---|---|
| Gives a partial answer | focus -> model -> guards -> pacing -> speech validation | `probe` with a retained, repaired or reviewed bounded question |
| Gives no example but remains willing | cannot-answer vocabulary -> guard upgrade | `reask` |
| Refuses only this question | refusal vocabulary -> guard upgrade | `skip` |
| Asks what the question means | clarification detector -> runner upgrade | `clarify` without spending probe budget |
| Asks about the role mid-answer | direction routing; answer prefix may be kept | defer the question and keep assessment channels separate |
| Says "Let me think" and pauses | hold check, at most twice a question | `clarify` with "Take your time.", no follow-up spent |
| Asks a question at the close | `detour.answer`: notes, `[cannot answer]` check, plan and `about.md` | the document's own sentences, or the noted line |
| Asks what the job pays at the close | `asks_amount`: a notes quote must hold an amount | the sentence with the amount, else the plan and `about.md`, else the noted line |
| Asks to hear the closing question again | `direction.asks_to_repeat` in the closing | `reask`: the closing question again, no model call |
| Says only "we", or only that it went well, and the model moves on | follow-up floor | one `probe` about their part or how it ended |
| States the outcome in the answer that would be asked for it | R5 extract-first, then focus is chosen again | no outcome question for an outcome just given |
| Requests to stop | stop detector -> confirmation state | `end` only after grounded confirmation |
| Gives an ambiguous confirmation | narrow once, then preserve session | `clarify`/continue, never guessed end |
| Model repeats itself | regeneration once, then safe fallback/close | bounded liveness |
| Probe speech cannot be named by the classifier | kept when it is a single in-cap question of ten words or more | the model's own wording survives a regex that cannot label it |
| Probe speech repeats a spent request type, or is empty | action-locked speech repair, then template | useful wording without re-deciding the turn |
| Design probe assumes past experience | finite future-tense rewrite or design template | hypothetical assessment stays hypothetical |
| LM output is malformed | invalid guard -> one regeneration/fallback | continue with safe probe wording |
| Background extraction fails | exception swallowed in `_settle()` | live interview continues |

## 8. Interview plan and pacing

The current plan contains 14 questions:

| Phase | Type | Questions | Probe cap | Scored | Observation shape |
|---|---|---:|---:|---:|---|
| `warmup` | `fixed_sequence` | 2 | 1 | no | STAR-shaped but not adaptively paced |
| `behavioural_core` | `adaptive_discussion` | 4 | 3 | yes | STAR |
| `technical_experience` | `adaptive_discussion` | 4 | 2 | yes | STAR |
| `design` | `long_turn` | 1 | 2 | no | design |
| `collaboration` | `adaptive_discussion` | 2 | 2 | yes | STAR |
| `closing` | `user_questions` | 1 | 0 | no | none |

The shared overflow pool is `round(question_count * 1.0)`, currently 14 turns. A question with a
positive phase cap receives an integer fair share of the remaining pool. A zero cap is hard and
cannot draw from the pool.

Clarification is excluded from probe budget because it repairs interviewer/candidate understanding,
but a separate liveness limit prevents an infinite clarification loop.

Plan loading validates:

- every phase has `answer_shape`;
- every phase declares a supported type;
- every rubric criterion has an implementation;
- every scored phase declares at least one criterion.

`session.iter_questions()` then flattens phase data into the runner's ordered question records.

### Fields, views and the description's path

A field is a template plus a view of the shared bank. `Bank.view(field)` keeps the shared
competencies and questions and the field's own, and the planner only ever sees a view, so a
field cannot be planned from another field's questions.

A description goes through `planner.plan_description`: `detect_field` names the field and
quotes its evidence, `read_jd` reads cited competencies from that field's view, `assemble`
fills the template from the bank, `read_duties` quotes the duties verbatim, and
`fill_generated` writes at most one question per scored phase for a duty the bank does not
cover. Each generated question passes `Check`s (duty, opener, shape, past tense, distinct,
competency, level) or the bank question stays. Switching the field re-reads the stored
description as the chosen field, and since 1.3.0 keeps the role notes, which describe the same
job. The description is stored in the draft as
`job_description`, copied into the saved plan and each session's plan snapshot, and read from
there by the plan page, History, the report and the exports. It never enters a turn prompt.

## 9. State and persistence

### 9.1 In-memory state

`Runner` owns volatile loop state, including:

- current question index and follow-up counters;
- shared pool balance;
- pending observation task;
- accumulated STAR evidence and stall count;
- focus types and speech already used;
- answers and candidate questions for the current question;
- stop-confirmation and skip-offer flags;
- the hold count, and the last probe with the focus it was charged to;
- whether R5 already extracted the current answer;
- the detour corpus, built from the plan when the Runner is made;
- the 35-word speech cap and whether the design-gap follow-up has fired.

`SessionState` owns durable-domain state: session identity, status, turns and closed questions.

### 9.2 On-disk layout

```text
data/sessions/<session-id>/
  session.json       session metadata, plan snapshot, provenance, closed-question state, usage
  transcript.json    every committed turn in candidate/interviewer order
  decisions.jsonl    append-only effective decision and diagnostic record per turn
  corrections.json   answers corrected after the interview, each with its original
  report.json        the built report, cached; stale once any other file beside it is newer
                     (examples.json and *.tmp aside)
  examples.json      cloud example answers for the weakest answers, never scored
  audio/             one wav per spoken answer, named on the turn it belongs to

data/
  live_session.json        the running interview's Runner snapshot (resume.write)
  settings.json            mode, vendor, model, voice and hearing choices
  plan_draft.json          the draft open on the plan page, with its role notes and its link
                           to a library plan
  interview_reviewed.json  the current plan: saved from the plan page or set by a library
                           plan's Start, and what the session page starts
  bank_local.json          approved generated questions, merged into the bank at load
  plans/<id>.json          one library plan each (app/library.py), no index file
```

Every JSON file above except `plan_draft.json` is written beside its target and swapped in.
`plan_draft.json` is written in place, and `decisions.jsonl` is only ever appended.

Important decision fields include candidate utterance, effective action and speech, guard names,
semantic close reason, requested/actual focus, `say_raw`, replaced `say_model`,
`regenerated_from`, `speech_attempt`, the follow-up `floor`, budgets, posterior, usage and cost,
total latency, model-call count, exact rendered normal-turn prompt and timestamp.
`speech_attempt` retains the repair trigger, its raw and guarded wording, detected focus,
acceptance or rejection reason, repair guards, usage and repair-call latency.

### 9.3 Provenance

Each session snapshot attempts to record:

- Git revision and dirty suffix;
- one hash covering both system prompts and both turn/speech schemas;
- Python and platform versions;
- resolved model key, path, architecture, quantisation and loaded context length.

Provenance is best-effort and cannot block interview start.

## 10. Offline assessment pipeline

The intended post-session sequence is:

```text
closed QuestionState answers
        |
        v
observe.observe_all()
  - select STAR or design extractor
  - run deterministic text checks
  - request verbatim model quotes
  - drop ungrounded quotes
  - cache by extractor/input fingerprint
        |
        v
score.build()
  - select phase-declared criteria
  - convert observation fields to booleans
  - aggregate per criterion
        |
        v
report.build(), report.to_text()
  - lead with weak habits
  - cite representative answers/quotes
  - recognise strong habits
  - show all arithmetic
  - mark scored questions cut short
  - describe, but do not score, the design answer
```

This is the offline harness's sequence (`tools/stage2_report.py`, which caches observations in
`observations.json`). The browser's `GET /api/sessions/{id}/report` follows the same steps with
three differences. It lays `corrections.json` over the answers first. It calls
`observe.observe()` once per answered question with the provider that held the interview, unless
the candidate confirms a switch. And it caches the finished report in `report.json` rather than
the observations, with a delivery section from the recordings (`delivery.for_session`) added
before `report.build()`.

A cached `report.json` is served only while no other file beside it is newer
(`_report_is_fresh`). V1.3's D5 planned a `rules` stamp on it, a hash of everything that decides
a score without a model call, so that a cached report whose stamp differs would be rebuilt on
its next open. It was deferred on 03/12/2026 and is not in the code: 1.3 changes no scoring
rule, and the route keeps no extraction to rebuild from, so a rebuild would re-run the model.

`WEAK` is `<= 0.6` and `STRONG` is `>= 0.8`, defined once in `app/score.py` and shared by report
paths. No overall grade is produced.

The report's final disclaimer is architecturally important: the quotes are the candidate's words
and the counting is checkable, but a model still selected which words counted as evidence.

## 11. Failure containment

| Failure | Current containment | Candidate impact |
|---|---|---|
| Invalid model JSON | Convert to probe and allow one regeneration | Safe fallback, possible reviewed template |
| Model proposes ungrounded end/skip | Deterministic grounding downgrades action | Session/question remains open |
| Ambiguous stop reply | Narrow once; do not guess | One extra control turn |
| Repeated speech | One regeneration, then bounded fallback/close | No infinite wording loop |
| Overlong speech | One action-preserving full-turn shortening retry, then focus validation | Bounded latency and speech within the cap |
| Unnameable but substantive probe speech | Kept, with the requested focus charged | Fewer templates without losing focus rotation |
| Empty or terse off-focus probe speech | One `say`-only repair, then a reviewed focus template | Action and pacing remain fixed |
| Past-premised design speech | Finite tense rewrite, then a future-conditional design template | No false claim of prior implementation |
| Background live observation failure | Swallowed by `_settle()` | Adaptive pacing loses one evidence update |
| Corrupt observation cache | Ignore and re-extract | Extra offline model work |
| Model server unavailable at preflight | CLI refuses to start | No session begins |
| Provider failure during a normal turn | Terminal: propagates to the CLI's provider handler. Browser: `_guard_async` returns a 503 with the provider's sentence and leaves the snapshot as it was | Terminal: the process exits and recovery is limited to saved files. Browser: the answer can be sent again |
| Detour call fails or finds no quote | Declined with `QUESTION_NOTED` | The closing phase goes on |
| A role notes file cannot be read | `api/notes.py` refuses it with a sentence; nothing is saved | A line under the notes box says what to do instead |
| R5 extraction slower than 2.5 s | Left pending and folded at the next turn | The outcome question may still be asked once |
| Speech-only call past its deadline | Rejected as a timeout | A reviewed template, or the reference case line |
| Ctrl+C/EOF | Mark abandoned and checkpoint | Transcript retained |

## 12. Testing and evaluation architecture

At 1.3.0, pytest collects 1,645 tests across 41 modules (`pytest --collect-only`, 13/12/2026);
`test_runner.py` alone holds 471 and `test_detour.py` 92, and the modules new since 1.2.2,
`test_notes.py`, `test_library.py` and `test_library_api.py`, hold 50, 44 and 20. The table
below is the Stage 3 snapshot, when the suite collected and passed 319 tests:

| Module | Collected tests | Main concern |
|---|---:|---|
| `test_guards.py` | 61 | Decision grounding and speech hygiene |
| `test_intent.py` | 26 | Clause-aware stop/skip/continue parsing |
| `test_nfr.py` | 7 | Architectural and non-functional constraints |
| `test_observe.py` | 31 | Extraction grounding, cache and observation shapes |
| `test_persistence.py` | 11 | Plan validation, files and provenance |
| `test_probe_audit.py` | 4 | Raw, repaired and substituted speech provenance |
| `test_provider.py` | 7 | Transport, posterior and exact runtime identity |
| `test_report.py` | 8 | Feedback selection, thresholds and rendering |
| `test_runner.py` | 164 | Turn precedence, pacing, routing, repair and state |

Use the project's virtual environment and a writable explicit base temp on Windows:

```powershell
$testTemp = Join-Path $env:TEMP 'mockingbird-pytest'
python -m pytest -q -p no:cacheprovider --basetemp $testTemp
```

The harness taxonomy matters:

- App-driving harnesses validate the current interfaces.
- Tier experiments preserve measurement history but may not be maintained against current app
  interfaces.
- Scripted candidates can drift out of sync with an adaptive interviewer. Use `stage1_long --pin`
  or a recorded replay when navigation itself is not under test.
- `live_candidate.py` is the best fit for human-in-the-loop behavioural validation.

Unit counts are evidence of deterministic coverage, not evidence that a local model, GPU state or
full live interview works end to end. The canary and a human-driven smoke session cover different
failure classes.

### 12.1 Latest behavioural evidence

The full junior probe-stress session `20260829-190818-ec1710` completed all 14 questions in 46
turns and produced 31 follow-ups: 23 model-derived lines (20 retained byte for byte plus three
compound-request trims, 74.2%), seven templates (22.6%) and one deterministic design-gap probe
(3.2%). It spoke no generic “Could you say a bit more about that?”, compound question or
question past the cap, and had no action conflict.

That run also exposed a defect in the first speech-repair prompt: all seven attempts were rejected,
including copies of negative examples. The prompt and classifier were corrected afterwards. The
targeted replay `20260829-193251-d8cd97` then retained two of three raw questions and accepted one
speech-only repair: the off-focus line “How did you know it was worth taking more time to discuss?”
became the focused measurement question “How did you know the optimal timeframe for completing the
demo?” The effective `probe` action stayed fixed, the turn used two model calls, and the repair call
took 602.6 ms.

Two junior controls were then run each side of the speech-recovery changes, with a strong control
for pacing. Pooled over 47 raw questions before and 54 after, byte-for-byte retention barely moved
(59.6% to 61.1%) while template substitution fell from 12.8% to 1.9% and speech-repair acceptance
rose from 20% to 67%. The change did not make the model write better questions; it stopped the
harness discarding the ones it already wrote.

The design-tense path is covered by a runner-level regression test rather than by a live run:
neither post-change control drew a follow-up on the design question, so that branch was never
exercised in a session.

## 13. Current limitations and architecture risks

These are current-code observations, not claims that planned future work has shipped.

### High: replay and recovery are incomplete

The decision log records the effective turn, exact normal-turn user prompt and raw-versus-spoken
speech. Speech-only repair attempts now have structured diagnostics, but full-turn regeneration and
shortening attempts still do not retain a complete immutable request/response envelope. There is no
session restore function that rebuilds runner state by replaying events.

Improvement: define immutable `ModelAttempt` and `TurnEvent` records, make the event stream the source
of truth, and rebuild projections from it.

### High: persistence is atomic per file, not per turn

Each JSON file is now swapped in whole (`session.write_atomic`), and the API's `_LIVE_LOCK` makes
start, answer and leave take turns inside one process. What remains: a turn's files are written
one after another (`decisions.jsonl`, then `transcript.json`, then `session.json`, then the live
snapshot), the JSONL append has no fsync, and there is no command sequence, idempotency key or
expected state version. A crash part-way through a turn, a second process, or a request retried
after its files were written is not detected.

Improvement: append and fsync the event before acknowledging it, add a command sequence or
idempotency key, rebuild projections from the events, and test crash points.

### Medium-high: policy precedence is encoded by statement order

`Runner.submit()` is readable but large and owns control states, the hold check, phase routing
and the closing detour, R5's extract-first, model calls, retries, budgets, evidence pacing, the
follow-up floor, speech substitution and dispatch. A new override can accidentally reverse an
earlier decision if its eligible action set is too broad.

Improvement: first pin the current precedence pairs as tests, then extract a pure typed reducer one
rule family at a time. Do not replace the runner with a general graph framework.

### Medium: live provider failure recovery is limited

Background observation and the detour are fail-open, but the normal turn call and history refresh
can raise out of the runner. The CLI reports a provider error and exits; it does not offer a
deterministic recoverable turn or resume protocol. The browser returns a 503 and keeps the live
snapshot as it was, so the candidate can send the answer again, but a failure after the turn's
files were written leaves them a turn ahead of the snapshot (see above).

Improvement: record the failed attempt, preserve an unambiguous state and provide a bounded retry or
safe pause/resume path.

### Medium: design feedback remains model-mediated

Design answers are correctly excluded from scoring, but the descriptive checklist still depends on
model-selected quotes. Project experiments record inversions where weak and strong answers received
misleading presence/absence descriptions.

Improvement: keep it unscored, present uncertainty plainly, and expand independent held-out evaluation
before promoting any design observation to a scored criterion.

### Medium: evaluation independence is still limited

The unit suite is extensive, but a frozen, independently authored, stratified evaluation corpus and
human agreement record are not part of the runtime gate. Live sessions have repeatedly found paths
that fixtures and corpus sweeps missed.

Improvement: maintain a held-out set with multiple authors, preserve model/config provenance and run
both deterministic tests and human-driven live sessions before expanding to voice or planning.

### Low: final aggregate speech-repair evidence is pending

The final prompt and focus classifier pass the exact failure replay, but the most recent full junior
session predates those corrections. Its 74.2% raw retention and seven rejected repair attempts must
not be presented as the final configuration's aggregate rate.

Improvement: run a fresh paired junior and strong control, audit every raw/repaired/substituted line,
and record both byte-for-byte retention and accepted repair rates.

## 14. Safe extension sequence

1. Preserve current behaviour with precedence and adversarial control tests.
2. Introduce explicit utterance-role, policy-result, model-attempt and event types.
3. Make append-only events authoritative and recovery atomic.
4. Serialize commands and make repeated submissions idempotent.
5. Build an independent held-out evaluation gate.
6. Add a job-description planner only after generated plans are validated against executable phase
   contracts.
7. Add a text web interface using only `live_view()` for candidate-visible state.
8. Treat voice as a separate architecture wave covering endpointing, echo cancellation, transport
   cancellation, interruption and audio provenance.

Since this list was written, steps 6 to 8 have shipped: the job-description planner, the browser
interface (its live payload lists its fields the same way `live_view()` does) and the voice
channel, where live mode is half-duplex rather than echo-cancelled. Steps 1 to 5 are not
finished. Atomic file writes (step 3) and the in-process `_LIVE_LOCK` (step 4) cover part of
them (section 13).

## 15. Operational runbook

### Start the model servers

```powershell
python -m app.servers
```

The alias and the model file are a product contract. Preflight rejects any other served model
rather than applying unmeasured model-specific behaviour.

### Run the app in the browser

```powershell
python -m app.launch
```

This runs it the way the installed shortcut does: it serves the app at `http://127.0.0.1:8000`,
opens it in the browser (`--no-browser` skips that) and gets the mode chosen on the setup page
ready, with the model servers' output in `data/logs/servers.log`. To serve a source checkout
without the launcher, install the `web` extra, build the interface once and start uvicorn:

```powershell
pip install -e ".[web]"
```

```powershell
npm --prefix ui install; npm --prefix ui run build
```

```powershell
python -m uvicorn api.main:app --port 8000
```

### Run a terminal interview

```powershell
python -m app.cli
```

Optional flags:

```powershell
python -m app.cli --plan config/interview_swe_general.json
python -m app.cli --no-canary
```

Use `--no-canary` only when the health measurement is intentionally being bypassed; it does not make a
slow or misconfigured runtime healthy.

### Generate offline feedback

Consult the current command contract first:

```powershell
python tools/stage2_report.py --help
```

### Investigate a live session

Read in this order:

1. `session.json` for plan, provenance, status and semantic close reasons.
2. `transcript.json` for the candidate/interviewer conversation.
3. `decisions.jsonl` for effective policy, guards, focus, `say_raw`, `say_model`, any
   `speech_attempt`, model telemetry and prompt.
4. `corrections.json` and `report.json` for the assessment path, and `observations.json` where
   `tools/stage2_report.py` made one.

Never use only the model's proposed action to explain what happened. The effective action, guards and
close reason are the state transition.

## 16. Glossary

| Term | Meaning in Mockingbird |
|---|---|
| Advisory action | The model's proposed `act`; not necessarily the state transition |
| Effective action | The action after guards and runner policy |
| Focus | Deterministically chosen purpose of the next follow-up |
| Guard | Deterministic validation or speech rewrite applied to a model proposal |
| Observation | Grounded quote or fact about candidate text |
| Close reason | Semantic explanation of why a question/session ended |
| Speech repair | One action-locked `say`-only attempt to replace empty or off-focus probe wording |
| Live view | The only data structure intended for candidate-visible state |
| Overflow pool | Shared reserve used after a question's own positive cap |
| Script drift | A fixed replay answer no longer matching an adaptive runner's current question |
| Provenance | Code, contract, runtime and model identity stored with a session |
| Detour | The closing phase's answer to a candidate's question: a document's own sentences, or a decline |
| Hold | A reply that only buys time; it gets "Take your time." and spends nothing |
| Follow-up floor | The one follow-up a first story answer is owed when it says only "we" or only claims an outcome |
| R5 extract-first | Extracting an answer before the decision on OUTCOME turns, so an outcome just given is not asked for |
| Role notes | What the candidate knows about the job, written on the plan page; the closing reads them before anything else |
| Library plan | A plan kept in `data/plans/` to reuse; saving it freezes the questions a model wrote |

## 17. Source-of-truth checklist

When this guide and the code disagree, inspect in this order:

1. `app/runner.py` for live sequencing and effective policy.
2. `app/guards.py` and `app/intent.py` for control grounding.
3. `app/session.py` and the current plan for executable configuration and persistence, and
   `app/library.py` for saved plans.
4. `app/observe.py`, `app/score.py` and `app/report.py` for assessment.
5. `app/detour.py`, `config/about.md` and the plan's role notes for the closing questions.
6. `api/main.py`, `api/notes.py` and `api/voice.py` for the browser surface.
7. `tools/live_candidate.py` and `tools/probe_audit.py` for current live and speech-audit contracts.
8. Tests for intended invariants.
9. The private `internal_docs/MODEL_EXPERIMENTING_LOG.md` and Stage 3 plan for why a choice exists,
   not as proof that it is still implemented.

The companion [`architecture-explorer.html`](architecture-explorer.html) presents the system as
interactive component, turn-path, phase and data-lineage views, updated for 1.2.2 on 09/12/2026.
It has not been updated since, so it does not show the plan library, role notes from a file, the
Signal interface or the 1.3.0 test count.
