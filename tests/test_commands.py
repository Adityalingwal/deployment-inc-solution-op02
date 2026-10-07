"""The short make targets and `scripts/reproduce.sh`, by structure only.

Nothing here starts a server or works a case. `make -n` prints the commands a
target would run; a `$(MAKE)` line is still followed in that mode, so the
output shows the runner, score and suite command lines of the long forms the
short targets call. The model and gateway each short target names are read
from the dry run and from the Makefile text. The `.env` check runs a copy of the
Makefile in a temporary folder, never the repository's own `.env`.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MAKEFILE = REPO_ROOT / "Makefile"
SCRIPT = REPO_ROOT / "scripts" / "reproduce.sh"
ORIGINAL_ROOT = "original/deployment-inc/references/OP-01"
STAMP = r"\d{8}T\d{6}Z"
GATEWAY = "https://openrouter.ai/api/v1"
LUNA = "openai/gpt-5.6-luna-20260709"
MINI = "openai/gpt-4.1-mini-2025-04-14"
NANO = "openai/gpt-5.4-nano-20260317"
# Each short target, the model it names, and the long form it hands over to
# (None for `serve`, which starts the service itself).
SHORT_TARGETS = {
    "run-new": (LUNA, "run"),
    "run-old": (MINI, "run"),
    "eval-new": (LUNA, "eval"),
    "eval-old": (MINI, "eval"),
    "eval-degraded": (NANO, "eval"),
    "serve": (LUNA, None),
}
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


def test_each_short_target_names_its_own_model_and_gateway_on_the_line_that_runs_the_cases():
    for target, (model, long_form) in SHORT_TARGETS.items():
        lines = dry_run(target)
        named = [line for line in lines if "LLM_MODEL=" in line or "LLM_BASE_URL=" in line]
        assert len(named) == 1, (target, named)
        line = named[0]
        assert line.count("LLM_MODEL=") == 1 and f"LLM_MODEL={model} " in line, (target, line)
        assert line.count("LLM_BASE_URL=") == 1 and f"LLM_BASE_URL={GATEWAY} " in line, (target, line)
        if long_form is None:
            assert line.endswith(" -m harbour.service"), (target, line)
        else:
            # `$(MAKE)` is expanded to the make binary in a dry run.
            assert re.match(rf"^\S*make {long_form} ", line), (target, line)

    recipes = _recipes()
    for target, (model, long_form) in SHORT_TARGETS.items():
        named = [line.strip() for line in recipes[target] if "LLM_MODEL=" in line]
        assert len(named) == 1, (target, named)
        if long_form is None:
            expected = f"PYTHONPATH=solution-op02 LLM_MODEL={model} LLM_BASE_URL={GATEWAY} $(PYTHON) "
        else:
            # Command-line variables of the sub-make, which a `.env` value cannot override.
            expected = f"$(MAKE) {long_form} LLM_MODEL={model} LLM_BASE_URL={GATEWAY} "
        assert named[0].startswith(expected), (target, named[0])

    text = MAKEFILE.read_text(encoding="utf-8")
    assert "$${LLM_MODEL" not in text
    assert "$${LLM_BASE_URL" not in text
    for target in ("run", "score", "eval"):
        recipe = "\n".join(recipes[target])
        assert "LLM_MODEL=" not in recipe, target
        assert "LLM_BASE_URL=" not in recipe, target


def test_a_dotenv_file_is_read_by_every_target_and_an_absent_one_is_no_error(tmp_path):
    with_env = tmp_path / "with-env"
    with_env.mkdir()
    shutil.copy(MAKEFILE, with_env / "Makefile")
    (with_env / ".env").write_text(
        "LLM_API_KEY=not-a-real-key\nHARBOUR_RULES_OFF=2,4\n", encoding="utf-8"
    )
    database = subprocess.run(
        ["make", "-pn", "-C", str(with_env), "test"],
        env=_clean_env(),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert database.returncode == 0
    lines = database.stdout.splitlines()
    for number, assignment in enumerate(
        ("LLM_API_KEY = not-a-real-key", "HARBOUR_RULES_OFF = 2,4"), start=1
    ):
        # Matched line by line: the database also holds the environment's values,
        # which a failure message must not print.
        hits = [i for i, line in enumerate(lines) if line == assignment]
        assert len(hits) == 1, (assignment, len(hits))
        at = hits[0]
        assert lines[at - 1] == f"# makefile (from `.env', line {number})", (assignment, lines[at - 1])

    recipe = subprocess.run(
        ["make", "--no-print-directory", "-n", "-C", str(with_env), "run", "RUN_ID=x"],
        env=_clean_env(),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert recipe.returncode == 0, recipe.stderr
    assert 'solution-op02/measure/runner.py --run-id "x"' in recipe.stdout

    without_env = tmp_path / "without-env"
    without_env.mkdir()
    shutil.copy(MAKEFILE, without_env / "Makefile")
    done = subprocess.run(
        ["make", "-n", "-C", str(without_env), "test"],
        env=_clean_env(),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr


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
