# PK/PD Model Studio — dashboard

A three-pane dashboard (file tree / chat / figures — Cowork-style layout)
for the `pkpd_model_library`, backed by a real Claude agent with the
model library wired in as tools.

## Architecture

- **Backend** (`backend/`): FastAPI app (`server.py`) + a Claude agent
  (`agent.py`) built on the **Claude Agent SDK** (`claude-agent-sdk`), not
  the raw Anthropic API — it authenticates however the ambient `claude` CLI
  is logged in (subscription login via `claude login`, the same auth this
  environment itself uses), so **no `ANTHROPIC_API_KEY` is required**. If
  you want to bill via a pay-as-you-go API key instead, set
  `ANTHROPIC_API_KEY` in your shell before starting the server — the SDK
  picks it up the same way the `claude` CLI does.
- **Tools** (`backend/tools.py`): three in-process tools (no subprocess,
  no network hop) exposing the model library: `list_models`,
  `get_model_defaults`, and `simulate` (dose sweeps, parameter-variant
  comparisons, repeat dosing/infusions, and exact threshold-crossing
  durations, all through one general-purpose call).
- **System prompt**: built in `agent.py` from the model registry plus the
  library's own `skills/*/SKILL.md` files, so the agent always has the
  models/params/units/dosing conventions in context.
- **Frontend** (`frontend/`): plain HTML/CSS/JS, no build step. Left pane
  is a live file-tree of the library (`GET /api/tree`); middle pane is the
  chat; right pane collects every figure a simulation produces. Typing `#`
  in the composer opens a dropdown of the four models (from
  `GET /api/models`) — selecting one inserts its canonical `#trigger` token.

## Running it

```bash
cd pkpd_model_library/dashboard/backend
pip install -r ../requirements.txt   # fastapi, uvicorn, claude-agent-sdk, + the library's own deps
python server.py                      # or: uvicorn server:app --port 8420
```

Then open http://localhost:8420/. Each browser session gets its own
multi-turn `PkpdAgentSession` (keyed by a `session_id` the frontend
generates), so conversation context (previously discussed doses/params)
carries across messages until you click "New chat".

## Live-tested

`tests/case_studies.py` defines 20 natural-language case studies (5 per
model) — dose-response sweeps, repeat dosing, infusion vs bolus, SC vs IV,
parameter-variant/scenario comparisons (including an explicitly-caveated
illustrative species/allometric-scaling comparison per relevant model), and
mechanism-specific questions (target suppression duration, IDR variant
comparison, tissue target expression). `tests/run_live_tests.py` runs each
one through the real agent (fresh conversation per case) and records the
full transcript, every tool call, every figure, cost, and a heuristic
verdict to `tests/results/live_test_report.md` / `.json`.

**Latest full run: 20/20 PASS** (heuristic: called `simulate`, produced a
figure when asked, gave a non-empty summary), total cost ~$1.30. A
follow-up manual QA pass over all 20 transcripts found the numeric
reasoning and unit handling correct throughout, and confirmed the two
species-comparison cases explicitly and prominently caveat their scaled
parameters as illustrative, not validated species-specific data.

**Known imperfection**: two cases asked "how many days does X stay above
some threshold" — a question the `simulate` tool's `thresholds` argument
answers exactly (interpolated crossing time from the real simulated
curve, not an eyeballed guess). The agent used it correctly for one of the
two on this run (TMDD-04) but fell back to eyeballing an approximate range
from the summary table for the other (TMDD-02) instead of calling
`thresholds` — LLM tool-choice is not perfectly deterministic run to run.
The estimate it gave was still reasonable and clearly marked with "~"
(no false precision), but it's a known inconsistency worth watching; the
system prompt now explicitly directs the agent to `thresholds` for exactly
this question type, which should make it use it more consistently, but
periodically spot-check duration-type answers against a `thresholds` call
yourself if this matters for your use case.

## Results archive

Every chat session is durably archived to `dashboard/results/<timestamp>_<slug>/`
as it happens (created on the first message, named from it) --
`session_recorder.py` mirrors each turn there:

- `session.json` -- structured record of every turn: the user's message,
  the assistant's reply, every `simulate` tool call's exact input (model,
  doses, parameter overrides, t_end, species) and output (summary stats,
  threshold crossings), cost, and errors.
- `transcript.md` -- the same session as a readable chat log.
- `figures/` -- a copy of every PNG produced during that session, so the
  figure and the exact parameters that generated it stay together even
  after the live `backend/figures/` cache is cleared or the browser tab
  is closed.

This is pure archiving on top of the existing chat flow -- it doesn't
change what the agent does or sees, and nothing needs to be enabled. The
folder is visible in the dashboard's left-pane file tree (unlike
`dashboard/tests/results/`, which stays hidden as internal test output).

## Extending

- Add a model: register it as usual in `core/registry.py`; `list_models`
  and the frontend's `#` dropdown pick it up automatically, no dashboard
  changes needed.
- Add a tool: define it in `tools.py` with `@tool(...)`, add it to
  `PKPD_SERVER`'s `tools=[...]` list, and add its name to
  `PkpdAgentSession`'s `allowed_tools` in `agent.py`.
- The frontend has no build step — edit `frontend/*.html/css/js` directly
  and refresh.
