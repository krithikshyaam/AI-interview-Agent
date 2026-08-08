# AI Usage Log

This log describes how AI assistance was actually used to build this project.
It is a factual record, not a reconstruction: no prompts, commits or events
have been invented, and nothing is claimed to have existed before it did.

---

## 1. Tools used

| Tool | Role |
|---|---|
| **Claude Code (Opus 5)** | Primary development agent. Repository inspection, architecture, all source files, tests, and documentation. |
| **OpenAI `gpt-4o-mini`** | The runtime model the finished application calls. Not a development tool. |

No other AI tools were used. The project was built in a single working session,
directly in the working directory.

---

## 2. How the work actually proceeded

The session followed this order. Each step's output was inspected before the
next one started.

1. **Repository inspection first.** The working directory was empty at the
   start of the session — no data files, no code. This was verified by listing
   the directory and searching the surrounding filesystem for
   `curriculum.json`, `candidates.json` and `technical-spec.md`.
2. **Data files supplied.** The three files were uploaded mid-session and read
   in full before any code was written.
3. **Environment inspection.** Python 3.12, Node 24, and an existing
   `OPENAI_API_KEY` in the environment established the stack and the provider.
4. **Backend built bottom-up:** config → models → curriculum loader → profiler →
   LLM provider → prompts → planner → coverage → policy → question generator →
   evaluator → feedback → service → API.
5. **Verified against the real data before writing the UI** — profiler and
   planner were run across all 20 supplied candidates and the output inspected.
6. **Frontend, then tests, then documentation.**

---

## 3. Representative prompts

These are genuine instructions from the session, abridged for length.

**Project brief (from the user, abridged):**
> "Build a complete, working AI Interview Agent… Your goal is to build the
> interviewer, not a static interview questionnaire… The implementation must be
> easy to explain to judges, reliable enough for automated evaluation, and
> simple enough to modify during the 20-minute Live Steer Challenge…
> Do NOT build a fixed list of eight questions."

**Constraint that shaped the architecture:**
> "Use LLMs for semantic tasks… Use deterministic code for session storage,
> candidate parsing, curriculum lookup, question count, day coverage,
> completion rules, validation, API responses. Do not ask the LLM to enforce
> rules that application code can enforce reliably."

**Constraint that shaped the API layer:**
> "Treat the Technical Specification as authoritative for the public API. Do not
> invent an alternative API."

**Mid-session correction from the user:**
> "i will upload both openai key and breeth api key and will check for accuracy
> when completed and i have uploaded the documents check it"

---

## 4. What the AI generated

All source files under `backend/app/`, `backend/tests/` and `frontend/src/`,
plus `README.md`, `Dockerfile`, `.env.example` and this log.

The three supplied data files (`curriculum.json`, `candidates.json`,
`technical-spec.md`) were **not** modified.

---

## 5. Findings that came from inspecting the real data, not from assumption

These are the corrections that came out of reading the supplied files rather
than trusting the brief's summary of them:

- **`modules[].days` is an inclusive `[start, end]` range**, not an enumeration
  of every day in the module. Treating it as a list would have left 23 of 31
  days unassigned to a module. Handled in `curriculum/loader.py`.
- **Mission titles drift from curriculum titles.** Day 21 is "LangChain Agents"
  in `candidates.json` but "Agentic Frameworks: LangChain Agents & Tool Use" in
  `curriculum.json`; Days 10, 13 and 18 differ too. This confirmed the day
  number as the only safe join key, and the curriculum record as authoritative.
  Locked in by `test_curriculum.py::test_curriculum_title_overrides_drifted_mission_title`.
- **Skipped missions carry no `attempts` key at all**, so any code path
  assuming its presence would fail on CAND-001's Day 29.
- **CAND-011 skipped 5 of 10 missions**, leaving only 5 eligible days. This is
  what forced the tiered eligibility ladder in `planner.py` — a naive
  "interview them on what they passed" planner cannot guarantee four distinct
  days for this candidate.
- **CAND-010 and CAND-016 have `passed: false` missions**, which the brief's
  example candidate did not, requiring a distinct `failed` status separate from
  `skipped`.

---

## 6. Problems found and fixed during development, not after

**Planner produced thin, low-value plans.** The first run across all 20
candidates showed CAND-016 receiving only 4 target days, and Day 1 ("VS Code &
Python Environment Setup") appearing in the plans of five candidates —
including a 28-year Distinguished Engineer. Fixed by widening the eligibility
pool beyond the bare minimum and dropping `SETUP` days unless coverage would
otherwise fail. Re-verified across all 20 candidates.

**A failing test that was right.** `test_policy_schedules_a_revisit` failed
because coverage pressure correctly outranked the delayed-memory revisit. The
policy was correct and the *test's* setup was unrealistic. The test was fixed,
and a second test (`test_coverage_pressure_outranks_a_pending_claim`) was added
to pin the priority order deliberately rather than leave it implicit.

**Live LLM call failed with an opaque "Connection error."** Traced by bypassing
the SDK with a raw `httpx` request, which revealed the real cause: the
`OPENAI_API_KEY` in the environment had **trailing whitespace**, producing an
illegal HTTP header. Fixed properly in `config.py` by stripping whitespace and
stray quotes from all credential and URL settings, so a pasted key cannot cause
this again.

**A repetition loop found only by running a live interview.** With the real
model connected, an interview asked the same question — "when might larger
chunks hurt retrieval?" — five times in different words, and ran to the
12-question cap instead of finishing. Two causes: `followUpDepth` resets to 0
on every topic switch, which re-opened the claim-revisit rule each time; and
the evaluator re-emitted paraphrases of the claim being probed, so exact-match
deduplication never fired and `pending_claim` was never empty. Fixed by capping
revisits at two per interview, deduplicating claims on significant-word
overlap, suppressing claim capture while a claim is already being probed, and
moving weak-answer clarification above the memory flourish in the policy order.
Four regression tests pin the behaviour. This is the class of bug the mock
provider cannot surface, because the mock does not paraphrase.

**Role framing overrode curriculum grounding.** In the same live run, a
question grounded in Day 28 (Docker & Kubernetes) asked about data-ingestion
pipelines instead — the data-engineer role framing had pulled the topic away
from the day's objectives. Fixed by making the curriculum objectives binding in
the prompt and demoting role framing to "how you ask, never what you ask".
Verified by re-running a DevOps candidate and checking every question against
its day's objectives.

**"Breeth" was investigated rather than assumed.** The user supplied a Breeth
API key expecting it to serve as an LLM provider. Probing the endpoint showed
it is an MCP **memory** server (`cogram`) exposing 15 knowledge-graph tools and
no text-generation endpoint, and no OpenAI-compatible inference API exists on
its domains. It was therefore not wired in as the model provider, and the
reason was reported rather than silently worked around.

---

## 7. What was reviewed and changed after AI generation

- **`config.py` was rewritten** after an over-complicated first attempt at the
  validators produced unreadable code.
- **`prompts/feedback.py`** initially resolved day titles from the candidate's
  own mission list, which breaks for days pulled in for breadth coverage.
  Changed to resolve titles from the curriculum, which is authoritative.
- **Prompt hardening:** an explicit "did this candidate complete this day?"
  flag was added to the question prompt, and the fallback generator was given a
  second set of templates, after recognising that the eligibility ladder can
  surface days the candidate never completed — where "walk me through how *you*
  built it" would be a fabrication.
- **Test realism:** the answer bank in `tests/answers.py` was deliberately
  built with mixed quality — one over-general claim to exercise delayed memory,
  one non-answer to exercise clarification — rather than uniformly good answers
  that would never exercise the adaptive paths.

---

## 8. Verification performed

- 96 backend tests, run against a deterministic mock provider — no paid API
  calls, repeatable.
- Profiler and planner executed against **all 20 supplied candidates**,
  asserting no explicitly skipped day ever enters a plan.
- Full simulated interviews driven through the public HTTP API for 10 candidate
  profiles, including the hardest cases (mostly-skipped, failed-mission,
  non-technical).
- Degradation verified under two distinct failure modes: no LLM at all, and a
  provider returning non-JSON garbage.
- Frontend `tsc --noEmit` and production `vite build`.
- Live connectivity to the real model provider confirmed end to end.

---

## 9. Human judgement applied

The following were decisions, not generated defaults, and each is defensible in
review:

- Rejecting a vector database for curriculum lookup (31 integer-keyed records).
- Rejecting LangGraph/CrewAI in favour of an explicit state machine, because
  the Live Steer Challenge rewards code a stranger can modify in 20 minutes.
- Putting the completion gate in code rather than in a prompt, so the guarantee
  cannot be argued away by a model having a bad day.
- Using `json_object` plus schema-in-prompt validation instead of provider-specific
  strict structured outputs, to stay portable across OpenAI-compatible gateways.
- Keeping attempt counts strictly internal, and asserting their absence from
  transcripts in tests.
