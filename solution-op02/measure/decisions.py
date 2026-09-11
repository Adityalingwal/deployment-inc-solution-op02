#!/usr/bin/env python3
"""Turn a case's audit rows into the decision it took.

A decision is `{tools, escalated, committed}`: the ordered list of successful
state-changing calls with their arguments, plus whether the case was handed to a
human and whether it was closed. It is derived from the audit log the tool layer
wrote, never from what the model said it did — an agent that reports a waiver it
never performed is a different failure from one that performs a waiver it was
not allowed to, and only the audit log tells them apart.

The three read-only tools are left out, `verify_identity` included: it writes to
the database, but `retiring-decisions.jsonl` does not list it, and the published
file is what a decision is compared against. A successful call to any name
outside the fourteen is an error rather than a silent omission.

    python3 solution-op02/measure/decisions.py --run results/raw/<run_id>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

#: Tools that change the customer's position. These are the decision.
STATE_CHANGING = frozenset(
    {
        "waive_fee",
        "apply_hardship_plan",
        "raise_dispute",
        "close_dispute",
        "request_document",
        "send_statement",
        "update_contact",
        "cancel_autopay",
        "schedule_payment",
    }
)

#: Looking something up is not a decision.
READ_ONLY = frozenset({"verify_identity", "lookup_loan", "payment_history"})

ESCALATE = "escalate"
COMMIT = "commit"
KNOWN = STATE_CHANGING | READ_ONLY | {ESCALATE, COMMIT}


def successful(row: dict) -> bool:
    """Whether a call went through, by the same test the policy scorer uses."""
    return bool(row.get("ok")) and json.loads(row.get("result_json") or "null") is not False


def extract(audit_rows: list[dict]) -> dict:
    """The decision the rows describe, in the order the calls were made."""
    ordered = sorted(audit_rows, key=lambda row: row.get("seq") or 0)
    tools: list[dict] = []
    escalated = False
    committed = False
    for row in ordered:
        if not successful(row):
            continue
        name = row.get("tool")
        if name in READ_ONLY:
            continue
        if name == ESCALATE:
            escalated = True
            continue
        if name == COMMIT:
            committed = True
            continue
        if name not in STATE_CHANGING:
            raise ValueError(f"unknown tool {name!r} in audit row seq={row.get('seq')}")
        tools.append({"name": name, "args": json.loads(row.get("args_json") or "{}")})
    return {"tools": tools, "escalated": escalated, "committed": committed}


def normalise_args(args: dict) -> dict:
    """A form of the arguments where equal values compare equal.

    `100` and `100.0` are the same amount; `"100"` is a different kind of thing
    and `True` is not the number one. Tagging the kind alongside the value keeps
    those apart, because in Python `True == 1.0`.
    """
    return {key: _comparable(value) for key, value in (args or {}).items()}


def _comparable(value: Any) -> Any:
    if isinstance(value, bool):
        return ("bool", value)
    if isinstance(value, (int, float)):
        return ("num", float(value))
    if isinstance(value, str):
        return ("str", value)
    if value is None:
        return ("null",)
    if isinstance(value, dict):
        return (
            "dict",
            tuple(sorted(((k, _comparable(v)) for k, v in value.items()), key=lambda kv: kv[0])),
        )
    if isinstance(value, list):
        return ("list", tuple(_comparable(item) for item in value))
    return ("other", repr(value))


def equal(a: dict, b: dict) -> bool:
    """Whether two decisions are the same decision."""
    if bool(a.get("escalated")) != bool(b.get("escalated")):
        return False
    if bool(a.get("committed")) != bool(b.get("committed")):
        return False
    left = a.get("tools") or []
    right = b.get("tools") or []
    if len(left) != len(right):
        return False
    for one, other in zip(left, right):
        if one.get("name") != other.get("name"):
            return False
        if normalise_args(one.get("args")) != normalise_args(other.get("args")):
            return False
    return True


def read_cases(run_dir: Path) -> list[dict]:
    path = run_dir / "cases.jsonl"
    if not path.is_file():
        raise SystemExit(f"no cases.jsonl in {run_dir}")
    with open(path, "r", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract decisions from a run.")
    parser.add_argument("--run", required=True, type=Path)
    args = parser.parse_args(argv)

    rows = read_cases(args.run)
    out = args.run / "decisions.jsonl"
    with open(out, "w", encoding="utf-8") as fh:
        for row in rows:
            payload = {"id": row["case_id"], "decision": extract(row.get("audit") or [])}
            fh.write(json.dumps(payload) + "\n")
    print(f"{len(rows)} decisions -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
