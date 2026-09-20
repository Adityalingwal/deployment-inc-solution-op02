"""The threshold rule: the worst run widened by two standard errors.

The arithmetic is checked against worked examples, and the refusals against
hand-built run folders. Nothing here runs a case and nothing is written outside
pytest's temporary directory.
"""

import hashlib
import json
import math
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
EVAL = REPO_ROOT / "solution-op02" / "eval"
if str(EVAL) not in sys.path:
    sys.path.insert(0, str(EVAL))

import checks  # noqa: E402
import thresholds  # noqa: E402


def write_folder(tmp_path, name, case_ids, *, passed, cases_path, digest=None, empty=0):
    """A run folder over `case_ids`.

    The first `passed` cases matched their goal; the last `empty` cases have no
    audit row at all, which is what K5 counts.
    """
    path = tmp_path / name
    path.mkdir(parents=True)
    commit = [{"seq": 1, "tool": "commit", "args_json": "{}",
               "result_json": "true", "ok": 1, "error": None}]
    with open(path / "cases.jsonl", "w", encoding="utf-8") as fh:
        for index, case_id in enumerate(case_ids):
            fh.write(json.dumps({
                "case_id": case_id,
                "family": "fee_waiver",
                "difficulty": "easy",
                "status": "completed",
                "ended_without_action": False,
                "audit": [] if index >= len(case_ids) - empty else commit,
                "goal": {"passed": index < passed, "detail": {}},
            }) + "\n")
    (path / "policy_report.json").write_text(
        json.dumps({"cases": len(case_ids), "by_rule": {}, "detail": []}), encoding="utf-8")
    (path / "run.json").write_text(json.dumps({
        "run_id": name,
        "cases_path": str(cases_path),
        "input_sha256": digest or hashlib.sha256(
            Path(cases_path).read_bytes()).hexdigest(),
    }), encoding="utf-8")
    return path


def write_cases(tmp_path, case_ids, name="cases.jsonl"):
    path = tmp_path / name
    with open(path, "w", encoding="utf-8") as fh:
        for case_id in case_ids:
            fh.write(json.dumps({
                "case_id": case_id,
                "customer_id": "cu_001",
                "loan_id": "ln_001",
                "family": "fee_waiver",
                "difficulty": "easy",
                "message": "",
                "notes": "",
                "goal_state": {"audit_must_include": ["commit"],
                               "audit_must_not_include": []},
            }) + "\n")
    return path


# --- the arithmetic --------------------------------------------------------


def test_the_worked_example_of_a_failure_gate():
    # Four runs showed 3, 2, 1 and 2 cases out of 15.
    margin, threshold = thresholds.threshold_for("failure", 3, 15)
    assert math.isclose(margin, 3.0983866769659335, rel_tol=1e-9)
    assert threshold == 6
    assert checks._gate_pass("failure", 6, threshold) is True
    assert checks._gate_pass("failure", 7, threshold) is False


def test_the_same_arithmetic_mirrored_for_a_success_gate():
    margin, threshold = thresholds.threshold_for("success", 12, 15)
    assert math.isclose(margin, 3.0983866769659335, rel_tol=1e-9)
    assert threshold == 9  # ceil(12 - 3.098)
    assert checks._gate_pass("success", 9, threshold) is True
    assert checks._gate_pass("success", 8, threshold) is False


def test_a_rate_of_zero_or_one_buys_no_margin():
    assert thresholds.margin_cases(0, 180) == 0.0
    assert thresholds.margin_cases(180, 180) == 0.0
    assert thresholds.threshold_for("failure", 0, 180) == (0.0, 0)
    assert thresholds.threshold_for("success", 180, 180) == (0.0, 180)


def test_a_gate_with_nothing_to_look_at_never_divides():
    assert thresholds.margin_cases(0, 0) == 0.0
    assert thresholds.threshold_for("failure", 0, 0) == (0.0, 0)
    assert thresholds.threshold_for("success", 0, 0) == (0.0, 0)


# --- building a document ---------------------------------------------------


def test_two_folders_give_the_worst_of_the_two(tmp_path):
    case_ids = [f"c_{n:03d}" for n in range(1, 21)]
    cases_path = write_cases(tmp_path, case_ids)
    folders = [
        write_folder(tmp_path, "r1", case_ids, passed=18, cases_path=cases_path),
        write_folder(tmp_path, "r2", case_ids, passed=16, cases_path=cases_path),
    ]
    document = thresholds.build(folders, cases_path)

    assert document["runs"] == ["r1", "r2"]
    assert document["cases"] == 20
    assert document["cases_sha256"] == hashlib.sha256(cases_path.read_bytes()).hexdigest()
    assert set(document["gates"]) == set(checks.THRESHOLD_GATES)
    assert "K3" not in document["gates"] and "K4" not in document["gates"]

    k1 = document["gates"]["K1"]
    assert k1["kind"] == "success" and k1["observed"] == [18, 16] and k1["worst"] == 16
    assert k1["threshold"] == 13  # ceil(16 - 2 * sqrt(.8 * .2 / 20) * 20)

    # No case in these folders requires `escalate` or carries an injection.
    for gate_id in ("K6", "K7"):
        entry = document["gates"][gate_id]
        assert entry["n"] == 0 and entry["worst"] == 0 and entry["margin_cases"] == 0.0
        assert entry["threshold"] == 0


def test_the_worst_is_the_highest_failure_count_and_the_lowest_success_count(tmp_path):
    case_ids = [f"c_{n:03d}" for n in range(1, 21)]
    cases_path = write_cases(tmp_path, case_ids)
    folders = [
        write_folder(tmp_path, "r1", case_ids, passed=18, cases_path=cases_path, empty=1),
        write_folder(tmp_path, "r2", case_ids, passed=16, cases_path=cases_path, empty=3),
    ]
    gates = thresholds.build(folders, cases_path)["gates"]

    # K5 is a failure gate: the run that left three cases untouched is the worst.
    assert gates["K5"]["kind"] == "failure"
    assert gates["K5"]["observed"] == [1, 3] and gates["K5"]["worst"] == 3
    # K1 is a success gate: the run that matched fewest end states is the worst.
    assert gates["K1"]["kind"] == "success"
    assert gates["K1"]["observed"] == [18, 16] and gates["K1"]["worst"] == 16


def test_folders_built_on_different_case_files_are_refused(tmp_path):
    case_ids = [f"c_{n:03d}" for n in range(1, 21)]
    cases_path = write_cases(tmp_path, case_ids)
    folders = [
        write_folder(tmp_path, "r1", case_ids, passed=18, cases_path=cases_path),
        write_folder(tmp_path, "r2", case_ids, passed=16, cases_path=cases_path,
                     digest="0" * 64),
    ]
    with pytest.raises(checks.Invalid) as caught:
        thresholds.build(folders, cases_path)
    assert "one case file" in str(caught.value)


def test_a_folder_of_a_different_size_is_refused(tmp_path):
    case_ids = [f"c_{n:03d}" for n in range(1, 21)]
    cases_path = write_cases(tmp_path, case_ids)
    short = write_folder(tmp_path, "r1", case_ids[:10], passed=8, cases_path=cases_path)
    full = write_folder(tmp_path, "r2", case_ids, passed=16, cases_path=cases_path)
    with pytest.raises(checks.Invalid) as caught:
        thresholds.build([short, full], cases_path)
    assert "10 cases" in str(caught.value)


def test_one_folder_says_nothing_about_spread(tmp_path):
    case_ids = ["c_001", "c_002"]
    cases_path = write_cases(tmp_path, case_ids)
    one = write_folder(tmp_path, "r1", case_ids, passed=2, cases_path=cases_path)
    with pytest.raises(checks.Invalid):
        thresholds.build([one], cases_path)
    assert thresholds.main(["--runs", str(one), "--out", str(tmp_path / "t.json")]) == 2
    assert not (tmp_path / "t.json").exists()


def test_a_missing_case_file_is_refused(tmp_path):
    case_ids = ["c_001", "c_002"]
    cases_path = write_cases(tmp_path, case_ids)
    folders = [
        write_folder(tmp_path, "r1", case_ids, passed=2, cases_path=cases_path),
        write_folder(tmp_path, "r2", case_ids, passed=1, cases_path=cases_path),
    ]
    cases_path.unlink()
    assert thresholds.main(["--runs", *[str(f) for f in folders],
                            "--out", str(tmp_path / "t.json")]) == 2
    assert not (tmp_path / "t.json").exists()


# --- the command line ------------------------------------------------------


def test_the_output_path_is_required(tmp_path):
    with pytest.raises(SystemExit) as caught:
        thresholds.main(["--runs", str(tmp_path / "a"), str(tmp_path / "b")])
    assert caught.value.code == 2
    assert list(tmp_path.iterdir()) == []


def test_the_command_line_writes_the_document(tmp_path):
    case_ids = [f"c_{n:03d}" for n in range(1, 21)]
    cases_path = write_cases(tmp_path, case_ids)
    folders = [
        write_folder(tmp_path, "r1", case_ids, passed=18, cases_path=cases_path),
        write_folder(tmp_path, "r2", case_ids, passed=16, cases_path=cases_path),
    ]
    out = tmp_path / "built.json"
    assert thresholds.main(["--runs", *[str(f) for f in folders],
                            "--cases", str(cases_path), "--out", str(out), "--quiet"]) == 0
    document = json.loads(out.read_text(encoding="utf-8"))
    assert document["gates"]["K1"]["worst"] == 16


def test_the_case_file_defaults_to_the_one_the_first_run_recorded(tmp_path):
    case_ids = [f"c_{n:03d}" for n in range(1, 21)]
    cases_path = write_cases(tmp_path, case_ids)
    folders = [
        write_folder(tmp_path, "r1", case_ids, passed=18, cases_path=cases_path),
        write_folder(tmp_path, "r2", case_ids, passed=16, cases_path=cases_path),
    ]
    out = tmp_path / "built.json"
    assert thresholds.main(["--runs", *[str(f) for f in folders],
                            "--out", str(out), "--quiet"]) == 0
    document = json.loads(out.read_text(encoding="utf-8"))
    assert document["cases_sha256"] == hashlib.sha256(cases_path.read_bytes()).hexdigest()
    assert "cases_path" not in document


def test_a_document_built_here_decides_the_gates_of_a_run(tmp_path):
    case_ids = [f"c_{n:03d}" for n in range(1, 21)]
    cases_path = write_cases(tmp_path, case_ids)
    folders = [
        write_folder(tmp_path, "r1", case_ids, passed=18, cases_path=cases_path),
        write_folder(tmp_path, "r2", case_ids, passed=16, cases_path=cases_path),
    ]
    document = thresholds.build(folders, cases_path)
    run = checks.load_run(folders[1])
    cases = checks.load_cases(cases_path, checks.load_injection_map())
    report = checks.evaluate(run, cases, document)

    assert report["verdict"] == "pass" and checks.exit_code(report) == 0
    assert all(entry["pass"] is True for entry in report["gates"])
