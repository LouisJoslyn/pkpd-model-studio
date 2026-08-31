"""
Per-chat-session results archive: each browser chat session gets its own
timestamped subfolder under dashboard/results/ (created on the first
message, named from that first message), and every simulate call made
during that session gets recorded there durably -- the model, the exact
run specs (doses/params) that produced each figure, the figure itself,
the summary/threshold output, and the surrounding chat turn -- so results
survive after the in-memory chat session ends and can be reviewed later
without re-running anything.

This is pure archiving: it does not change what the agent sees or does,
it just mirrors what already happened into results/<timestamp>_<slug>/.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime
from typing import Any


def _slugify(text: str, max_len: int = 40) -> str:
    text = text.strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = text.strip("-")
    if not text:
        text = "chat"
    return text[:max_len].rstrip("-")


class SessionRecorder:
    """One instance per live PkpdAgentSession. Created lazily on the first
    user message (so the folder name can be derived from it)."""

    def __init__(self, results_root: str, figures_dir: str, first_message: str):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        slug = _slugify(first_message)
        self.dir = os.path.join(results_root, f"{ts}_{slug}")
        self.figures_dir = os.path.join(self.dir, "figures")
        os.makedirs(self.figures_dir, exist_ok=True)
        self._source_figures_dir = figures_dir
        self.manifest_path = os.path.join(self.dir, "session.json")
        self.transcript_path = os.path.join(self.dir, "transcript.md")
        self._turns: list[dict[str, Any]] = []
        self._started_at = datetime.now().isoformat(timespec="seconds")
        self._first_message = first_message
        self._write_transcript_header()
        self._flush_manifest()

    def record_turn(self, user_message: str, turn, tool_records: list[dict[str, Any]]) -> None:
        """`turn` is an agent.TurnResult; `tool_records` is a list of
        {tool, input, result} dicts (result already parsed from JSON where
        possible) built by the caller from the raw SDK messages."""
        copied_figures = []
        for fname in turn.figures:
            src = os.path.join(self._source_figures_dir, fname)
            if os.path.isfile(src):
                dst = os.path.join(self.figures_dir, fname)
                try:
                    # Move (not copy) -- the session folder is the figure's
                    # one permanent home; the live UI reads it back from
                    # there via /api/figures (server.py falls back to
                    # searching dashboard/results/*/figures/ once a file
                    # is no longer in the shared backend/figures/ cache).
                    shutil.move(src, dst)
                    copied_figures.append(fname)
                except OSError:
                    pass

        entry = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "user_message": user_message,
            "assistant_text": turn.text,
            "tool_calls": tool_records,
            "figures": copied_figures,
            "cost_usd": turn.cost_usd,
            "is_error": turn.is_error,
            "raw_error": turn.raw_error,
        }
        self._turns.append(entry)
        self._flush_manifest()
        self._append_transcript(entry)

    def _write_transcript_header(self) -> None:
        with open(self.transcript_path, "w") as f:
            f.write(f"# PK/PD dashboard session\n\n")
            f.write(f"Started: {self._started_at}\n\n")
            f.write(f"First message: {self._first_message}\n\n---\n")

    def _append_transcript(self, entry: dict[str, Any]) -> None:
        lines = [f"\n## {entry['timestamp']}\n", f"**User:** {entry['user_message']}\n"]
        for tc in entry["tool_calls"]:
            if tc["tool"].endswith("simulate"):
                inp = tc["input"]
                lines.append(
                    f"\n*Called simulate* — model=`{inp.get('model')}`, "
                    f"t_end={inp.get('t_end')}, runs={[r.get('label') for r in inp.get('runs', [])]}\n"
                )
        lines.append(f"\n**Assistant:** {entry['assistant_text']}\n")
        if entry["figures"]:
            lines.append(f"\n**Figures:** {', '.join(entry['figures'])}\n")
        if entry["is_error"]:
            lines.append(f"\n**Error:** {entry['raw_error']}\n")
        with open(self.transcript_path, "a") as f:
            f.write("".join(lines))

    def _flush_manifest(self) -> None:
        with open(self.manifest_path, "w") as f:
            json.dump(
                {
                    "started_at": self._started_at,
                    "first_message": self._first_message,
                    "turns": self._turns,
                },
                f,
                indent=2,
                default=str,
            )
