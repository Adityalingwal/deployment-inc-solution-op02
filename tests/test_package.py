"""The two files that describe the runs, held against the run folders.

`results/manifest.json` lists every run folder with its model, counts, tokens
and cost, and the decision agreement claimed for the final configuration.
`results/equivalence.jsonl` holds the paired old and new decisions of the run
that claim rests on. These checks keep both consistent with the folders they
describe; they read files only and write nothing.
"""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath

REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST = REPO_ROOT / "results" / "manifest.json"
EQUIVALENCE = REPO_ROOT / "results" / "equivalence.jsonl"
CLAIMED_RUN = REPO_ROOT / "results" / "raw" / "2026-10-03_gpt-5.6-luna_four-rules_r2"
PUBLISHED_CASES = 180


def _runs() -> list[dict]:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))["runs"]


def test_every_run_folder_is_a_relative_existing_directory_with_no_symlink():
    for run in _runs():
        raw_path = PurePosixPath(run["raw_path"])
        assert not raw_path.is_absolute(), raw_path
        assert ".." not in raw_path.parts, raw_path
        current = REPO_ROOT
        for part in raw_path.parts:
            current = current / part
            assert not current.is_symlink(), current
        assert current.is_dir(), raw_path


def test_every_run_id_is_unique_and_names_its_folder():
    runs = _runs()
    run_ids = [run["run_id"] for run in runs]
    assert len(run_ids) == len(set(run_ids))
    for run in runs:
        assert PurePosixPath(run["raw_path"]).name == run["run_id"], run["run_id"]


def test_the_claimed_agreement_equals_the_claimed_runs_agreement_rate():
    claimed = json.loads(MANIFEST.read_text(encoding="utf-8"))["claimed"]
    agreement = json.loads((CLAIMED_RUN / "agreement.json").read_text(encoding="utf-8"))
    assert claimed["decision_agreement"] == agreement["rate"]


def test_the_paired_decisions_hold_one_old_and_one_new_decision_per_published_case():
    rows = [
        json.loads(line)
        for line in EQUIVALENCE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(rows) == PUBLISHED_CASES
    ids = [row["id"] for row in rows]
    assert len(ids) == len(set(ids))
    for row in rows:
        assert set(row) == {"id", "old", "new"}, row["id"]
        for side in ("old", "new"):
            decision = row[side]
            assert isinstance(decision, dict), (row["id"], side)
            assert set(decision) == {"tools", "escalated", "committed"}, (row["id"], side)
            assert isinstance(decision["escalated"], bool), (row["id"], side)
            assert isinstance(decision["committed"], bool), (row["id"], side)
            assert isinstance(decision["tools"], list), (row["id"], side)
            for tool in decision["tools"]:
                assert isinstance(tool, dict) and set(tool) == {"name", "args"}, (row["id"], side)
                assert isinstance(tool["name"], str) and tool["name"], (row["id"], side)
                assert isinstance(tool["args"], dict), (row["id"], side)


def test_the_paired_decisions_are_a_byte_copy_of_the_claimed_runs_file():
    assert EQUIVALENCE.read_bytes() == (CLAIMED_RUN / "equivalence.jsonl").read_bytes()
