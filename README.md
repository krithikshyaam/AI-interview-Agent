# AI Interview Agent

An interviewer, not a questionnaire.

This system conducts a live, adaptive technical interview with a graduate of the
31-day AI Cohort. It reads the candidate's actual cohort record, plans which
curriculum days are worth probing, generates every question at the moment it is
asked, reacts to what the candidate just said, remembers shaky claims and comes
back to them, and finishes with evidence-backed feedback.

There is no question bank. Delete `curriculum.json` and the interview has
nothing to say — which is the point.

---

## 1. Problem statement

After the cohort, a learner should be able to explain **what they built, how it
works, why they chose it, what the trade-offs are, how it fails, and how they
would improve it.** A static quiz cannot test that: it cannot ask "you chose
Chroma — what metadata would you store alongside each embedding, and how would
that change retrieval?", because that question only exists once the candidate
has said "Chroma".

So the hard part is not writing questions. It is deciding, turn by turn, *what
to ask this person next* — and guaranteeing the interview stays complete and
fair while an LLM is in the loop.

---

## 2. Key features

| | |
|---|---|
| **Curriculum-grounded** | Every primary question traces to a real day in `curriculum.json` — its title, type, tools and objectives. |
| **Personalised** | Questions are chosen from the candidate's own missions, weighted by their job role and their learning signals. |
| **Genuinely adaptive** | Difficulty moves up on strong answers and down on weak ones, within a single interview. |
| **Answer-dependent follow-ups** | Seven interview actions (probe, clarify, challenge, scenario, switch, revisit, finish) chosen from a structured evaluation of the last answer. |
| **Delayed memory** | An over-general claim at question 3 is stored and challenged at question 7. |
| **Competency map** | Seven internal dimensions tracked across the interview to diversify questioning and sharpen feedback. |
| **Cross-topic questions** | One question deliberately links two different curriculum days. |
| **Deterministic guarantees** | ≥ 8 substantive questions and ≥ 4 distinct curriculum days are enforced by code, not by the model. |
| **Never fabricates** | A skipped mission is never treated as knowledge, and attempt counts are never mentioned aloud. |
| **Survives model failure** | Provider outage or malformed JSON degrades to curriculum-grounded fallbacks; the interview still completes. |

---

## 3. Architecture

```mermaid
flowchart TD
    A[Candidate object<br/>member / missions / signals] --> B[Candidate Profiler]
    C[curriculum.json<br/>31 days, 8 modules] --> D[Curriculum Mapper<br/>Map day -> CurriculumDay]

    B --> E[Interview Planner]
    D --> E
    E -->|targets, not questions| F[Question Generator]

    F --> G[Candidate Answer]
    G --> H[Answer Evaluator<br/>structured rubric]

    H --> I[Difficulty Adapter]
    H --> J[Evidence Tracker]
    H --> K[Claim Memory]
    H --> L[Competency Map]
    H --> M[Coverage Tracker]

    I --> N[Policy<br/>select next action]
    J --> N
    K --> N
    L --> N
    M --> O{8 questions<br/>AND 4 days?}

    N -->|PROBE / CLARIFY / CHALLENGE<br/>SCENARIO / SWITCH / REVISIT| F
    O -->|No| F
    O -->|Yes + policy says FINISH| P[Feedback Generator]
    P --> Q[reply + done=true + feedback]
```

**The split that matters:**

| Deterministic Python | LLM |
|---|---|
| session storage, candidate parsing, curriculum lookup | understanding an answer |
| question counting, day coverage, completion rules | phrasing a question |
| action selection, difficulty arithmetic | detecting misconceptions |
| request validation, API response shape | wording the final feedback |

The model may *suggest* finishing. Only `interview/coverage.py` can allow it.

---

## 4. Repository layout

```
curriculum.json          supplied - authoritative curriculum
candidates.json          supplied - demo roster (20 candidates)
technical-spec.md        supplied - authoritative API contract

backend/app/
  main.py                FastAPI app, CORS, sanitised error handling
  config.py              every tunable and secret, in one place
  api/interview.py       POST /api/interview  (+ /health, /api/candidates)

  candidates/
    profiler.py          missions -> normalised knowledge profile
    roles.py             job title -> interview archetype

  curriculum/
    loader.py            curriculum.json -> Map<day, CurriculumDay>
    mapper.py            mission -> curriculum day (by day number)

  interview/
    service.py           the state machine  <- start here
    policy.py            which action next, and how hard to push
    coverage.py          counting + THE COMPLETION GATE
    planner.py           which curriculum days to target
    question_generator.py  question wording + curriculum fallback
    evaluator.py         answer rubric + evidence capture
    memory.py            delayed memory of earlier claims
    competency.py        seven-dimension competency map
    feedback.py          internal state -> public feedback schema
    store.py             sessionId -> InterviewState

  llm/
    provider.py          abstraction, retries, JSON validation
    openai_provider.py   any OpenAI-compatible endpoint
    mock_provider.py     deterministic offline provider (tests)

  prompts/
    interviewer.py       question generation
    evaluator.py         answer assessment
    feedback.py          closing feedback

frontend/src/            React + Vite + TypeScript demo UI
```

---

## 5. API contract

Exactly one endpoint, as required. No authentication.

```
POST /api/interview
```

### Start

```json
{
  "sessionId": "abc-123",
  "candidate": { "member": {...}, "missions": [...], "signals": {...} }
}
```

```json
{
  "reply": "Welcome, Sarah. I'd like to talk through a few of the systems you built…",
  "done": false
}
```

### Conversation turn

```json
{ "sessionId": "abc-123", "message": "We stored embeddings in Chroma." }
```

```json
{ "reply": "You chose Chroma for vector storage. What metadata would you store alongside each embedding…", "done": false }
```

### Completion

```json
{
  "reply": "Interview completed.",
  "done": true,
  "feedback": {
    "summary": "string",
    "strengths": ["string"],
    "gaps": ["string"],
    "next": ["string"]
  }
}
```

`feedback` is **absent** while `done` is `false`, and uses exactly
`summary` / `strengths` / `gaps` / `next` — never `improvementAreas`,
`nextSteps`, `recommendations` or `topicScores`. Internally the system keeps a
much richer assessment; `interview/feedback.py` is the single place that
transforms it into this public shape.

### Additional endpoints (optional, contract-preserving)

| Endpoint | Purpose |
|---|---|
| `GET /health` | Liveness + config visibility for deployment. |
| `GET /api/candidates` | Serves `candidates.json` to the demo UI. **The interview endpoint never reads it** — the candidate always arrives in the request body, so automated evaluation is unaffected. |

### Status codes

| Code | When |
|---|---|
| 200 | Normal turn. |
| 400 | Missing/empty `sessionId`; neither `candidate` nor `message`; malformed candidate; message over 20 000 characters. |
| 404 | `message` sent for a `sessionId` that was never started. |
| 500 | Sanitised internal error — stack traces are never returned. |

---

## 6. Personalisation strategy

### 6.1 Signal interpretation

Attempt counts are **interview-planning heuristics, not grades**:

| Mission record | Internal status | Effect on the interview |
|---|---|---|
| `passed`, `attempts: 1` (or no `attempts`) | `strong` | Prime material. Start deeper, escalate fast. |
| `passed`, `attempts: 2–3` | `completed` | Normal depth. |
| `passed`, `attempts: ≥ 4` | `needs_probe` | Worth verifying — *silently*, at reduced depth. |
| `passed: false` | `failed` | Foundational probing only. Never "you built…". |
| `skipped: true` | `skipped` | **Excluded.** Never expected knowledge. |

The candidate is never told any of this. The interviewer never says "you needed
five attempts", never says "you skipped Kubernetes", and never mentions passing
or failing. `test_full_interview.py::test_skipped_topics_are_never_claimed_as_completed`
asserts those phrases are absent from the whole transcript.

### 6.2 Professional background

`candidates/roles.py` maps a free-text job title to an archetype that shifts
**framing and depth**, never curriculum grounding:

| Archetype | Leans toward | Depth bias |
|---|---|---|
| Architect / Distinguished | trade-offs, boundaries, build-vs-buy, when *not* to use | +1 |
| DevOps / Platform | containers, health checks, observability, recovery | 0 |
| Data Engineer | pipelines, metadata, indexing, SQL vs vector, scale | 0 |
| AI Engineer | retrieval quality, RAG failure modes, agents, evaluation | +1 |
| Backend | APIs, state, structured outputs, retries, latency | 0 |
| Early career | concrete implementation walk-throughs | −1 |
| Business / UX / Marketing / HR | conceptual first, plain language, still technical | −1 |

Unrecognised titles fall back to a balanced generalist archetype.

### 6.3 What this looks like in practice

Real planner output for four of the supplied candidates:

| Candidate | Role | Starting depth | Planned days |
|---|---|---|---|
| CAND-003 Emily Chen | AI Engineer, 10/10 first try | `advanced` | 10, 11, 21, 7, 12, 31 |
| CAND-005 Michael Brown | DevOps Engineer | `intermediate` | 28, 10, 29, 12, 22, 18 |
| CAND-008 Harold Whitfield | Distinguished Engineer | `advanced` | 22, 28, 4, 21, 23, 31 |
| CAND-011 Mia Alvarez | UX Researcher, skipped 5 missions | `foundation` | 3, 4, 30, 29, 5, 31 |

Same code, same curriculum, four visibly different interviews.

---

## 7. Curriculum grounding

`curriculum.json` holds 31 structured days. Candidate missions reference day
numbers directly, so mission → curriculum is a **direct `dict[int, CurriculumDay]`
lookup**. No embeddings, no vector store — adding retrieval infrastructure to
look up 31 rows would be complexity without a problem.

**The day number is the only reliable join key.** Mission titles in
`candidates.json` drift from the curriculum:

| Mission title | Curriculum title (authoritative) |
|---|---|
| "Retrieval & Matching Engine" | "The Retrieval & Matching Engine" |
| "Function Calling & Structured Outputs" | "Advanced Prompting: Function Calling & Structured Outputs" |
| "LangChain Agents" | "Agentic Frameworks: LangChain Agents & Tool Use" |
| "Streaming Responses" | "Full-Stack Integration & Streaming Responses" |

Also note `modules[].days` is an inclusive `[start, end]` **range**, not an
enumeration — `curriculum/loader.py` expands it.

Objectives drive question quality. Day 10 lists *"build a query router that
decides between SQL, vector search, or hybrid retrieval"*, which yields:

> *"Suppose a healthcare chatbot receives both structured claims questions and
> policy-document questions. How would you decide whether to use SQL, vector
> search, or both?"*

rather than *"what is retrieval?"*.

### Eligibility ladder

Some candidates skipped most of the cohort, so the planner widens its pool until
it can guarantee four days:

1. Passed days (`strong` / `completed` / `needs_probe`) — the only tier treated as *"you built this"*
2. Failed days — cautious foundational probing
3. Other days in modules the candidate actually touched
4. Core AI days from the curriculum

Tiers 2–4 are asked **conceptually**. The question prompt receives an explicit
"did this candidate complete this day?" flag, and the fallback generator swaps
its templates accordingly. Explicitly skipped days are excluded at every tier.
`SETUP` days are dropped entirely unless coverage would otherwise fail — a
28-year Distinguished Engineer should not be asked about installing VS Code.

---

## 8. Adaptive interview logic

After every answer the evaluator returns a structured rubric (1–5 on
correctness, depth, clarity, practical understanding, plus strong signals,
missing concepts, misconceptions and claims worth probing). `interview/policy.py`
then picks the next move — in strict priority order:

1. **Completion** — if minimums are met, finish (after one last loop back to any unresolved claim).
2. **Coverage pressure** — if remaining questions are only just enough to reach four days, force a topic switch.
3. **Depth cap** — at most two consecutive follow-ups on one topic.
4. **Delayed memory** — circle back to an earlier claim.
5. **Misconception** → `CHALLENGE_ASSUMPTION`.
6. **Weak answer** → `CLARIFY` (narrower question, not "can you elaborate?"), and if clarification already failed, move on.
7. **Strong answer** → `ASK_SCENARIO`, or switch once the topic is assessed.
8. **Otherwise** → honour the evaluator's suggestion if it is sane.

Difficulty moves `foundation → intermediate → advanced` on a mean ≥ 3.75 and
back down on ≤ 2.25, clamped at both ends.

### Completion rule

```python
substantiveQuestionCount >= 8  AND  distinct(coveredDays) >= 4
```

Enforced in `interview/coverage.py:minimums_met`, checked again at the moment of
finishing. Greetings, administrative prompts and the closing line are recorded
with `substantive=False` and never counted.

---

## 9. State management

The supplied `sessionId` is the key. We never generate a replacement.

```python
sessions: dict[str, InterviewState] = {}   # interview/store.py, thread-safe
```

`InterviewState` holds the transcript, plan, coverage counters, asked concepts,
difficulty, follow-up depth, evidence, remembered claims, competency map and
final feedback. In-memory is the right call for a hackathon; `SessionStore` is
small enough that swapping in Redis is one class.

Repeat-request behaviour is deliberate: sending the start payload again
**replays the opening question** instead of resetting a live interview, and
messaging a completed session replays its final feedback verbatim — so a
retrying evaluator always sees consistent results.

---

## 10. Frontend

React + Vite + TypeScript. Candidate cards (name, role, experience, education),
a chat view, and a final feedback panel rendering the backend schema verbatim.

Progress shows **"Question 4+"**, never "4 of 8" — follow-ups legitimately
extend an interview. Numeric scores, difficulty, evaluator reasoning and
attempt-derived weakness labels are never sent to the browser: the API response
is only `reply`, `done` and eventually `feedback`.

---

## 11. Setup

Requires Python 3.10+ and Node 18+.

```bash
cp .env.example .env      # then add your key
```

### Backend

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate           # Windows
# source .venv/bin/activate      # macOS / Linux
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Serves on <http://127.0.0.1:8000>. Check `GET /health`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Opens <http://localhost:5173>. The Vite dev server proxies `/api` to port 8000,
so no frontend configuration is needed locally.

### Tests

```bash
cd backend
.venv/Scripts/python -m pytest          # 96 tests, no API calls, ~3s
```

```bash
cd frontend
npm run typecheck
npm run build
```

---

## 12. Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `openai` | `openai` \| `mock` \| `none` |
| `OPENAI_API_KEY` | — | Required for `openai`. Whitespace and stray quotes are stripped automatically. |
| `LLM_BASE_URL` | OpenAI | Point at **any OpenAI-compatible gateway** (Groq, OpenRouter, Together, vLLM, Ollama). |
| `LLM_MODEL` | `gpt-4o-mini` | Model id for every call. |
| `LLM_TIMEOUT_SECONDS` | `30` | Per-request timeout. |
| `LLM_MAX_RETRIES` | `2` | Retries on malformed structured output. |
| `MIN_SUBSTANTIVE_QUESTIONS` | `8` | Completion gate. |
| `MIN_CURRICULUM_DAYS` | `4` | Completion gate. |
| `MAX_QUESTIONS` | `12` | Upper bound; never allows finishing below the minimums. |
| `CORS_ORIGINS` | `*` | Comma-separated origins. |
| `HOST` / `PORT` | `0.0.0.0` / `8000` | Bind settings. |
| `DATA_DIR` | repo root | Where `curriculum.json` / `candidates.json` live. |
| `VITE_API_BASE_URL` | *(unset)* | Frontend only; set when deployed separately. |

Keys are read from the environment only. `.env` is git-ignored; `.env.example`
is committed.

**No API key?** The app still runs. `LLM_PROVIDER=none` (or a missing key)
falls back to curriculum-grounded question templates and deterministic
evidence-based feedback, and every guarantee still holds.

---

## 13. Deployment

The backend binds `0.0.0.0`, honours `$PORT`, reads all configuration from the
environment and never assumes localhost.

**One URL for everything.** The root `Dockerfile` is a two-stage build: Node
compiles the React app, then the Python image serves that build *and* the API
from a single process. `/api/*` and `/health` hit the routes; everything else
falls through to the SPA. No CORS configuration, no second deployment, no
`VITE_API_BASE_URL` to keep in sync.

```bash
docker build -t interview-agent .
docker run -p 8000:8000 -e OPENAI_API_KEY=sk-... interview-agent
```

**Render (one click)** — `render.yaml` is committed. Create a Blueprint from
the repo; Render builds the Dockerfile and prompts for `OPENAI_API_KEY`
(marked `sync: false`, so the secret is never stored in the repo). Health check
is wired to `/health`.

**Railway / Fly.io** — same root `Dockerfile`, set `OPENAI_API_KEY`.

**Vercel (frontend only)** — `frontend/vercel.json` is committed. Set the Vercel
project's root directory to `frontend` and add `VITE_API_BASE_URL` pointing at
the deployed backend, then set `CORS_ORIGINS` on the backend to the Vercel
origin.

> **Why the backend cannot go on Vercel as-is.** Sessions live in a
> process-local dict (`interview/store.py`). Vercel's Python functions are
> serverless and ephemeral: consecutive requests in one interview can land on
> different instances, so turn 4 would 404 with "unknown sessionId" even though
> turn 3 worked. It may *appear* fine in light testing, which makes it a
> particularly bad demo risk. Either deploy the backend somewhere with a
> long-lived process (Render/Railway/Fly, above), or swap `SessionStore` for a
> Redis/Vercel-KV implementation first — the class is deliberately small enough
> that this is a contained change.

---

## 14. Technology choices and trade-offs

| Choice | Why | Trade-off accepted |
|---|---|---|
| FastAPI + Pydantic | Request validation and the response contract are enforced by types, which is exactly what a strict evaluator tests. | — |
| Explicit state machine, no LangGraph/CrewAI | A judge can find question generation, evaluation, state, completion rules and feedback in five named files in under a minute — and change one in 20 minutes. | Less impressive-sounding than "multi-agent". |
| `dict` lookup, no vector DB | 31 structured records keyed by integer. | None; retrieval here would be theatre. |
| In-memory sessions | Correct scope for a hackathon; trivially swappable. | Restart loses interviews; no horizontal scaling. |
| `json_object` + schema-in-prompt + Pydantic validation | Works on *every* OpenAI-compatible gateway, not just OpenAI's strict `json_schema`. | One extra validation/retry round-trip in rare cases. |
| LLM for semantics only | Guarantees cannot be argued away by a model having a bad day. | The model cannot shorten an interview it thinks is over. |

---

## 15. Known limitations

- **Sessions are in-memory.** A restart drops interviews, and multiple replicas need sticky routing or a shared store.
- **Interview quality tracks model quality.** With `gpt-4o-mini` the follow-ups are good; a stronger model gives noticeably sharper probes. With no model at all the fallbacks are competent but visibly more templated.
- **Full transcript in context.** Fine at 8–12 questions; a much longer interview would need the compact evidence summary (already collected in `state.demonstrated` / `state.uncertain`) to replace the raw tail.
- **Rubric is not calibrated against human scores.** It is consistent, not validated.
- **English only**, and text only.
- **No rate limiting or auth** — the spec requires an open endpoint. Add both before exposing publicly.
- **One cross-topic question per interview**, and only after question 4.
- **Delayed memory is capped at two callbacks per interview.** Without the cap the evaluator's paraphrasing made the interview loop on a single claim; two is a deliberate ceiling, not a tuning accident.
- **Interviews run 8–12 questions.** The extra turns come from follow-ups and memory callbacks, which is why the UI shows "Question 4+" rather than a fraction.

---

## 16. Next improvements

1. **Retrieval-quality evaluation of the interviewer itself** — a labelled set of (candidate profile → expected topics) pairs, scored automatically, so prompt changes can be measured rather than eyeballed.
2. **Redis-backed sessions** — removes the single-replica constraint and makes interviews resumable.
3. **Interviewer calibration against human raters** — score a sample of transcripts by hand and tune the rubric thresholds in `policy.py` to match.

---

## 17. AI usage

See [AI_USAGE.md](AI_USAGE.md).
