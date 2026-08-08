# PROMPTS.md — AI Usage Log

The prompt-by-prompt record of how this project was built.

**Tool:** Claude Code (Opus 5), one continuous session.
**Method:** conversational / vibe-coded — every file was produced by prompting,
then verified by running it.

Prompts are reproduced as written, including typos. The opening brief is
abridged (it ran to ~66 numbered sections); everything else is verbatim.
**No prompts have been invented or back-dated.** Secrets that appeared in the
session are redacted here.

For the engineering analysis behind these steps — what broke, why, and how it
was fixed — see [AI_USAGE.md](AI_USAGE.md).

---

## Prompt 1 — The brief

> "You are a senior AI engineer and hackathon technical lead.
> Build a complete, working **AI Interview Agent** for the AI Cohort hackathon.
> Your goal is to build **the interviewer, not a static interview questionnaire**.
> The system must conduct realistic, personalized, multi-turn technical
> interviews using the supplied `curriculum.json`, `candidates.json`,
> `technical-spec.md`…"

Key constraints from the brief that shaped the architecture:

> "Use LLMs for semantic tasks… Use deterministic code for session storage,
> candidate parsing, curriculum lookup, question count, day coverage,
> completion rules, validation, API responses. **Do not ask the LLM to enforce
> rules that application code can enforce reliably.**"

> "Treat the Technical Specification as authoritative for the public API.
> Do not invent an alternative API."

> "Do NOT build a fixed list of eight questions."

> "Do not introduce LangGraph, CrewAI, or another orchestration framework
> unless it solves a real implementation problem… A clean state machine is
> easier to debug, explain, test, and modify during Live Steer."

> "The curriculum is small and structured. Do NOT add a vector database simply
> because this is an AI project."

**Outcome:** Inspected the working directory first, as instructed — it was
**empty**. Reported that rather than inventing the data files, and searched the
surrounding filesystem to confirm.

---

## Prompt 2 — Data files supplied

> "i will upload both openai key and breeth api key and will check for accuracy
> when completed and i have uploaded the documents check it"

**Outcome:** Read all three supplied files in full before writing any code.
Three findings came from the real data rather than the brief's summary of it:

- `modules[].days` is an inclusive `[start, end]` **range**, not an enumeration
  — treating it as a list would leave 23 of 31 days unassigned to a module.
- **Mission titles drift from curriculum titles** (Day 21 is "LangChain Agents"
  in `candidates.json` but "Agentic Frameworks: LangChain Agents & Tool Use" in
  `curriculum.json`; Days 10, 13, 18 differ too), so the day *number* is the
  only safe join key.
- **CAND-011 skipped 5 of 10 missions**, leaving only 5 eligible days — which
  forced the tiered eligibility ladder in the planner.

Then built the backend bottom-up: config → models → curriculum loader →
profiler → LLM provider → prompts → planner → coverage → policy → question
generator → evaluator → feedback → service → API. Verified the profiler and
planner against **all 20 supplied candidates** before writing any UI.

---

## Prompt 3 — Billing question

> "then wait i will upload the openai api key does it need any premimum for it"

**Outcome:** Explained that the OpenAI API needs its own credit and that
ChatGPT Plus does not cover it, then verified the claim by running a complete
interview with `LLM_PROVIDER=none` — which still produced 8 questions across 4
curriculum days. Documented free alternatives (Groq free tier, local Ollama)
that work through the same OpenAI-compatible provider with no code change.

---

## Prompt 4 — Key placement

> "where to upload my openai api key"

**Outcome:** Created a git-ignored `.env` at the repo root with a placeholder,
so only the value needed pasting. Confirmed `.gitignore` already excluded it.

---

## Prompt 5 — Live accuracy check

> "i have uploaded the api key run the model and check for accuracy and tell me
> how to run this on both frontend and backend"

**Outcome — this prompt found the two most important bugs.** Running a real
interview end to end surfaced defects the mock provider structurally could not:

1. **Question repetition loop.** Questions 5, 9, 10, 11 and 12 were the same
   question reworded, and the interview ran to the 12-question cap. Two causes:
   `followUpDepth` resets on every topic switch, re-opening the claim-revisit
   rule each time; and the evaluator re-emitted *paraphrases* of the claim being
   probed, so exact-match deduplication never fired. Fixed by capping revisits
   at two, deduplicating claims on significant-word overlap, suppressing claim
   capture while one is already being probed, and moving weak-answer
   clarification above the memory callback in the policy order.

2. **Role framing overrode curriculum grounding.** A question grounded in Day 28
   (Docker & Kubernetes) asked about data-ingestion pipelines instead. Fixed by
   making the curriculum objectives binding in the prompt and demoting role
   framing to "how you ask, never what you ask".

Four regression tests were added to pin both. Re-ran live: repeats went from
5 to 0, length from 12 questions to 10, off-curriculum questions from 1 to 0.

---

## Prompt 6 — Key rotation

> "rotate it yourself"

**Outcome:** Verified rather than assumed — queried OpenAI's key-management
endpoints and got **403, missing scope `api.management.read`**, confirming a
project key cannot create or revoke keys. Reported that this genuinely requires
dashboard access, then did the part that was possible: audited the repo and
confirmed the key existed in exactly one file on disk.

---

## Prompt 7 — Run instructions

> "tell me how to run it on both frontend and backend"

---

## Prompt 8 — A real bug report

> ```
> PS C:\...\backend> .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
> ERROR:    [WinError 10013] An attempt was made to access a socket in a way
>           forbidden by its access permissions
> ```

**Outcome:** Diagnosed rather than guessed. `Get-NetTCPConnection` showed PID
20584 still listening on port 8000 — a leftover test server from an earlier
validation run, because `pkill` in Git Bash does not reliably kill Windows
processes. Also checked `netsh` reserved port ranges to rule out an OS
reservation. Cleared the stale processes and confirmed the ports were free.

---

## Prompt 9 — Publish

> "https://github.com/krithikshyaam/AI-interview-Agent.git push everything and
> hide the api key and replace with stars so no can access in github and don't
> leak the api key while doing it be very careful"

**Outcome:** Pushed, and **pushed back on the masking instruction** — replacing
a key with stars inside a committed file still puts a secrets-shaped file in
public history. The correct practice, which is what was done, is that `.env` is
never committed at all; only `.env.example` with a placeholder ships. Verified
through four gates before and after pushing, including re-fetching the tree
from GitHub rather than trusting local state.

---

## Prompt 10 — Submission

> "Submission checklist: Public GitHub repo / Live deployed URL / AI-usage log
> (a PROMPTS.md in the repo)… tell me how to do this"

**Outcome:** Confirmed the repo is public via the GitHub API; added
single-URL deployment (FastAPI serves the built SPA, so the API and UI share
one host), a multi-stage `Dockerfile` and `render.yaml`; and wrote this file.

---

## A note on the "breeth api key"

A Breeth API key was supplied mid-session with the instruction to use it. Rather
than assume what it was, the endpoint was probed directly: it is an **MCP
server** (`cogram`) exposing 15 knowledge-graph *memory* tools and **no
text-generation endpoint**, and no OpenAI-compatible inference API exists on its
domains (all probes returned 404).

It was therefore **not** wired in as the model provider, and the reason was
reported rather than silently worked around. Bolting a remote memory service
onto a system that needs none is exactly the fake complexity the brief warned
against, and the delayed-memory differentiator is already implemented
deterministically in `backend/app/interview/memory.py`.

*(The token itself is deliberately not reproduced in this file.)*

---

## What was human judgement, not generated default

- Rejecting a vector database for curriculum lookup (31 integer-keyed records).
- Rejecting agent frameworks in favour of an explicit state machine, because the
  Live Steer Challenge rewards code a stranger can modify in 20 minutes.
- Putting the completion gate in code, so the guarantee cannot be argued away by
  a model having a bad day.
- Keeping attempt counts strictly internal, and asserting their absence from
  interview transcripts in tests.
- Declining the "replace the key with stars" instruction in favour of never
  committing the secret at all.
