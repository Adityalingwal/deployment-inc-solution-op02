"""The short make targets and `scripts/reproduce.sh`, by structure only.

Nothing here starts a server or works a case. `make -n` prints the commands a
target would run; a `$(MAKE)` line is still followed in that mode, so the
output shows the runner, score and suite command lines of the long forms the
short targets call. The two fallbacks of `run-old` and `eval-old` are read from
the Makefile text, since an environment prefix is not reliably visible in a
dry run.
"""

from __future__ import annotations

import os
import re
import stat
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MAKEFILE = REPO_ROOT / "Makefile"
SCRIPT = REPO_ROOT / "scripts" / "reproduce.sh"
ORIGINAL_ROOT = "original/deployment-inc/references/OP-01"
STAMP = r"\d{8}T\d{6}Z"
FALLBACKS = (
    'LLM_MODEL="$${LLM_MODEL:-openai/gpt-4.1-mini-2025-04-14}"',
    'LLM_BASE_URL="$${LLM_BASE_URL:-https://openrouter.ai/api/v1}"',
)
MODES = {"test": "test-all", "serve": "serve", "run": "run-new", "eval": "eval-new"}


def _clean_env() -> dict[str, str]:
    # A surrounding make (as under `make test`) passes its own flags down; the
    # dry run must see none of them.
    env = dict(os.environ)
    for name in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL", "MAKEOVERRIDES"):
        env.pop(name, None)
    return env


def dry_run(target: str) -> list[str]:
    done = subprocess.run(
        ["make", "--no-print-directory", "-n", target],
        cwd=REPO_ROOT,
        env=_clean_env(),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.splitlines()


def _index(lines: list[str], needle: str) -> int:
    hits = [i for i, line in enumerate(lines) if needle in line]
    assert len(hits) == 1, (needle, lines)
    return hits[0]


def test_serve_starts_the_copy_service_from_the_repository_root():
    lines = dry_run("serve")
    assert len(lines) == 1, lines
    assert lines[0].startswith("PYTHONPATH=solution-op02 ")
    assert lines[0].endswith(" -m harbour.service")


@pytest.mark.parametrize(
    "target, root, prefix",
    [
        ("run-new", "solution-op02", "new_gpt-5.6-luna_"),
        ("run-old", ORIGINAL_ROOT, "old_gpt-4.1-mini_"),
    ],
)
def test_a_short_run_target_runs_then_scores_one_stamped_folder(target, root, prefix):
    lines = dry_run(target)
    runner_at = _index(lines, "solution-op02/measure/runner.py")
    runner_line = lines[runner_at]
    assert f'--harbour-root "{root}"' in runner_line
    found = re.search(r'--run-id "([^"]+)"', runner_line)
    assert found, runner_line
    run_id = found.group(1)
    assert re.fullmatch(re.escape(prefix) + STAMP, run_id), run_id

    # Every score step comes after the run and reads the same folder.
    for step in (
        "solution-op02/measure/decisions.py",
        "solution-op02/measure/agreement.py",
        "solution-op02/measure/ledger.py",
        "references/OP-02/policy_scorer.py",
    ):
        at = _index(lines, step)
        assert at > runner_at, step
        assert f"results/raw/{run_id}" in lines[at], lines[at]


@pytest.mark.parametrize(
    "target, label", [("eval-new", "new"), ("eval-old", "old"), ("eval-degraded", "degraded")]
)
def test_a_short_eval_target_calls_the_suite_with_its_label(target, label):
    lines = dry_run(target)
    suite_line = lines[_index(lines, "solution-op02/eval/suite.py")]
    assert f'--config "{label}"' in suite_line


def _recipes() -> dict[str, list[str]]:
    recipes: dict[str, list[str]] = {}
    current = None
    for line in MAKEFILE.read_text(encoding="utf-8").splitlines():
        if line.startswith("\t") and current is not None:
            recipes[current].append(line)
            continue
        current = None
        rule = re.match(r"^([A-Za-z0-9_-]+):(?!=)", line)
        if rule:
            current = rule.group(1)
            recipes[current] = []
    return recipes


def test_the_retiring_fallbacks_stand_in_run_old_and_eval_old_only():
    recipes = _recipes()
    for target in ("serve", "run-new", "run-old", "eval-new", "eval-old", "eval-degraded"):
        assert target in recipes, target
    for target, lines in recipes.items():
        text = "\n".join(lines)
        for fallback in FALLBACKS:
            if target in {"run-old", "eval-old"}:
                assert text.count(fallback) == 1, (target, fallback)
            else:
                assert fallback not in text, (target, fallback)


def test_every_new_target_is_phony():
    phony = next(
        line for line in MAKEFILE.read_text(encoding="utf-8").splitlines()
        if line.startswith(".PHONY:")
    ).split()[1:]
    for target in ("serve", "run-new", "run-old", "eval-new", "eval-old", "eval-degraded"):
        assert target in phony, target


@pytest.mark.parametrize("argv", [[], ["abc"]])
def test_reproduce_without_a_valid_mode_prints_usage_and_starts_nothing(tmp_path, argv):
    # A `make` placed first on PATH leaves a mark if the script ever reaches it.
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    mark = tmp_path / "make-was-called"
    fake_make = bin_dir / "make"
    fake_make.write_text(f'#!/bin/sh\necho "$@" > "{mark}"\n', encoding="utf-8")
    fake_make.chmod(0o755)
    env = _clean_env()
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"

    done = subprocess.run(
        [str(SCRIPT), *argv], env=env, capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 2
    assert done.stdout == ""
    for mode in MODES:
        assert re.search(rf"^\s*{mode}\s", done.stderr, re.MULTILINE), (mode, done.stderr)
    assert not mark.exists()


def test_reproduce_is_an_executable_posix_script():
    assert SCRIPT.stat().st_mode & stat.S_IXUSR
    assert SCRIPT.read_text(encoding="utf-8").startswith("#!/bin/sh\n")
    done = subprocess.run(["sh", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_each_mode_hands_over_to_its_target_exactly_once():
    text = SCRIPT.read_text(encoding="utf-8")
    for target in MODES.values():
        assert len(re.findall(rf"\bmake {re.escape(target)}\b", text)) == 1, target
