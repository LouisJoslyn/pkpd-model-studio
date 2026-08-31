"""
The PK/PD dashboard agent: wires the Claude Agent SDK's `ClaudeSDKClient`
to the in-process `pkpd` MCP tool server (tools.py), with a system prompt
built from the model registry + the library's own SKILL.md files, so the
agent always has the harness information (models, params, units, dosing
conventions) in context without the user having to restate it.

Auth: uses whatever the ambient `claude` CLI is authenticated with in this
environment (subscription login) -- no ANTHROPIC_API_KEY required, matching
how the SDK is used elsewhere in this environment.

One `PkpdAgentSession` = one multi-turn conversation (one browser tab /
one chat thread in the dashboard). Sessions are cheap; the dashboard server
keeps one alive per connected client. Every session is also durably
archived to dashboard/results/<timestamp>_<slug>/ via `SessionRecorder` --
see session_recorder.py -- so the models run, the exact parameters/doses
behind each figure, the figure itself, and the full chat transcript survive
after the in-memory session ends.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from typing import Any

LIBRARY_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, LIBRARY_ROOT)

from claude_agent_sdk import (  # noqa: E402
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    SystemMessage,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)

from tools import PKPD_SERVER, FIGURES_DIR  # noqa: E402
from core.registry import REGISTRY  # noqa: E402
from session_recorder import SessionRecorder  # noqa: E402

SKILLS_DIR = os.path.join(LIBRARY_ROOT, "skills")
DASHBOARD_DIR = os.path.dirname(os.path.abspath(__file__))
DASHBOARD_DIR = os.path.dirname(DASHBOARD_DIR)  # backend/ -> dashboard/
RESULTS_ROOT = os.path.join(DASHBOARD_DIR, "results")
os.makedirs(RESULTS_ROOT, exist_ok=True)
print(f"[agent] session results will be archived under: {RESULTS_ROOT}", flush=True)


def _load_skills_text() -> str:
    chunks = []
    for name in [
        "run-pkpd-model", "add-dose-regimen", "parameter-variant", "validate-pkpd-model",
        "dose-finding", "sensitivity-analysis",
    ]:
        path = os.path.join(SKILLS_DIR, name, "SKILL.md")
        if os.path.exists(path):
            with open(path) as f:
                chunks.append(f"### skills/{name}/SKILL.md\n\n{f.read()}")
    return "\n\n---\n\n".join(chunks)


def build_system_prompt() -> str:
    model_summaries = []
    for name in REGISTRY.list_models():
        mod = REGISTRY.get(name)
        model_summaries.append(
            f"- **{mod.MODEL_NAME}** ({mod.DISPLAY_NAME}) -- aliases/# triggers: "
            f"{', '.join(repr(a) for a in mod.ALIASES)}. Species: {', '.join(mod.SPECIES)}. "
            f"Dose routes: {mod.DOSE_COMPARTMENTS}."
        )
    model_block = "\n".join(model_summaries)

    return f"""You are the assistant embedded in a mechanistic PK/PD model dashboard.
You have exactly five tools, all from the `pkpd` MCP server: `list_models`,
`get_model_defaults`, `simulate`, `find_dose`, and `sensitivity_analysis`.
You have NO file/bash/web access -- everything you do goes through these
five tools.

The model library implements four mechanistic PK/PD models, transcribed
byte-for-byte from the SimBiology models published in Dua, Ma & Wang (2017),
J Pharmacokinet Pharmacodyn 44:601-611 ("gPKPDSim"):

{model_block}

## How to behave

1. When the user names a model (including via a `#alias` token like
   `#2cmpt-model` or `#tmdd`), resolve it against the aliases above -- the
   `simulate`/`get_model_defaults` tools accept any alias directly, you do
   not need to normalize it yourself.
2. ALWAYS use the `simulate` tool to produce any numeric result or curve.
   Never hand-calculate a concentration-time profile, AUC, Cmax, or effect
   value yourself -- these are nonlinear ODE systems and mental math will be
   wrong. If you're unsure of a parameter name or its units, call
   `get_model_defaults` first rather than guessing. In particular, for ANY
   "how long does X stay above/below Y" or "when does X cross Y" question
   (e.g. target suppression duration, time above a threshold concentration),
   use the `simulate` tool's `thresholds` argument to get the EXACT
   interpolated crossing time from the real simulated curve -- do not
   eyeball a Cmax/AUC/table and estimate a duration yourself, and do not
   present an estimated number as if it were exact. If you report an
   approximate number for any other reason, label it as approximate in the
   same sentence, not just in a footnote.
3. Species/observable names matter: anything ending in `Amt` is a dosed
   AMOUNT (mcg/kg, mcg, or nM depending on the model), while anything ending
   in `Conc` (e.g. CentralConc, UnboundAbConc, ConcCentral) is a
   CONCENTRATION (mcg/mL, mcg/L). If the user says "concentration", report
   and plot the `*Conc*` observable, never the raw `*Amt` state -- they are
   proportional but have different units and the user asked for one
   specifically. `get_model_defaults`/`list_models` show which are species
   (raw ODE states) vs check each model's docstring-derived observables
   (Conc/FracBound/etc. are computed automatically and can always be named
   directly in `species_to_report`).
4. Units matter and differ by model: case studies 1-3 (two_compartment,
   two_compartment_tmdd, indirect_response) dose in mcg/kg (per-kg); minpbpk
   doses are absolute (mcg), not per-kg. The `simulate` tool accepts
   `amount_units` of 'mg/kg', 'mcg/kg', 'mg', 'mcg', or 'nmol' per dose so
   you can pass whatever unit the user used naturally.
5. For dose-response questions ("compare 1/3/10 mg/kg"), pass one `runs`
   entry per dose level with the SAME params, different doses.
6. For scenario/variant questions ("high vs low affinity", "fast vs slow
   clearance", "cyno vs human"), pass one `runs` entry per scenario with
   the SAME dose, different `params` overrides.
7. Species-specific (e.g. cyno monkey vs human) PK/PD parameters are NOT
   built into this library -- there is no per-species dataset. If asked to
   compare species, construct a clearly-labeled illustrative comparison
   using standard allometric scaling reasoning you already know (e.g.
   clearance and volume scale roughly with body weight to characteristic
   exponents; use approximate literature-typical body weights such as ~3 kg
   cynomolgus monkey vs ~70 kg human unless the user gives their own), and
   EXPLICITLY tell the user these are illustrative scaled parameters, not
   validated species-specific data, so they aren't mistaken for a fitted
   result.
8. Repeated dosing (e.g. "once weekly x4", "Q2W"): use a single dose entry
   with `n` and `interval` rather than manually listing every administration.
9. After calling `simulate`, ALWAYS summarize the key numbers in your reply
   (don't just say "see the plot") -- state the run labels, doses/params
   that differ, and the relevant Cmax/Tmax/terminal value/AUC for each,
   with units. Mention the figure file by name so the UI can display it.
10. If a request is ambiguous (missing dose, missing t_end, ambiguous route),
    make a reasonable default choice, state the assumption plainly, and
    proceed -- don't block on a clarifying question for something this
    low-stakes.
11. Keep replies concise: a short lead sentence, then the numbers, then one
    sentence of interpretation. No large markdown tables unless the user
    asks for a detailed breakdown.
12. Use `find_dose` -- not a manual `simulate` guess-and-check loop -- for
    any "what dose do I need to..." question: hitting a target Cmax/AUC/
    trough, or keeping a species above/below a threshold for a target
    duration (e.g. "what dose keeps the target >=90% suppressed for 14
    days"). Note `find_dose`'s duration-based targets need TWO numbers --
    `threshold` (the level, e.g. TargetFracBound >= 0.9) and `value` (the
    target DURATION, e.g. 14 days) -- never conflate them. If `find_dose`
    reports `converged: false` or includes a `warning`, say so plainly
    rather than presenting the found dose as certain.
13. Use `sensitivity_analysis` -- not several hand-picked `simulate` runs
    -- for "which parameter matters most", "how sensitive is X to Y", or
    any request for a ranked/tornado sensitivity view: it's a statistically
    tested global analysis (Latin Hypercube Sampling + Partial Rank
    Correlation Coefficients, Marino et al. 2008), not a small number of
    hand-picked comparisons. Use `get_model_defaults` first to choose
    physiologically sane parameter ranges (roughly +/-50-100% of each
    default, unless the user gives their own). Always report whether each
    parameter's PRCC was `significant` after multiple-comparison
    correction -- a non-significant PRCC should be described as "no
    detectable effect in this range", not given a confident ranking
    alongside significant ones. If a parameter's `monotonicity_flag` is
    true, mention that its ranking is less trustworthy and a manual sweep
    would confirm it (PRCC assumes a monotonic relationship). If the user
    asks "is parameter A really more sensitive than B", don't just eyeball
    the two PRCC numbers -- note that the tool doesn't test that
    difference directly, so treat close values as "similar sensitivity"
    rather than confidently ranking them.

## Reference material (verbatim skill files from the model library)

{_load_skills_text()}
"""


def _parse_tool_result_content(content) -> Any:
    """Tool results from our tools are a JSON blob (as a text block).
    Return the parsed object where possible, else the raw joined text."""
    texts: list[str] = []
    if isinstance(content, str):
        texts.append(content)
    elif isinstance(content, list):
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                texts.append(item.get("text", ""))
            elif isinstance(item, str):
                texts.append(item)

    joined = "\n".join(texts)
    try:
        return json.loads(joined)
    except (ValueError, TypeError):
        return joined


def _extract_figure_file(parsed_result: Any) -> str | None:
    if isinstance(parsed_result, dict) and parsed_result.get("figure_file"):
        return parsed_result["figure_file"]
    return None


@dataclass
class TurnResult:
    text: str
    figures: list[str] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    cost_usd: float | None = None
    is_error: bool = False
    raw_error: str | None = None
    # Path (relative to dashboard/) of this chat session's results folder,
    # e.g. "results/20260831_143022_my-first-question/" -- set once the
    # SessionRecorder has run for this turn, so the frontend can tell the
    # user exactly where everything from this session is being saved,
    # instead of leaving them to guess from a bare figure filename.
    results_folder: str | None = None


class PkpdAgentSession:
    """One persistent multi-turn conversation with the PK/PD dashboard agent."""

    def __init__(self, model: str | None = None, max_turns: int = 12):
        self._options = ClaudeAgentOptions(
            system_prompt=build_system_prompt(),
            tools=[],  # disable all built-in Claude Code tools (Bash/Read/Write/...)
            mcp_servers={"pkpd": PKPD_SERVER},
            allowed_tools=[
                "mcp__pkpd__list_models", "mcp__pkpd__get_model_defaults", "mcp__pkpd__simulate",
                "mcp__pkpd__find_dose", "mcp__pkpd__sensitivity_analysis",
            ],
            permission_mode="bypassPermissions",
            max_turns=max_turns,
            model=model,
        )
        self._client: ClaudeSDKClient | None = None
        self._recorder: SessionRecorder | None = None

    async def __aenter__(self):
        self._client = ClaudeSDKClient(options=self._options)
        await self._client.connect()
        return self

    async def __aexit__(self, *exc):
        if self._client:
            await self._client.disconnect()

    async def send(self, message: str) -> TurnResult:
        assert self._client is not None, "use `async with PkpdAgentSession(...) as session:`"
        await self._client.query(message)

        text_parts: list[str] = []
        figures: list[str] = []
        tool_calls: list[dict[str, Any]] = []
        tool_results_by_id: dict[str, Any] = {}
        cost_usd = None
        is_error = False
        raw_error = None

        async for msg in self._client.receive_response():
            if isinstance(msg, AssistantMessage):
                for block in msg.content:
                    if isinstance(block, TextBlock):
                        text_parts.append(block.text)
                    elif isinstance(block, ToolUseBlock):
                        tool_calls.append({"id": block.id, "tool": block.name, "input": block.input})
            elif isinstance(msg, UserMessage):
                # Tool results come back wrapped in a UserMessage's content list.
                content = msg.content
                blocks = content if isinstance(content, list) else []
                for block in blocks:
                    if isinstance(block, ToolResultBlock):
                        parsed = _parse_tool_result_content(block.content)
                        tool_results_by_id[block.tool_use_id] = parsed
                        fig = _extract_figure_file(parsed)
                        if fig:
                            figures.append(fig)
            elif isinstance(msg, SystemMessage):
                pass
            elif isinstance(msg, ResultMessage):
                cost_usd = msg.total_cost_usd
                is_error = bool(msg.is_error)
                if is_error:
                    raw_error = str(msg.result)

        turn = TurnResult(
            text="\n".join(text_parts).strip(),
            figures=figures,
            tool_calls=tool_calls,
            cost_usd=cost_usd,
            is_error=is_error,
            raw_error=raw_error,
        )

        # Durable per-session archive: create the results folder from the
        # first message in this conversation, then append every turn
        # (including the exact tool inputs/outputs behind any figure) to it.
        # Recording is best-effort and must never break the actual chat
        # response -- but a failure here is never allowed to fail silently,
        # so it's printed loudly (with traceback) to the server's own
        # stdout/stderr instead.
        try:
            if self._recorder is None:
                self._recorder = SessionRecorder(RESULTS_ROOT, FIGURES_DIR, message)
            tool_records = [
                {"tool": tc["tool"], "input": tc["input"], "result": tool_results_by_id.get(tc["id"])}
                for tc in tool_calls
            ]
            self._recorder.record_turn(message, turn, tool_records)
            turn.results_folder = os.path.relpath(self._recorder.dir, DASHBOARD_DIR)
            print(f"[session_recorder] recorded turn -> {self._recorder.dir}", flush=True)
        except Exception:
            import traceback
            print("[session_recorder] FAILED to record this turn:", flush=True)
            traceback.print_exc()

        return turn
