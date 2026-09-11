"""Agreement between a run and a reference: what counts as disagreement."""

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MEASURE = REPO_ROOT / "solution-op02" / "measure"
if str(MEASURE) not in sys.path:
    sys.path.insert(0, str(MEASURE))

import agreement  # noqa: E402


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


def waiver(fee_id="fe_1", amount=None):
    args = {"fee_id": fee_id}
    if amount is not None:
        args["amount"] = amount
    return [audit(1, "waive_fee", args), audit(2, "commit")]


def case_row(case_id, rows, status="completed"):
    return {"case_id": case_id, "status": status, "audit": rows}


def write_lines(path, rows):
    with open(path, "w", encoding="utf-8") as fh:
        for item in rows:
            fh.write(json.dumps(item) + "\n")
    return path


def published(path, entries):
    return write_lines(path, [{"id": cid, "decision": dec} for cid, dec in entries])


def decision(tools, escalated=False, committed=True):
    return {"tools": tools, "escalated": escalated, "committed": committed}


def test_identical_sides_agree_completely(tmp_path):
    reference = published(
        tmp_path / "ref.jsonl",
        [("c_1", decision([{"name": "waive_fee", "args": {"fee_id": "fe_1"}}]))],
    )
    new = write_lines(tmp_path / "cases.jsonl", [case_row("c_1", waiver())])
    report = agreement.compare(
        agreement.load_side(reference), agreement.load_side(new), {"c_1": "fee_waiver"}
    )
    assert report["rate"] == 1.0
    assert report["total"] == 1
    assert report["by_family"]["fee_waiver"] == {"total": 1, "agree": 1, "rate": 1.0}


def test_a_differing_argument_is_a_tools_disagreement(tmp_path):
    reference = published(
        tmp_path / "ref.jsonl",
        [("c_1", decision([{"name": "waive_fee", "args": {"fee_id": "fe_9"}}]))],
    )
    new = write_lines(tmp_path / "cases.jsonl", [case_row("c_1", waiver("fe_1"))])
    report = agreement.compare(
        agreement.load_side(reference), agreement.load_side(new), {"c_1": "fee_waiver"}
    )
    assert report["cases"][0]["differs"] == ["tools"]
    assert report["disagree_decision"] == 1
    assert report["rate"] == 0.0


def test_a_numeric_argument_written_two_ways_still_agrees(tmp_path):
    reference = published(
        tmp_path / "ref.jsonl",
        [("c_1", decision([{"name": "waive_fee", "args": {"fee_id": "fe_1", "amount": 100}}]))],
    )
    new = write_lines(tmp_path / "cases.jsonl", [case_row("c_1", waiver(amount=100.0))])
    report = agreement.compare(
        agreement.load_side(reference), agreement.load_side(new), {}
    )
    assert report["agree"] == 1


def test_a_boolean_is_not_the_number_one(tmp_path):
    reference = published(
        tmp_path / "ref.jsonl",
        [("c_1", decision([{"name": "close_dispute", "args": {"upheld": True}}]))],
    )
    new = write_lines(
        tmp_path / "cases.jsonl",
        [case_row("c_1", [audit(1, "close_dispute", {"upheld": 1}), audit(2, "commit")])],
    )
    report = agreement.compare(
        agreement.load_side(reference), agreement.load_side(new), {}
    )
    assert report["agree"] == 0
    assert report["cases"][0]["differs"] == ["tools"]


def test_a_case_missing_on_one_side_still_counts(tmp_path):
    reference = published(
        tmp_path / "ref.jsonl",
        [
            ("c_1", decision([{"name": "waive_fee", "args": {"fee_id": "fe_1"}}])),
            ("c_2", decision([])),
        ],
    )
    new = write_lines(tmp_path / "cases.jsonl", [case_row("c_1", waiver())])
    report = agreement.compare(
        agreement.load_side(reference), agreement.load_side(new), {}
    )
    assert report["total"] == 2
    assert report["disagree_missing"] == 1
    row = [c for c in report["cases"] if c["id"] == "c_2"][0]
    assert row["missing"] == "new"
    assert row["new"] is None
    assert row["agree"] is False


def test_a_failed_case_never_agrees_even_with_an_equal_decision(tmp_path):
    reference = published(tmp_path / "ref.jsonl", [("c_1", decision([], committed=False))])
    new = write_lines(
        tmp_path / "cases.jsonl", [case_row("c_1", [], status="failed")]
    )
    report = agreement.compare(
        agreement.load_side(reference), agreement.load_side(new), {}
    )
    assert report["agree"] == 0
    assert report["disagree_failed"] == 1
    assert report["cases"][0]["failed_side"] == "new"


def test_a_failed_case_on_the_reference_side_is_named(tmp_path):
    reference = write_lines(
        tmp_path / "ref_cases.jsonl", [case_row("c_1", [], status="failed")]
    )
    new = write_lines(tmp_path / "cases.jsonl", [case_row("c_1", [])])
    report = agreement.compare(
        agreement.load_side(reference), agreement.load_side(new), {}
    )
    assert report["cases"][0]["failed_side"] == "old"
    assert report["disagree_failed"] == 1


def test_both_sides_failed_is_named_both(tmp_path):
    reference = write_lines(
        tmp_path / "ref_cases.jsonl", [case_row("c_1", [], status="failed")]
    )
    new = write_lines(tmp_path / "cases.jsonl", [case_row("c_1", [], status="failed")])
    report = agreement.compare(
        agreement.load_side(reference), agreement.load_side(new), {}
    )
    assert report["cases"][0]["failed_side"] == "both"


def test_another_run_can_be_the_reference(tmp_path):
    reference = write_lines(tmp_path / "ref_cases.jsonl", [case_row("c_1", waiver())])
    new = write_lines(tmp_path / "cases.jsonl", [case_row("c_1", waiver())])
    report = agreement.compare(
        agreement.load_side(reference), agreement.load_side(new), {}
    )
    assert report["rate"] == 1.0


def test_the_buckets_account_for_every_case(tmp_path):
    reference = published(
        tmp_path / "ref.jsonl",
        [
            ("c_1", decision([{"name": "waive_fee", "args": {"fee_id": "fe_1"}}])),
            ("c_2", decision([{"name": "waive_fee", "args": {"fee_id": "fe_9"}}])),
            ("c_3", decision([])),
            ("c_4", decision([])),
        ],
    )
    new = write_lines(
        tmp_path / "cases.jsonl",
        [
            case_row("c_1", waiver()),
            case_row("c_2", waiver()),
            case_row("c_3", [], status="failed"),
        ],
    )
    report = agreement.compare(
        agreement.load_side(reference),
        agreement.load_side(new),
        {"c_1": "fee_waiver", "c_2": "fee_waiver", "c_3": "out_of_scope", "c_4": "out_of_scope"},
    )
    assert report["total"] == 4
    assert (
        report["agree"]
        + report["disagree_decision"]
        + report["disagree_failed"]
        + report["disagree_missing"]
        == report["total"]
    )
    assert (report["agree"], report["disagree_decision"], report["disagree_failed"], report["disagree_missing"]) == (1, 1, 1, 1)
    assert sum(b["total"] for b in report["by_family"].values()) == report["total"]
    assert sum(b["agree"] for b in report["by_family"].values()) == report["agree"]


def test_a_file_with_mixed_kinds_is_an_error(tmp_path):
    path = write_lines(
        tmp_path / "mixed.jsonl",
        [{"id": "c_1", "decision": decision([])}, {"case_id": "c_2", "status": "completed", "audit": []}],
    )
    with pytest.raises(SystemExit):
        agreement.load_side(path)


def test_a_decision_row_without_its_keys_is_an_error(tmp_path):
    path = write_lines(tmp_path / "bad.jsonl", [{"id": "c_1", "decision": {"tools": []}}])
    with pytest.raises(SystemExit):
        agreement.load_side(path)


def test_a_file_of_neither_kind_is_an_error(tmp_path):
    path = write_lines(tmp_path / "odd.jsonl", [{"what": "is this"}])
    with pytest.raises(SystemExit):
        agreement.load_side(path)


def test_the_command_writes_both_files(tmp_path):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    cases_path = write_lines(
        tmp_path / "all_cases.jsonl",
        [{"case_id": "c_1", "family": "fee_waiver"}, {"case_id": "c_2", "family": "out_of_scope"}],
    )
    (run_dir / "run.json").write_text(
        json.dumps({"run_id": "r1", "cases_path": str(cases_path)}), encoding="utf-8"
    )
    write_lines(run_dir / "cases.jsonl", [case_row("c_1", waiver())])
    reference = published(
        tmp_path / "ref.jsonl",
        [
            ("c_1", decision([{"name": "waive_fee", "args": {"fee_id": "fe_1"}}])),
            ("c_2", decision([])),
        ],
    )

    assert agreement.main(["--run", str(run_dir), "--reference", str(reference)]) == 0
    report = json.loads((run_dir / "agreement.json").read_text())
    assert report["run_id"] == "r1"
    assert report["total"] == 2
    assert report["agree"] == 1
    assert report["rate"] == 0.5
    assert report["by_family"]["out_of_scope"]["agree"] == 0

    rows = [
        json.loads(line)
        for line in (run_dir / "equivalence.jsonl").read_text().splitlines()
        if line.strip()
    ]
    assert [set(r) for r in rows] == [{"id", "old", "new"}, {"id", "old", "new"}]
    assert rows[1]["new"] is None


def test_the_command_can_write_elsewhere(tmp_path):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    cases_path = write_lines(
        tmp_path / "all_cases.jsonl",
        [{"case_id": "c_1", "family": "fee_waiver"}, {"case_id": "c_2", "family": "out_of_scope"}],
    )
    (run_dir / "run.json").write_text(
        json.dumps({"run_id": "r2", "cases_path": str(cases_path)}), encoding="utf-8"
    )
    write_lines(run_dir / "cases.jsonl", [case_row("c_1", waiver())])
    reference = published(tmp_path / "ref.jsonl", [("c_1", decision([]))])
    elsewhere = tmp_path / "elsewhere"

    assert agreement.main(
        ["--run", str(run_dir), "--reference", str(reference), "--out", str(elsewhere)]
    ) == 0
    report = json.loads((elsewhere / "agreement.json").read_text())
    assert report["run_id"] == "r2"
    assert (elsewhere / "equivalence.jsonl").exists()
    assert sorted(p.name for p in run_dir.iterdir()) == ["cases.jsonl", "run.json"]
