"""Cost and latency arithmetic, and what it refuses to price."""

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MEASURE = REPO_ROOT / "solution-op02" / "measure"
if str(MEASURE) not in sys.path:
    sys.path.insert(0, str(MEASURE))

import ledger  # noqa: E402

MINI = "gpt-4.1-mini-2025-04-14"


def call(
    index=1,
    model=MINI,
    input_tokens=1000,
    output_tokens=200,
    reasoning_tokens=50,
    cached_tokens=None,
    usage_present=True,
    seconds=0.5,
):
    return {
        "index": index,
        "started_at": "2026-09-11T00:00:00.000Z",
        "seconds": seconds,
        "model_returned": model,
        "finish_reason": "stop",
        "usage_present": usage_present,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "reasoning_tokens": reasoning_tokens,
        "cached_tokens": cached_tokens,
        "content": "{}",
        "error": None,
    }


def audit(seq, tool, args=None, result=True, ok=1):
    return {
        "seq": seq,
        "ts_ms": 1000 + seq,
        "actor": "agent",
        "tool": tool,
        "args_json": json.dumps(args or {}),
        "result_json": json.dumps(result),
        "ok": ok,
        "error": None,
    }


COMMITTED = [audit(1, "waive_fee", {"fee_id": "fe_1"}), audit(2, "commit")]
ESCALATED = [audit(1, "escalate", {"reason": "human"}), audit(2, "commit")]


def case(case_id="c_1", calls=None, rows=None, status="completed", seconds=1.0):
    return {
        "case_id": case_id,
        "status": status,
        "seconds": seconds,
        "audit": COMMITTED if rows is None else rows,
        "calls": [call()] if calls is None else calls,
    }


def make_run(tmp_path, cases, convention=ledger.EXCLUDES, run_id="r1"):
    run_dir = tmp_path / run_id
    run_dir.mkdir()
    (run_dir / "run.json").write_text(
        json.dumps({"run_id": run_id, "usage_convention": convention, "cost_usd": None}),
        encoding="utf-8",
    )
    with open(run_dir / "cases.jsonl", "w", encoding="utf-8") as fh:
        for item in cases:
            fh.write(json.dumps(item) + "\n")
    return run_dir


def test_reasoning_is_added_when_the_provider_reports_it_separately(tmp_path):
    run_dir = make_run(tmp_path, [case()], ledger.EXCLUDES)
    rows, summary = ledger.build(run_dir, None)
    assert rows[0]["billable_output_tokens"] == 250
    # (1000 x 0.40 + 250 x 1.60) / 1_000_000
    assert rows[0]["cost_usd"] == 0.0008
    assert summary["cost_usd_total"] == 0.0008
    assert summary["cost_per_resolved_case"] == 0.0008


def test_reasoning_is_not_added_when_the_provider_already_counts_it(tmp_path):
    run_dir = make_run(tmp_path, [case()], ledger.INCLUDES)
    rows, summary = ledger.build(run_dir, None)
    assert rows[0]["billable_output_tokens"] == 200
    # (1000 x 0.40 + 200 x 1.60) / 1_000_000
    assert rows[0]["cost_usd"] == 0.00072
    assert summary["reasoning_tokens"] == 50


def test_an_unknown_convention_prices_nothing(tmp_path):
    run_dir = make_run(tmp_path, [case()], "unknown")
    rows, summary = ledger.build(run_dir, None)
    assert rows[0]["cost_usd"] is None
    assert summary["cost_usd_total"] is None
    assert summary["warnings"]["unknown_convention"] == 1


def test_reasoning_larger_than_the_output_it_sits_in_stops_the_ledger(tmp_path):
    run_dir = make_run(
        tmp_path, [case(calls=[call(index=4, output_tokens=10, reasoning_tokens=222)])], ledger.INCLUDES
    )
    with pytest.raises(ledger.Inconsistent) as caught:
        ledger.build(run_dir, None)
    assert "call 4" in str(caught.value)
    assert ledger.main(["--run", str(run_dir)]) == 1


def test_cached_input_is_charged_at_the_full_rate(tmp_path):
    plain = make_run(tmp_path, [case()], ledger.EXCLUDES, run_id="plain")
    cached = make_run(
        tmp_path, [case(calls=[call(cached_tokens=600)])], ledger.EXCLUDES, run_id="cached"
    )
    assert ledger.build(plain, None)[0][0]["cost_usd"] == ledger.build(cached, None)[0][0]["cost_usd"]
    assert ledger.build(cached, None)[0][0]["cached_tokens"] == 600


def test_an_unpriced_model_keeps_its_tokens(tmp_path):
    run_dir = make_run(tmp_path, [case(calls=[call(model=MINI + "-fake")])], ledger.EXCLUDES)
    rows, summary = ledger.build(run_dir, None)
    assert rows[0]["cost_usd"] is None
    assert rows[0]["input_tokens"] == 1000
    assert rows[0]["output_tokens"] == 200
    assert summary["price_basis"] == {MINI + "-fake": None}
    assert summary["warnings"]["unpriced_model"] == 1
    assert summary["cases_with_null_usage"] == 0


def test_a_call_with_no_returned_model_is_never_priced(tmp_path):
    run_dir = make_run(tmp_path, [case(calls=[call(model=None)])], ledger.EXCLUDES)
    rows, summary = ledger.build(
        run_dir, {"input": 1.0, "output": 2.0, "source": "a published page"}
    )
    assert rows[0]["cost_usd"] is None
    assert summary["price_basis"] == {"null": None}


def test_a_supplied_rate_prices_a_model_outside_the_table(tmp_path):
    run_dir = make_run(tmp_path, [case(calls=[call(model="some-other-mini")])], ledger.EXCLUDES)
    rows, summary = ledger.build(
        run_dir, {"input": 1.0, "output": 2.0, "source": "vendor page, 11 Sep 2026"}
    )
    # (1000 x 1.00 + 250 x 2.00) / 1_000_000
    assert rows[0]["cost_usd"] == 0.0015
    assert summary["price_basis"] == {"some-other-mini": "vendor page, 11 Sep 2026"}


def test_a_routed_alias_prices_as_its_dated_snapshot(tmp_path):
    run_dir = make_run(tmp_path, [case(calls=[call(model="openai/gpt-4.1-mini")])], ledger.EXCLUDES)
    rows, summary = ledger.build(run_dir, None)
    assert rows[0]["cost_usd"] == 0.0008
    assert summary["price_basis"] == {"openai/gpt-4.1-mini": MINI}


def test_a_candidate_prices_as_its_dated_snapshot(tmp_path):
    run_dir = make_run(tmp_path, [case(calls=[call(model="openai/gpt-5.4-nano")])], ledger.EXCLUDES)
    rows, summary = ledger.build(run_dir, None)
    # (1000 x 0.20 + (200 + 50) x 1.25) / 1_000_000 = 0.0005125, rounded to six places
    assert rows[0]["cost_usd"] == 0.000513
    assert summary["price_basis"] == {"openai/gpt-5.4-nano": "gpt-5.4-nano-20260317"}


@pytest.mark.parametrize(
    "model,expected",
    [
        (MINI, MINI),
        ("gpt-4.1-mini", MINI),
        ("openai/gpt-5-mini", "gpt-5-mini-2025-08-07"),
        ("gpt-5-mini-2025-08-07", "gpt-5-mini-2025-08-07"),
        ("openai/gpt-5.4-nano", "gpt-5.4-nano-20260317"),
        ("gpt-5.4-nano", "gpt-5.4-nano-20260317"),
        ("gpt-5.4-nano-20260317", "gpt-5.4-nano-20260317"),
        ("openai/gpt-5.6-luna", "gpt-5.6-luna-20260709"),
        ("openai/gpt-6-luna", "gpt-6-luna-20260922"),
        ("gpt-6-luna-20260922", "gpt-6-luna-20260922"),
        ("mistralai/ministral-14b-2512", "mistralai/ministral-14b-2512"),
        ("google/gemini-2.5-flash-lite", "google/gemini-2.5-flash-lite"),
        ("openai/openai/gpt-4.1-mini", None),
        ("gpt-4.1-mini-fake", None),
        (None, None),
    ],
)
def test_the_alias_table_is_explicit(model, expected):
    assert ledger.price_row(model) == expected


def test_a_case_with_no_calls_costs_a_known_zero(tmp_path):
    run_dir = make_run(tmp_path, [case(calls=[], status="failed")], ledger.EXCLUDES)
    rows, summary = ledger.build(run_dir, None)
    assert rows[0]["calls"] == 0
    assert rows[0]["input_tokens"] == 0
    assert rows[0]["cost_usd"] == 0.0
    assert summary["cases_with_null_cost"] == 0


def test_missing_usage_nulls_that_case_and_the_run_total(tmp_path):
    run_dir = make_run(
        tmp_path,
        [
            case("c_1"),
            case("c_2", calls=[call(usage_present=False, input_tokens=None, output_tokens=None, reasoning_tokens=None)]),
        ],
        ledger.EXCLUDES,
    )
    rows, summary = ledger.build(run_dir, None)
    by_id = {row["case_id"]: row for row in rows}
    assert by_id["c_2"]["input_tokens"] is None
    assert by_id["c_2"]["cost_usd"] is None
    assert summary["cost_usd_total"] is None
    assert summary["cost_per_resolved_case"] is None
    assert summary["cases_with_null_cost"] == 1
    assert summary["cases_with_null_usage"] == 1
    assert summary["input_tokens"] == 1000
    assert summary["output_tokens"] == 200
    assert summary["warnings"]["usage_missing"] == 1


def test_reasoning_absent_from_the_response_is_warned_not_assumed(tmp_path):
    run_dir = make_run(
        tmp_path, [case(calls=[call(reasoning_tokens=None)])], ledger.EXCLUDES
    )
    rows, summary = ledger.build(run_dir, None)
    assert rows[0]["reasoning_tokens"] is None
    assert rows[0]["billable_output_tokens"] == 200
    assert summary["reasoning_tokens"] is None
    assert summary["warnings"]["reasoning_missing"] == 1


def test_an_escalated_case_is_not_resolved(tmp_path):
    run_dir = make_run(
        tmp_path, [case("c_1", rows=ESCALATED), case("c_2")], ledger.EXCLUDES
    )
    rows, summary = ledger.build(run_dir, None)
    by_id = {row["case_id"]: row for row in rows}
    assert by_id["c_1"]["escalated"] is True
    assert by_id["c_1"]["committed"] is True
    assert by_id["c_1"]["resolved"] is False
    assert by_id["c_2"]["resolved"] is True
    assert summary["resolved_cases"] == 1


def test_percentiles_use_the_nearest_rank(tmp_path):
    values = [float(n) for n in range(1, 21)]
    assert ledger.nearest_rank(values, 50) == 10.0
    assert ledger.nearest_rank(values, 95) == 19.0
    assert ledger.nearest_rank([], 95) is None

    run_dir = make_run(
        tmp_path,
        [case(f"c_{n}", seconds=float(n)) for n in range(1, 21)],
        ledger.EXCLUDES,
    )
    _, summary = ledger.build(run_dir, None)
    assert summary["latency_cases"] == 20
    assert summary["p50_seconds"] == 10.0
    assert summary["p95_seconds"] == 19.0


def test_latency_leaves_out_failed_cases_but_tokens_keep_them(tmp_path):
    run_dir = make_run(
        tmp_path,
        [case("c_1", seconds=1.0), case("c_2", seconds=99.0, status="failed")],
        ledger.EXCLUDES,
    )
    _, summary = ledger.build(run_dir, None)
    assert summary["latency_cases"] == 1
    assert summary["p95_seconds"] == 1.0
    assert summary["input_tokens"] == 2000
    assert summary["cases"] == 2


def test_the_command_writes_the_files_and_the_run_cost(tmp_path):
    run_dir = make_run(tmp_path, [case()], ledger.EXCLUDES)
    assert ledger.main(["--run", str(run_dir)]) == 0
    rows = [
        json.loads(line)
        for line in (run_dir / "ledger.jsonl").read_text().splitlines()
        if line.strip()
    ]
    assert len(rows) == 1
    summary = json.loads((run_dir / "ledger_summary.json").read_text())
    assert summary["basis"].startswith("self-captured provider usage")
    assert json.loads((run_dir / "run.json").read_text())["cost_usd"] == 0.0008


def test_a_partial_price_is_refused(tmp_path):
    run_dir = make_run(tmp_path, [case()], ledger.EXCLUDES)
    with pytest.raises(SystemExit):
        ledger.main(["--run", str(run_dir), "--price-in", "1.0"])


def test_the_run_total_is_rounded_once_not_per_case(tmp_path):
    run_dir = make_run(
        tmp_path,
        [
            case("c_1", calls=[call(input_tokens=2, output_tokens=0, reasoning_tokens=0)]),
            case("c_2", calls=[call(input_tokens=5, output_tokens=0, reasoning_tokens=0)]),
        ],
    )
    rows, summary = ledger.build(run_dir, None)
    # Two and five input tokens cost $0.0000008 and $0.0000020: shown per case
    # as 0.000001 and 0.000002, together $0.0000028, shown as 0.000003.
    assert [row["cost_usd"] for row in rows] == [0.000001, 0.000002]
    assert summary["cost_usd_total"] == 0.000003
    # Per resolved case from the unrounded total: $0.0000014 → 0.000001.
    # Dividing the rounded total instead would give 0.0000015 → 0.000002.
    assert summary["resolved_cases"] == 2
    assert summary["cost_per_resolved_case"] == 0.000001


def test_a_breakdown_missing_on_one_call_leaves_that_total_unknown(tmp_path):
    run_dir = make_run(
        tmp_path,
        [
            case("c_0", calls=[]),
            case("c_1", calls=[call(reasoning_tokens=50, cached_tokens=10),
                               call(index=2, reasoning_tokens=None, cached_tokens=10)]),
            case("c_2", calls=[call(reasoning_tokens=20, cached_tokens=None)]),
        ],
    )
    rows, summary = ledger.build(run_dir, None)
    by_id = {row["case_id"]: row for row in rows}
    assert by_id["c_0"]["reasoning_tokens"] == 0
    assert by_id["c_1"]["reasoning_tokens"] is None
    assert by_id["c_1"]["cached_tokens"] == 20
    assert by_id["c_2"]["reasoning_tokens"] == 20
    assert by_id["c_2"]["cached_tokens"] is None
    assert summary["reasoning_tokens"] is None
    assert summary["cached_tokens"] is None
    assert summary["input_tokens"] == 3000
    assert summary["warnings"]["reasoning_missing"] == 1


def test_a_case_without_calls_does_not_hide_a_known_total(tmp_path):
    run_dir = make_run(
        tmp_path,
        [case("c_0", calls=[]), case("c_1", calls=[call(reasoning_tokens=50, cached_tokens=10)])],
    )
    _, summary = ledger.build(run_dir, None)
    assert summary["reasoning_tokens"] == 50
    assert summary["cached_tokens"] == 10
