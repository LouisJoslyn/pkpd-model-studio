"""
Run all 20 case studies live through the real dashboard agent (Claude Agent
SDK, in-process pkpd tool server) and record the outcome of each: full text
transcript, every tool call made (with arguments), any figure(s) produced,
API cost, wall-clock time, and a heuristic PASS/FAIL/REVIEW verdict.

Each case study is a fresh, independent conversation (no shared history),
run sequentially to keep behavior easy to attribute to one prompt at a
time. Results are written incrementally to results/live_test_results.json
and results/live_test_report.md so partial progress survives if the run is
interrupted.

Usage: python tests/run_live_tests.py [case_id ...]
  (with no args, runs all 20; with args, runs only the named case ids)
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "backend"))
sys.path.insert(0, os.path.join(HERE, ".."))

from case_studies import CASE_STUDIES  # noqa: E402
from agent import PkpdAgentSession  # noqa: E402
from tools import FIGURES_DIR  # noqa: E402

RESULTS_DIR = os.path.join(HERE, "results")
os.makedirs(RESULTS_DIR, exist_ok=True)
JSON_PATH = os.path.join(RESULTS_DIR, "live_test_results.json")
MD_PATH = os.path.join(RESULTS_DIR, "live_test_report.md")


def _verdict(case: dict, turn) -> tuple[str, str]:
    """Heuristic pass/fail: did it call `simulate` at least once, did it not
    error out, and (if the case implies a plot) did a figure get produced?
    This is not a substitute for reading the transcript -- it just flags
    cases worth a closer look."""
    if turn.is_error:
        return "FAIL", f"agent turn errored: {turn.raw_error}"
    sim_calls = [tc for tc in turn.tool_calls if tc["tool"] == "mcp__pkpd__simulate"]
    if not sim_calls:
        return "FAIL", "never called the simulate tool"
    wants_plot = "plot" in case["prompt"].lower()
    if wants_plot and not turn.figures:
        return "REVIEW", "prompt asked for a plot but no figure was recorded"
    if not turn.text.strip():
        return "REVIEW", "no text summary returned"
    n_runs = sum(len(tc["input"].get("runs", [])) for tc in sim_calls)
    if n_runs == 0:
        return "REVIEW", "simulate was called with zero runs"
    return "PASS", f"{len(sim_calls)} simulate call(s), {n_runs} run(s) total, {len(turn.figures)} figure(s)"


async def run_one(case: dict) -> dict:
    t0 = time.time()
    async with PkpdAgentSession() as session:
        turn = await session.send(case["prompt"])
    elapsed = time.time() - t0
    verdict, reason = _verdict(case, turn)
    return {
        "id": case["id"],
        "model": case["model"],
        "title": case["title"],
        "prompt": case["prompt"],
        "verdict": verdict,
        "verdict_reason": reason,
        "response_text": turn.text,
        "tool_calls": turn.tool_calls,
        "figures": turn.figures,
        "cost_usd": turn.cost_usd,
        "elapsed_s": round(elapsed, 1),
        "is_error": turn.is_error,
        "raw_error": turn.raw_error,
    }


def _write_incremental(results: list[dict]):
    with open(JSON_PATH, "w") as f:
        json.dump(results, f, indent=2)

    lines = ["# Live case-study test report", ""]
    counts = {"PASS": 0, "FAIL": 0, "REVIEW": 0}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    lines.append(f"**{len(results)}/20 run.** PASS={counts.get('PASS',0)}  REVIEW={counts.get('REVIEW',0)}  FAIL={counts.get('FAIL',0)}")
    lines.append("")
    for r in results:
        lines.append(f"## {r['id']} — {r['title']} ({r['model']})  [{r['verdict']}]")
        lines.append(f"*{r['verdict_reason']}* — cost ${r['cost_usd']:.4f}  time {r['elapsed_s']}s" if r["cost_usd"] is not None else f"*{r['verdict_reason']}*")
        lines.append("")
        lines.append(f"**Prompt:** {r['prompt']}")
        lines.append("")
        lines.append(f"**Response:**\n\n{r['response_text']}")
        lines.append("")
        if r["figures"]:
            lines.append(f"**Figures:** {', '.join(r['figures'])}")
            lines.append("")
        lines.append(f"**Tool calls:** {len(r['tool_calls'])}")
        for tc in r["tool_calls"]:
            lines.append(f"  - `{tc['tool']}` args: `{json.dumps(tc['input'])[:400]}`")
        lines.append("\n---\n")

    with open(MD_PATH, "w") as f:
        f.write("\n".join(lines))


def _load_existing() -> dict[str, dict]:
    if not os.path.exists(JSON_PATH):
        return {}
    with open(JSON_PATH) as f:
        return {r["id"]: r for r in json.load(f)}


async def main(only_ids: list[str] | None = None):
    cases = CASE_STUDIES if not only_ids else [c for c in CASE_STUDIES if c["id"] in only_ids]
    # Merge into any existing results file (keyed by case id) rather than
    # clobbering it -- so re-running a subset of cases (e.g. after a fix)
    # doesn't destroy results for the cases not re-run this time.
    existing = _load_existing()
    for i, case in enumerate(cases, 1):
        print(f"[{i}/{len(cases)}] Running {case['id']}: {case['title']} ...", flush=True)
        try:
            r = await run_one(case)
        except Exception as exc:
            r = {
                "id": case["id"], "model": case["model"], "title": case["title"], "prompt": case["prompt"],
                "verdict": "FAIL", "verdict_reason": f"exception: {type(exc).__name__}: {exc}",
                "response_text": "", "tool_calls": [], "figures": [], "cost_usd": None,
                "elapsed_s": None, "is_error": True, "raw_error": str(exc),
            }
        existing[case["id"]] = r
        print(f"    -> {r['verdict']}: {r['verdict_reason']}", flush=True)
        # Preserve CASE_STUDIES order in the written report regardless of
        # which subset was just (re-)run.
        ordered = [existing[c["id"]] for c in CASE_STUDIES if c["id"] in existing]
        _write_incremental(ordered)

    results = [existing[c["id"]] for c in CASE_STUDIES if c["id"] in existing]
    total_cost = sum(r["cost_usd"] for r in results if r["cost_usd"])
    print(f"\nDone. Total cost: ${total_cost:.4f}. Report: {MD_PATH}")


if __name__ == "__main__":
    only = sys.argv[1:] or None
    asyncio.run(main(only))
