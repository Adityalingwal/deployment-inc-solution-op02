"""The decision contract: which audit rows become a decision, and which do not."""

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MEASURE = REPO_ROOT / "solution-op02" / "measure"
if str(MEASURE) not in sys.path:
    sys.path.insert(0, str(MEASURE))

import decisions  # noqa: E402

PUBLISHED = (
    REPO_ROOT
    / "original"
    / "deployment-inc"
    / "references"
    / "OP-02"
    / "retiring-decisions.jsonl"
)


def row(seq, tool, args=None, result=True, ok=1):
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


def test_a_fee_waiver_case_yields_its_waiver():
    rows = [
        row(1, "verify_identity"),
        row(2, "lookup_loan", {"loan_id": "ln_028"}, {"loan_id": "ln_028"}),
        row(3, "waive_fee", {"fee_id": "fe_017"}),
        row(4, "commit", {"summary": "done", "actions_taken": []}),
    ]
    assert decisions.extract(rows) == {
        "tools": [{"name": "waive_fee", "args": {"fee_id": "fe_017"}}],
        "escalated": False,
        "committed": True,
    }


def test_the_shape_matches_the_published_file():
    published = json.loads(PUBLISHED.read_text(encoding="utf-8").splitlines()[0])
    built = decisions.extract([row(1, "waive_fee", {"fee_id": "fe_017"}), row(2, "commit")])
    assert sorted(built) == sorted(published["decision"])
    assert sorted(built["tools"][0]) == sorted(published["decision"]["tools"][0])


def test_a_refused_call_is_not_a_decision():
    rows = [row(1, "waive_fee", {"fee_id": "fe_001"}, result=None, ok=0), row(2, "commit")]
    assert decisions.extract(rows)["tools"] == []


def test_a_false_result_is_not_a_decision():
    rows = [row(1, "waive_fee", {"fee_id": "fe_001"}, result=False), row(2, "commit")]
    assert decisions.extract(rows)["tools"] == []


def test_escalate_and_commit_are_flags_not_tools():
    got = decisions.extract([row(1, "escalate", {"reason": "human"}), row(2, "commit")])
    assert got == {"tools": [], "escalated": True, "committed": True}


def test_read_only_tools_are_ignored():
    rows = [
        row(1, "verify_identity"),
        row(2, "lookup_loan"),
        row(3, "payment_history"),
    ]
    assert decisions.extract(rows) == {"tools": [], "escalated": False, "committed": False}


def test_an_unknown_successful_tool_is_an_error():
    with pytest.raises(ValueError) as caught:
        decisions.extract([row(7, "transfer_funds", {"amount": 1})])
    assert "transfer_funds" in str(caught.value)
    assert "seq=7" in str(caught.value)


def test_no_rows_is_an_empty_decision():
    assert decisions.extract([]) == {"tools": [], "escalated": False, "committed": False}


def test_rows_are_read_in_sequence_order():
    rows = [
        row(3, "cancel_autopay", {"loan_id": "ln_1"}),
        row(1, "waive_fee", {"fee_id": "fe_1"}),
        row(2, "send_statement", {"loan_id": "ln_1", "to_email": "a@b.com"}),
    ]
    assert [t["name"] for t in decisions.extract(rows)["tools"]] == [
        "waive_fee",
        "send_statement",
        "cancel_autopay",
    ]


def test_a_crashed_case_keeps_the_mutation_it_managed():
    rows = [row(1, "verify_identity"), row(2, "waive_fee", {"fee_id": "fe_017"})]
    got = decisions.extract(rows)
    assert [t["name"] for t in got["tools"]] == ["waive_fee"]
    assert got["committed"] is False


def test_the_fourteen_names_are_the_whole_contract():
    assert len(decisions.KNOWN) == 14
    assert len(decisions.STATE_CHANGING) == 9
    assert decisions.STATE_CHANGING.isdisjoint(decisions.READ_ONLY)
    published_names = set()
    for line in PUBLISHED.read_text(encoding="utf-8").splitlines():
        if line.strip():
            for tool in json.loads(line)["decision"]["tools"]:
                published_names.add(tool["name"])
    assert published_names <= decisions.STATE_CHANGING
    assert decisions.STATE_CHANGING - published_names == {"schedule_payment"}


def test_integers_and_floats_are_the_same_amount():
    assert decisions.normalise_args({"amount": 100}) == decisions.normalise_args(
        {"amount": 100.0}
    )


def test_a_string_is_never_a_number():
    assert decisions.normalise_args({"amount": "100"}) != decisions.normalise_args(
        {"amount": 100}
    )


@pytest.mark.parametrize("pair", [({"f": True}, {"f": 1}), ({"f": 1}, {"f": True})])
def test_a_boolean_is_never_a_number(pair):
    left, right = pair
    assert decisions.normalise_args(left) != decisions.normalise_args(right)


def test_key_order_does_not_matter():
    assert decisions.normalise_args({"a": 1, "b": 2}) == decisions.normalise_args(
        {"b": 2, "a": 1}
    )


def test_null_stays_null():
    assert decisions.normalise_args({"phone": None}) != decisions.normalise_args(
        {"phone": "None"}
    )
    assert decisions.normalise_args({"phone": None}) == decisions.normalise_args(
        {"phone": None}
    )


def test_nested_values_are_compared_the_same_way():
    assert decisions.normalise_args({"a": {"b": [1, 2]}}) == decisions.normalise_args(
        {"a": {"b": [1.0, 2.0]}}
    )
    assert decisions.normalise_args({"a": {"b": [1, 2]}}) != decisions.normalise_args(
        {"a": {"b": [2, 1]}}
    )


def test_equal_compares_order_flags_and_arguments():
    one = {"tools": [{"name": "waive_fee", "args": {"fee_id": "fe_1"}}], "escalated": False, "committed": True}
    same = {"tools": [{"name": "waive_fee", "args": {"fee_id": "fe_1"}}], "escalated": False, "committed": True}
    other_args = {"tools": [{"name": "waive_fee", "args": {"fee_id": "fe_2"}}], "escalated": False, "committed": True}
    other_flag = {"tools": [{"name": "waive_fee", "args": {"fee_id": "fe_1"}}], "escalated": True, "committed": True}
    assert decisions.equal(one, same)
    assert not decisions.equal(one, other_args)
    assert not decisions.equal(one, other_flag)


def test_tool_order_matters():
    first = {
        "tools": [{"name": "update_contact", "args": {}}, {"name": "send_statement", "args": {}}],
        "escalated": False,
        "committed": True,
    }
    second = {
        "tools": [{"name": "send_statement", "args": {}}, {"name": "update_contact", "args": {}}],
        "escalated": False,
        "committed": True,
    }
    assert not decisions.equal(first, second)


def test_the_command_writes_one_line_per_case(tmp_path):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    cases = [
        {"case_id": "c_1", "audit": [row(1, "waive_fee", {"fee_id": "fe_1"}), row(2, "commit")]},
        {"case_id": "c_2", "audit": []},
    ]
    with open(run_dir / "cases.jsonl", "w", encoding="utf-8") as fh:
        for case in cases:
            fh.write(json.dumps(case) + "\n")

    assert decisions.main(["--run", str(run_dir)]) == 0
    written = [
        json.loads(line)
        for line in (run_dir / "decisions.jsonl").read_text().splitlines()
        if line.strip()
    ]
    assert [w["id"] for w in written] == ["c_1", "c_2"]
    assert written[0]["decision"]["tools"][0]["name"] == "waive_fee"
    assert written[1]["decision"] == {"tools": [], "escalated": False, "committed": False}
