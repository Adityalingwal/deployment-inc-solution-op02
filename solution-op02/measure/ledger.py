#!/usr/bin/env python3
"""Tokens, cost and wall time per case, from the usage a run captured.

Three of the rules below come from the published material, and two are
conventions of ours.

Prices are the published rates for the two fixed models, in USD per million
tokens, and never what a gateway happened to charge. Any other model must be
given a rate on the command line with the source it came from, or its calls
price to nothing at all rather than to a guess.

Cached input is charged at the full input rate; the published price table
credits no cache discount. The cached count is still recorded.

Reasoning tokens are billed at the output rate, but providers differ on whether
the completion count already contains them: OpenAI direct includes them, and an
OpenRouter response was observed carrying `completion_tokens: 0` beside 222
reasoning tokens. Each run therefore records which convention its host follows,
and a host we have no reading for prices to nothing. Under the including
convention a call whose reasoning count exceeds its completion count is
impossible, and that stops this program rather than being priced.

A case is resolved when it committed and was not escalated; cost per resolved
case divides the run's cost by that count (D-030).

The figures here are what this repository can see. The authoritative cost of a
run is the gateway's own ledger.

    python3 solution-op02/measure/ledger.py --run results/raw/<run_id>
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import decisions  # noqa: E402

BASIS = (
    "self-captured provider usage; development estimate — the graded figure"
    " comes from the authoritative gateway ledger"
)

#: USD per million tokens, input then output. The first two rows are the
#: published price table; the candidate rows are the vendors' list prices as
#: the gateway catalogue records them (results/probes/, 2026-09-12 for the
#: first four candidates and 2026-09-23 for gpt-6-luna), keyed by the id the
#: gateway returns — with the vendor prefix where the routing rule below does
#: not strip it.
FIXED_PRICES = {
    "gpt-4.1-mini-2025-04-14": (0.40, 1.60),
    "gpt-5-mini-2025-08-07": (0.25, 2.00),
    "gpt-5.4-nano-20260317": (0.20, 1.25),
    "gpt-5.6-luna-20260709": (0.20, 1.20),
    "gpt-6-luna-20260922": (0.10, 0.50),
    "mistralai/ministral-14b-2512": (0.20, 0.20),
    "google/gemini-2.5-flash-lite": (0.10, 0.40),
}

#: Each alias has exactly one published snapshot on the provider's model page.
ALIASES = {
    "gpt-4.1-mini": "gpt-4.1-mini-2025-04-14",
    "gpt-5-mini": "gpt-5-mini-2025-08-07",
    "gpt-5.4-nano": "gpt-5.4-nano-20260317",
    "gpt-5.6-luna": "gpt-5.6-luna-20260709",
    "gpt-6-luna": "gpt-6-luna-20260922",
}

#: One gateway prefixes the provider's own model ids; the id underneath is the
#: same model.
ROUTED_PREFIX = "openai/"

INCLUDES = "completion_includes_reasoning"
EXCLUDES = "completion_excludes_reasoning"

WARNING_NAMES = (
    "usage_missing",
    "reasoning_missing",
    "unpriced_model",
    "unknown_convention",
)


class Inconsistent(Exception):
    """Usage that cannot be true, so nothing built on it can be trusted."""


def price_row(model) -> str | None:
    """The published row a returned model id prices as, if any."""
    if not isinstance(model, str):
        return None
    name = model[len(ROUTED_PREFIX):] if model.startswith(ROUTED_PREFIX) else model
    if name in FIXED_PRICES:
        return name
    return ALIASES.get(name)


def _call(call: dict, convention: str, custom, warnings: dict, price_basis: dict):
    """Cost and billable output for one call; either may be unknown."""
    model = call.get("model_returned")
    key = model if isinstance(model, str) else "null"
    row = price_row(model)
    if row is not None:
        price_basis[key] = row
        rates = FIXED_PRICES[row]
    elif isinstance(model, str) and custom is not None:
        price_basis[key] = custom["source"]
        rates = (custom["input"], custom["output"])
    else:
        price_basis[key] = None
        rates = None
        warnings["unpriced_model"] += 1

    if not call.get("usage_present"):
        warnings["usage_missing"] += 1
        return None, None

    output = call.get("output_tokens")
    reasoning = call.get("reasoning_tokens")
    if reasoning is None:
        warnings["reasoning_missing"] += 1

    if convention == INCLUDES:
        if reasoning is not None and output is not None and reasoning > output:
            raise Inconsistent(
                f"call {call.get('index')} reports {reasoning} reasoning tokens inside"
                f" {output} output tokens under {INCLUDES}"
            )
        billable = output
    elif convention == EXCLUDES:
        billable = (output or 0) + (reasoning or 0)
    else:
        warnings["unknown_convention"] += 1
        billable = None

    inputs = call.get("input_tokens")
    if rates is None or billable is None or inputs is None:
        return None, billable
    return (inputs * rates[0] + billable * rates[1]) / 1_000_000, billable


def _sum_or_unknown(values):
    """A total is only known when every part of it is."""
    values = list(values)
    return None if any(v is None for v in values) else sum(values)


def case_row(case: dict, convention: str, custom, warnings: dict, price_basis: dict):
    """One ledger row and the case's unrounded cost, which the run total sums."""
    decision = decisions.extract(case.get("audit") or [])
    committed = decision["committed"]
    escalated = decision["escalated"]
    calls = case.get("calls") or []

    costs = []
    billables = []
    for call in calls:
        cost, billable = _call(call, convention, custom, warnings, price_basis)
        costs.append(cost)
        billables.append(billable)

    usage_complete = all(call.get("usage_present") for call in calls)
    if not calls:
        # The case failed before its first model call: a known zero, not unknown.
        tokens = {
            "input_tokens": 0,
            "output_tokens": 0,
            "reasoning_tokens": 0,
            "cached_tokens": 0,
            "billable_output_tokens": 0,
        }
        cost = 0.0
    elif not usage_complete:
        tokens = {
            "input_tokens": None,
            "output_tokens": None,
            "reasoning_tokens": None,
            "cached_tokens": None,
            "billable_output_tokens": None,
        }
        cost = None
    else:
        tokens = {
            "input_tokens": _sum_or_unknown(c.get("input_tokens") for c in calls),
            "output_tokens": _sum_or_unknown(c.get("output_tokens") for c in calls),
            "reasoning_tokens": _sum_or_unknown(c.get("reasoning_tokens") for c in calls),
            "cached_tokens": _sum_or_unknown(c.get("cached_tokens") for c in calls),
            "billable_output_tokens": _sum_or_unknown(billables),
        }
        cost = _sum_or_unknown(costs)

    row = {
        "case_id": case.get("case_id"),
        "status": case.get("status"),
        "calls": len(calls),
        **tokens,
        "cost_usd": None if cost is None else round(cost, 6),
        "wall_seconds": case.get("seconds"),
        "committed": committed,
        "escalated": escalated,
        "resolved": committed and not escalated,
    }
    return row, cost


def nearest_rank(values: list[float], percentile: float):
    if not values:
        return None
    ordered = sorted(values)
    index = math.ceil(percentile / 100 * len(ordered)) - 1
    return ordered[max(0, min(index, len(ordered) - 1))]


def summarise(
    run_id: str,
    convention: str,
    rows: list[dict],
    costs: list,
    warnings: dict,
    price_basis: dict,
) -> dict:
    """Run totals; `costs` are the unrounded case costs, rounded only here."""
    latencies = [
        row["wall_seconds"]
        for row in rows
        if row["status"] == "completed" and row["wall_seconds"] is not None
    ]
    resolved = sum(1 for row in rows if row["resolved"])
    null_cost = sum(1 for cost in costs if cost is None)
    null_usage = sum(1 for row in rows if row["calls"] and row["input_tokens"] is None)
    total = None if null_cost else sum(costs)
    # Breakdown totals cover the cases whose usage was captured (the null-usage
    # count beside them says how many were not); within those, one call without
    # the breakdown makes the total unknown rather than smaller.
    with_usage = [row for row in rows if row["input_tokens"] is not None]
    return {
        "run_id": run_id,
        "basis": BASIS,
        "usage_convention": convention,
        "price_basis": dict(sorted(price_basis.items())),
        "cases": len(rows),
        "resolved_cases": resolved,
        "cases_with_null_cost": null_cost,
        "cases_with_null_usage": null_usage,
        "latency_cases": len(latencies),
        "calls": sum(row["calls"] for row in rows),
        "input_tokens": sum(r["input_tokens"] for r in rows if r["input_tokens"] is not None),
        "output_tokens": sum(r["output_tokens"] for r in rows if r["output_tokens"] is not None),
        "reasoning_tokens": _sum_or_unknown(r["reasoning_tokens"] for r in with_usage),
        "cached_tokens": _sum_or_unknown(r["cached_tokens"] for r in with_usage),
        "cost_usd_total": None if total is None else round(total, 6),
        "cost_per_resolved_case": (
            round(total / resolved, 6) if total is not None and resolved else None
        ),
        "p50_seconds": nearest_rank(latencies, 50),
        "p95_seconds": nearest_rank(latencies, 95),
        "warnings": dict(warnings),
    }


def build(run_dir: Path, custom) -> tuple[list[dict], dict]:
    run_json = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    convention = run_json.get("usage_convention") or "unknown"
    with open(run_dir / "cases.jsonl", "r", encoding="utf-8") as fh:
        cases = [json.loads(line) for line in fh if line.strip()]

    warnings = {name: 0 for name in WARNING_NAMES}
    price_basis: dict = {}
    rows, costs = [], []
    for case in cases:
        row, cost = case_row(case, convention, custom, warnings, price_basis)
        rows.append(row)
        costs.append(cost)
    summary = summarise(run_json["run_id"], convention, rows, costs, warnings, price_basis)
    return rows, summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cost and latency for a run.")
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--price-in", type=float, default=None)
    parser.add_argument("--price-out", type=float, default=None)
    parser.add_argument("--price-source", default=None)
    args = parser.parse_args(argv)

    supplied = [args.price_in, args.price_out, args.price_source]
    if any(v is not None for v in supplied) and any(v is None for v in supplied):
        parser.error("--price-in, --price-out and --price-source go together")
    custom = (
        None
        if args.price_in is None
        else {"input": args.price_in, "output": args.price_out, "source": args.price_source}
    )

    try:
        rows, summary = build(args.run, custom)
    except Inconsistent as exc:
        print(f"inconsistent usage: {exc}", file=sys.stderr)
        return 1

    with open(args.run / "ledger.jsonl", "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row) + "\n")
    (args.run / "ledger_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )

    run_path = args.run / "run.json"
    run_json = json.loads(run_path.read_text(encoding="utf-8"))
    run_json["cost_usd"] = summary["cost_usd_total"]
    run_path.write_text(json.dumps(run_json, indent=2) + "\n", encoding="utf-8")

    print(
        f"{summary['cases']} cases, {summary['calls']} calls,"
        f" cost {summary['cost_usd_total']}, per resolved case"
        f" {summary['cost_per_resolved_case']}"
    )
    print(f"  p50 {summary['p50_seconds']}s p95 {summary['p95_seconds']}s"
          f" over {summary['latency_cases']} cases")
    if any(summary["warnings"].values()):
        print(f"  warnings {summary['warnings']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
