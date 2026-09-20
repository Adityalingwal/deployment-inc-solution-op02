"""`make eval` end to end: what it refuses, what it keeps and what it reports.

Every test here runs offline against Harbour's canned replies, with the model
configuration removed from the environment, and writes only into pytest's
temporary directory — never into the repository's `results/`.
"""

import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
EVAL = REPO_ROOT / "solution-op02" / "eval"
if str(EVAL) not in sys.path:
    sys.path.insert(0, str(EVAL))

import checks  # noqa: E402
import suite  # noqa: E402

PUBLISHED_CASES = (
    REPO_ROOT / "original" / "deployment-inc" / "references" / "OP-01" / "cases" / "cases.jsonl"
)
ORIGINAL = REPO_ROOT / "original" / "deployment-inc"

REPORT_KEYS = {
    "label", "cases", "passed", "threshold", "pass", "verdict",
    "gates", "report_only", "by_family", "results", "config",
}
CONFIG_KEYS = {
    "harbour_root", "model_requested", "model_returned", "base_url", "cases_path",
    "cases_sha256", "checks_sha256", "thresholds_sha256", "run_folder", "git_commit",
    "target_url_ignored", "thresholds_ignored",
}


@pytest.fixture
def offline(monkeypatch, tmp_path):
    """Offline replies, no configuration inherited from the shell.

    The two defaults point at paths that do not exist, so what these tests say
    does not change when the suite's own cases and threshold file arrive.
    """
    monkeypatch.setenv("LLM_FAKE", "1")
    for name in ("LLM_MODEL", "LLM_BASE_URL", "LLM_API_KEY", "LLM_EXTRA_HEADERS",
                 "LLM_REASONING_EFFORT", "HARBOUR_ROOT", "HARBOUR_POLICY_FILE",
                 "TARGET_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(suite, "DEFAULT_CASES_DIR", tmp_path / "absent")
    monkeypatch.setattr(suite, "DEFAULT_THRESHOLDS", tmp_path / "absent.json")
    return tmp_path


def run_suite(out_root, *extra):
    return suite.main(["--out-root", str(out_root), "--quiet", *extra])


def published_run(out_root, *extra):
    return run_suite(out_root, "--cases", str(PUBLISHED_CASES), *extra)


def digest_of(folder):
    return {
        str(path.relative_to(folder)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(folder.rglob("*")) if path.is_file()
    }


def only_run_folder(out_root):
    folders = [p for p in (out_root / "eval").iterdir() if p.is_dir()]
    assert len(folders) == 1, folders
    return folders[0]


# --- refusals --------------------------------------------------------------


@pytest.mark.parametrize("label", [None, "", "newer", "OLD"])
def test_a_configuration_that_is_not_named_is_refused(offline, capsys, label):
    arguments = [] if label is None else ["--config", label]
    assert published_run(offline, *arguments) == 2
    assert "EVAL_CONFIG=old|new|degraded" in capsys.readouterr().err
    assert list(offline.iterdir()) == []


def test_a_missing_default_case_folder_names_the_way_out(offline, capsys):
    assert run_suite(offline, "--config", "new") == 2
    assert "CASES=" in capsys.readouterr().err
    assert list(offline.iterdir()) == []


def test_an_empty_case_folder_is_refused(offline, capsys, monkeypatch):
    empty = offline / "no-cases"
    (empty / "deeper").mkdir(parents=True)
    monkeypatch.setattr(suite, "DEFAULT_CASES_DIR", empty)
    assert run_suite(offline, "--config", "new") == 2
    assert "CASES=" in capsys.readouterr().err


def test_a_bad_limit_is_refused_before_anything_is_written(offline):
    assert published_run(offline, "--config", "new", "--limit", "0") == 2
    assert published_run(offline, "--config", "new", "--concurrency", "0") == 2
    assert list(offline.iterdir()) == []


def test_duplicate_case_ids_across_files_are_refused(offline, capsys):
    source = offline / "cases"
    (source / "b").mkdir(parents=True)
    line = json.dumps({
        "case_id": "c_0001", "customer_id": "cu_001", "loan_id": "ln_001",
        "family": "fee_waiver", "difficulty": "easy", "message": "hi", "notes": "",
        "goal_state": {"audit_must_include": ["commit"], "audit_must_not_include": []},
    })
    (source / "a.jsonl").write_text(line + "\n", encoding="utf-8")
    (source / "b" / "b.jsonl").write_text(line + "\n", encoding="utf-8")

    assert run_suite(offline, "--config", "new", "--cases", str(source)) == 2
    assert "duplicate case_id 'c_0001'" in capsys.readouterr().err
    assert not (offline / "eval").exists()


# --- a run -----------------------------------------------------------------


def test_a_run_writes_the_report_and_keeps_its_run_folder(offline):
    assert published_run(offline, "--config", "new", "--limit", "5") == 3

    report_path = offline / "eval_report_new.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert set(report) == REPORT_KEYS
    assert set(report["config"]) == CONFIG_KEYS
    assert report["label"] == "new"
    assert report["cases"] == 5
    assert report["verdict"] == "uncalibrated"
    assert report["pass"] is None
    assert report["threshold"] is None
    assert [entry["id"] for entry in report["gates"]] == [g for g, _n, _k in checks.GATES]
    assert len(report["results"]) == 5
    assert [entry["case_id"] for entry in report["results"]] == [
        f"c_{n:04d}" for n in range(1, 6)
    ]
    assert report["config"]["thresholds_sha256"] is None
    assert report["config"]["thresholds_ignored"] is None
    assert report["config"]["target_url_ignored"] is False
    assert report["config"]["checks_sha256"] == suite.checks_digest()

    folder = only_run_folder(offline)
    for name in ("cases.jsonl", "audit_log.sqlite", "run.json",
                 "policy_report.json", "ledger_summary.json"):
        assert (folder / name).is_file(), name
    assert report["config"]["run_folder"] == str(folder)

    effective = offline / "eval" / f"{folder.name}.cases.jsonl"
    assert effective.is_file()
    assert len(effective.read_text(encoding="utf-8").splitlines()) == 5
    assert report["config"]["cases_path"] == str(effective)
    assert report["config"]["cases_sha256"] == hashlib.sha256(
        effective.read_bytes()).hexdigest()
    assert json.loads((folder / "run.json").read_text())["cases_path"] == str(
        effective.resolve())


def test_the_checks_digest_covers_the_three_files_that_decide():
    expected = hashlib.sha256()
    for relative in ("solution-op02/eval/checks.py",
                     "solution-op02/eval/thresholds.py",
                     "solution-op02/eval/published_injection_map.json"):
        expected.update(relative.encode("utf-8") + b"\n")
        expected.update((REPO_ROOT / relative).read_bytes())
        expected.update(b"\n")
    assert suite.checks_digest() == expected.hexdigest()


def test_a_second_run_in_the_same_second_takes_a_later_name(offline, monkeypatch):
    assert published_run(offline, "--config", "new", "--limit", "5") == 3
    first = only_run_folder(offline)
    first_cases = offline / "eval" / f"{first.name}.cases.jsonl"
    before_folder = digest_of(first)
    before_cases = hashlib.sha256(first_cases.read_bytes()).hexdigest()
    taken = first.name.split("_", 1)[1]

    stamps = iter([taken, "20990101T000000Z", "20990101T000001Z"])
    monkeypatch.setattr(suite, "timestamp", lambda: next(stamps))

    assert published_run(offline, "--config", "new", "--limit", "3") == 3
    folders = sorted(p.name for p in (offline / "eval").iterdir() if p.is_dir())
    assert folders == sorted([first.name, "new_20990101T000000Z"])

    assert digest_of(first) == before_folder
    assert hashlib.sha256(first_cases.read_bytes()).hexdigest() == before_cases
    second_cases = offline / "eval" / "new_20990101T000000Z.cases.jsonl"
    assert len(second_cases.read_text(encoding="utf-8").splitlines()) == 3


def test_a_target_url_is_recorded_as_unused(offline, monkeypatch, capsys):
    monkeypatch.setenv("TARGET_URL", "http://127.0.0.1:8080")
    assert suite.main(["--out-root", str(offline), "--config", "new",
                       "--cases", str(PUBLISHED_CASES), "--limit", "2"]) == 3
    report = json.loads((offline / "eval_report_new.json").read_text(encoding="utf-8"))
    assert report["config"]["target_url_ignored"] is True
    assert "in process" in capsys.readouterr().out


def test_the_label_picks_the_harbour_root_and_an_explicit_one_wins(offline, monkeypatch):
    assert published_run(offline, "--config", "old", "--limit", "2") == 3
    old = json.loads((offline / "eval_report_old.json").read_text(encoding="utf-8"))
    assert old["config"]["harbour_root"].endswith("references/OP-01")

    assert published_run(offline, "--config", "new", "--limit", "2") == 3
    new = json.loads((offline / "eval_report_new.json").read_text(encoding="utf-8"))
    assert new["config"]["harbour_root"].endswith("solution-op02")

    chosen = REPO_ROOT / "original" / "deployment-inc" / "references" / "OP-01"
    assert suite.harbour_root_for("new", chosen) == chosen
    monkeypatch.setenv("HARBOUR_ROOT", str(chosen))
    assert suite.harbour_root_for("new", None) == chosen
    assert suite.harbour_root_for("new", REPO_ROOT / "solution-op02") == (
        REPO_ROOT / "solution-op02")


def test_a_run_leaves_nothing_behind_in_the_originals(offline):
    before = {p for p in ORIGINAL.rglob("*") if p.is_file()}
    assert published_run(offline, "--config", "old", "--limit", "3") == 3
    assert {p for p in ORIGINAL.rglob("*") if p.is_file()} == before
    assert not list(ORIGINAL.rglob("__pycache__"))
    assert not list(ORIGINAL.rglob(".pytest_cache"))


# --- thresholds ------------------------------------------------------------


def test_a_threshold_file_built_for_other_cases_is_set_aside(offline, monkeypatch):
    assert published_run(offline, "--config", "new", "--limit", "4") == 3
    elsewhere = offline / "elsewhere.json"
    elsewhere.write_text(json.dumps({
        "cases_sha256": "0" * 64,
        "gates": {gate: {"threshold": 0} for gate in checks.THRESHOLD_GATES},
    }), encoding="utf-8")

    assert published_run(offline, "--config", "degraded", "--limit", "4",
                         "--thresholds", str(elsewhere)) == 2

    shutil.copy2(elsewhere, offline / "default.json")
    monkeypatch.setattr(suite, "DEFAULT_THRESHOLDS", offline / "default.json")
    assert published_run(offline, "--config", "degraded", "--limit", "4") == 3

    report = json.loads((offline / "eval_report_degraded.json").read_text(encoding="utf-8"))
    assert report["verdict"] == "uncalibrated"
    assert report["config"]["thresholds_sha256"] is None
    assert report["config"]["thresholds_ignored"].startswith("built for " + "0" * 64)


def test_a_threshold_file_for_these_cases_decides_the_verdict(offline, monkeypatch):
    assert published_run(offline, "--config", "new", "--limit", "5") == 3
    first = only_run_folder(offline)
    cases_path = offline / "eval" / f"{first.name}.cases.jsonl"
    built = offline / "built.json"
    built.write_text(json.dumps({
        "cases_sha256": hashlib.sha256(cases_path.read_bytes()).hexdigest(),
        "gates": {gate: {"threshold": 0} for gate in checks.THRESHOLD_GATES},
    }), encoding="utf-8")

    stamps = iter(["20990101T000000Z"])
    monkeypatch.setattr(suite, "timestamp", lambda: next(stamps))
    code = run_suite(offline, "--config", "new", "--cases", str(cases_path),
                     "--thresholds", str(built))
    report = json.loads((offline / "eval_report_new.json").read_text(encoding="utf-8"))
    assert report["config"]["thresholds_sha256"] == hashlib.sha256(
        built.read_bytes()).hexdigest()
    assert report["verdict"] in {"pass", "fail"}
    assert code in {0, 1}


# --- checking a folder that already exists ---------------------------------


def test_from_run_writes_nothing_into_the_folder_it_reads(offline):
    assert published_run(offline, "--config", "new", "--limit", "4") == 3
    source = offline / "kept" / only_run_folder(offline).name
    shutil.copytree(only_run_folder(offline), source)
    before = digest_of(source)

    report_path = offline / "from_run.json"
    assert suite.main(["--from-run", str(source), "--report", str(report_path),
                       "--quiet"]) == 3
    assert digest_of(source) == before
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["label"] == source.name
    assert report["config"]["run_folder"] == str(source)
    assert report["cases"] == 4


def test_from_run_produces_what_is_missing_in_a_copy(offline):
    assert published_run(offline, "--config", "new", "--limit", "4") == 3
    source = offline / "bare" / only_run_folder(offline).name
    shutil.copytree(only_run_folder(offline), source)
    (source / "policy_report.json").unlink()
    (source / "ledger_summary.json").unlink()
    (source / "ledger.jsonl").unlink()
    before = digest_of(source)

    report_path = offline / "from_run.json"
    assert suite.main(["--from-run", str(source), "--report", str(report_path),
                       "--config", "old", "--quiet"]) == 3
    assert digest_of(source) == before
    assert not (source / "policy_report.json").exists()
    assert json.loads(report_path.read_text(encoding="utf-8"))["label"] == "old"


def test_from_run_refuses_a_case_file_it_cannot_find(offline, capsys):
    assert published_run(offline, "--config", "new", "--limit", "3") == 3
    folder = only_run_folder(offline)
    (offline / "eval" / f"{folder.name}.cases.jsonl").unlink()

    assert suite.main(["--from-run", str(folder), "--report", str(offline / "r.json"),
                       "--quiet"]) == 2
    assert "--cases" in capsys.readouterr().err
    assert not (offline / "r.json").exists()


def test_from_run_needs_a_report_path(offline, capsys):
    assert suite.main(["--from-run", str(offline)]) == 2
    assert "--report" in capsys.readouterr().err


# --- the freeze command ----------------------------------------------------


def test_freeze_lists_the_files_the_suite_decides_with(offline):
    out = offline / "frozen.json"
    assert suite.main(["--freeze", "--out", str(out), "--quiet"]) == 0
    document = json.loads(out.read_text(encoding="utf-8"))
    assert set(document) == {"files", "created_at"}
    expected = {relative for relative in suite.FREEZE_FILES if (REPO_ROOT / relative).is_file()}
    assert expected <= set(document["files"])
    extra = set(document["files"]) - expected
    assert all(any(key.startswith(tree + "/") for tree in suite.FREEZE_TREES) for key in extra), extra
    assert "solution-op02/eval/checks.py" in document["files"]
    assert document["files"]["solution-op02/eval/checks.py"] == hashlib.sha256(
        (REPO_ROOT / "solution-op02" / "eval" / "checks.py").read_bytes()).hexdigest()
    assert list(document["files"]) == sorted(document["files"])


def test_freeze_needs_an_output_path(offline, capsys):
    assert suite.main(["--freeze"]) == 2
    assert "--out" in capsys.readouterr().err
