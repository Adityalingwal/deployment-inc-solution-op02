#!/usr/bin/env python3
"""Run the cases against the configuration in the environment and check them.

This is what `make eval` calls. It orchestrates pieces that already exist and
adds none of their work: `solution-op02/measure/runner.py` works the cases into
a run folder, the published `policy_scorer.py` writes that folder's policy
report, `solution-op02/measure/ledger.py` writes its cost and latency summary,
and `checks.py` turns the folder into the report.

Cases run in process against a fresh in-memory database each, the way Harbour's
own suite runs them. The HTTP service seeds one database and shares it across
cases, so it cannot give a fresh one; a `TARGET_URL` in the environment is
therefore recorded as ignored rather than used.

Which model is called comes from the environment alone — `LLM_MODEL`,
`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_EXTRA_HEADERS`, `LLM_REASONING_EFFORT`,
`HARBOUR_POLICY_FILE` — and reaches Harbour untouched. Which Harbour code runs
is `HARBOUR_ROOT` when the caller sets it, and otherwise follows the label.
The caller always names the configuration, because a report that names itself
can be filed against the wrong one.

    make eval EVAL_CONFIG=old|new|degraded
    python3 solution-op02/eval/suite.py --config new
    python3 solution-op02/eval/suite.py --from-run <folder> --report <path>
    python3 solution-op02/eval/suite.py --freeze --out <path>

Exit codes: 0 every gate passed and a threshold file applied, 1 a gate failed,
2 refused before running, 3 the zero gates passed but no threshold file
applied, so there is no final verdict.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import checks  # noqa: E402
import thresholds  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO_ROOT / "solution-op02" / "eval"
MEASURE_DIR = REPO_ROOT / "solution-op02" / "measure"
RUNNER = MEASURE_DIR / "runner.py"
LEDGER = MEASURE_DIR / "ledger.py"
POLICY_SCORER = (
    REPO_ROOT / "original" / "deployment-inc" / "references" / "OP-02" / "policy_scorer.py"
)

#: The labels the caller may use, and the Harbour root each one means when the
#: caller names none. `old` is the retiring configuration's own code; `new` and
#: `degraded` both run our copy, and what makes them different is the model
#: configuration in the environment.
CONFIG_LABELS = {
    "old": REPO_ROOT / "original" / "deployment-inc" / "references" / "OP-01",
    "new": REPO_ROOT / "solution-op02",
    "degraded": REPO_ROOT / "solution-op02",
}

DEFAULT_CASES_DIR = EVAL_DIR / "cases"
DEFAULT_THRESHOLDS = EVAL_DIR / "thresholds.json"

#: What `checks_sha256` in the report covers, in this order: the code that
#: decides and the data it decides with. A reader can recompute it and tell
#: whether two reports were produced by the same checks.
CHECKS_FILES = (
    "solution-op02/eval/checks.py",
    "solution-op02/eval/thresholds.py",
    "solution-op02/eval/published_injection_map.json",
)

#: What `--freeze` records. The two case folders are listed if they exist.
FREEZE_FILES = (
    "solution-op02/eval/checks.py",
    "solution-op02/eval/thresholds.py",
    "solution-op02/eval/checks.md",
    "solution-op02/eval/published_injection_map.json",
)
FREEZE_TREES = (
    "solution-op02/eval/cases",
    "solution-op02/eval/degraded",
)

#: How many times a taken `<label>_<timestamp>` stem is retried before the run
#: is refused. Each retry waits a second, so the next timestamp differs.
STEM_ATTEMPTS = 5
STEM_WAIT_SECONDS = 1


class Refused(Exception):
    """A run that must not start. Nothing has been written when this is raised."""


class Failed(Exception):
    """A step that did not come back after the run had already started."""


def timestamp() -> str:
    """The stem's UTC timestamp. One function, so a test can replace it."""
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def checks_digest() -> str:
    """One digest over the files that decide, each named before its bytes."""
    digest = hashlib.sha256()
    for relative in CHECKS_FILES:
        digest.update(relative.encode("utf-8") + b"\n")
        digest.update((REPO_ROOT / relative).read_bytes())
        digest.update(b"\n")
    return digest.hexdigest()


def case_files(source: Path) -> list[Path]:
    """Every case file under `source`, recursively and in sorted path order."""
    source = Path(source)
    if source.is_file():
        return [source]
    if source.is_dir():
        return sorted((p for p in source.rglob("*.jsonl") if p.is_file()), key=str)
    raise Refused(f"no case file or folder at {source}")


def collect_cases(paths: list[Path], limit: int | None) -> list[str]:
    """The case lines of every file, in order, with duplicate ids refused."""
    lines: list[str] = []
    seen: dict[str, Path] = {}
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise Refused(f"{path}: {exc}") from exc
        for number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                case = json.loads(line)
            except json.JSONDecodeError as exc:
                raise Refused(f"{path} line {number}: {exc}") from exc
            case_id = case.get("case_id")
            if not isinstance(case_id, str):
                raise Refused(f"{path} line {number}: no case_id")
            if case_id in seen:
                raise Refused(f"duplicate case_id {case_id!r} in {path} and {seen[case_id]}")
            seen[case_id] = path
            lines.append(line)
    if not lines:
        raise Refused(f"no cases in {', '.join(str(p) for p in paths)}")
    return lines[:limit] if limit is not None else lines


def reserve_stem(eval_root: Path, label: str) -> tuple[str, Path]:
    """Claim a `<label>_<timestamp>` for the run folder and its case file.

    The case file is created empty and exclusively, so two invocations in the
    same second cannot share or overwrite one: whoever creates the file owns
    the stem, and the other takes a later timestamp.
    """
    eval_root.mkdir(parents=True, exist_ok=True)
    for attempt in range(STEM_ATTEMPTS):
        stem = f"{label}_{timestamp()}"
        cases_path = eval_root / f"{stem}.cases.jsonl"
        if not (eval_root / stem).exists() and not cases_path.exists():
            try:
                with open(cases_path, "x", encoding="utf-8"):
                    pass
                return stem, cases_path
            except FileExistsError:
                pass
        if attempt < STEM_ATTEMPTS - 1:
            time.sleep(STEM_WAIT_SECONDS)
    raise Refused(f"{eval_root}: no free name for {label} after {STEM_ATTEMPTS} tries")


def harbour_root_for(label: str, chosen: Path | None) -> Path:
    """The Harbour code the run uses: the caller's choice, else the label's."""
    if chosen is not None:
        return Path(chosen)
    from_env = os.environ.get("HARBOUR_ROOT")
    if from_env:
        return Path(from_env)
    return CONFIG_LABELS[label]


def read_thresholds(
    path: Path, cases_sha: str, *, explicit: bool
) -> tuple[dict | None, str | None, str | None]:
    """A threshold document, its digest, and why it was not applied.

    Thresholds are measured on one case file and mean nothing on another, so a
    file built elsewhere is set aside rather than trusted. A file the caller
    named is a refusal instead: they asked for it by name.
    """
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise Refused(f"{path}: {exc}") from exc
    built_for = document.get("cases_sha256")
    if built_for != cases_sha:
        message = f"built for {built_for}, this case file is {cases_sha}"
        if explicit:
            raise Refused(f"{path}: {message}")
        return None, None, message
    return document, checks.sha256_of(path), None


def resolve_thresholds(
    named: Path | None, cases_sha: str
) -> tuple[dict | None, str | None, str | None]:
    """The document to apply, its digest, and why one was set aside.

    A file the caller named is always read; the default one only when it is
    there, because not having calibrated yet is the ordinary state.
    """
    explicit = named is not None
    path = Path(named) if explicit else DEFAULT_THRESHOLDS
    if not explicit and not path.is_file():
        return None, None, None
    return read_thresholds(path, cases_sha, explicit=explicit)


def _run(command: list[str], *, capture: bool = False) -> subprocess.CompletedProcess:
    if capture:
        return subprocess.run(command, capture_output=True, text=True)
    return subprocess.run(command, stderr=subprocess.PIPE, text=True)


def complete_folder(folder: Path, *, quiet: bool) -> None:
    """Produce the two derived files the checks read, if they are not there."""
    if not (folder / "policy_report.json").is_file():
        done = _run([
            sys.executable, str(POLICY_SCORER),
            "--db", str(folder / "audit_log.sqlite"),
            "--report", str(folder / "policy_report.json"),
            "--quiet",
        ])
        if done.returncode != 0:
            raise Failed(f"the policy report could not be produced: {done.stderr.strip()}")
    if not (folder / "ledger_summary.json").is_file():
        done = _run([sys.executable, str(LEDGER), "--run", str(folder)], capture=True)
        if done.returncode != 0:
            raise Failed(f"the ledger could not be produced: {done.stderr.strip()}")
        if not quiet:
            print(done.stdout, end="")


def config_block(
    run_json: dict,
    *,
    cases_path: Path,
    cases_sha: str,
    thresholds_sha: str | None,
    run_folder: Path,
    target_url_ignored: bool,
    thresholds_ignored: str | None,
) -> dict:
    return {
        "harbour_root": run_json.get("harbour_root"),
        "model_requested": run_json.get("model_requested"),
        "model_returned": run_json.get("model_returned"),
        "base_url": run_json.get("base_url"),
        "cases_path": str(cases_path),
        "cases_sha256": cases_sha,
        "checks_sha256": checks_digest(),
        "thresholds_sha256": thresholds_sha,
        "run_folder": str(run_folder),
        "git_commit": run_json.get("git_commit"),
        "target_url_ignored": target_url_ignored,
        "thresholds_ignored": thresholds_ignored,
    }


def report_for(
    folder: Path,
    cases_path: Path,
    thresholds: dict | None,
    label: str,
    **config: object,
) -> dict:
    run = checks.load_run(folder)
    cases = checks.load_cases(cases_path, checks.load_injection_map())
    report = checks.evaluate(run, cases, thresholds)
    report["label"] = label
    report["config"] = config_block(
        run.run_json or {},
        cases_path=cases_path,
        cases_sha=checks.sha256_of(cases_path),
        run_folder=folder,
        **config,
    )
    return report


def announce(report: dict, path: Path, quiet: bool) -> None:
    if quiet:
        return
    print(checks.format_table(report))
    print(
        f"{report['passed']}/{report['cases']} end states matched,"
        f" verdict {report['verdict']} -> {path}"
    )


def run_mode(args: argparse.Namespace) -> int:
    if args.config not in CONFIG_LABELS:
        raise Refused(
            "usage: make eval EVAL_CONFIG=old|new|degraded [CASES=...] [HARBOUR_ROOT=...]"
            " [LIMIT=...] [CONCURRENCY=8] [OUT_ROOT=results]"
        )
    label = args.config
    if args.cases is not None:
        found = case_files(Path(args.cases))
    else:
        found = case_files(DEFAULT_CASES_DIR) if DEFAULT_CASES_DIR.is_dir() else []
        if not found:
            raise Refused(
                f"no case files under {DEFAULT_CASES_DIR}; name a file or folder with CASES="
            )
    lines = collect_cases(found, args.limit)
    harbour_root = harbour_root_for(label, args.harbour_root)
    if not (harbour_root / "harbour").is_dir():
        raise Refused(f"no harbour/ package under {harbour_root}")

    payload = "".join(line + "\n" for line in lines)
    cases_sha = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    applied, thresholds_sha, ignored = resolve_thresholds(args.thresholds, cases_sha)

    out_root = Path(args.out_root)
    eval_root = out_root / "eval"
    stem, cases_path = reserve_stem(eval_root, label)
    cases_path.write_text(payload, encoding="utf-8")

    target_url_ignored = bool(os.environ.get("TARGET_URL"))
    if target_url_ignored and not args.quiet:
        print("cases are run in process on a fresh database each; TARGET_URL is not used")

    command = [
        sys.executable, str(RUNNER),
        "--run-id", stem,
        "--out", str(eval_root),
        "--cases", str(cases_path),
        "--harbour-root", str(harbour_root),
        "--concurrency", str(args.concurrency),
    ]
    if args.quiet:
        command.append("--quiet")
    done = _run(command)
    if done.returncode == 2:
        cases_path.unlink(missing_ok=True)
        raise Refused(done.stderr.strip() or "the run was refused")
    if done.returncode != 0:
        print(done.stderr.strip() or "the run did not finish", file=sys.stderr)
        return 1

    folder = eval_root / stem
    complete_folder(folder, quiet=args.quiet)
    report = report_for(
        folder, cases_path, applied, label,
        thresholds_sha=thresholds_sha,
        target_url_ignored=target_url_ignored,
        thresholds_ignored=ignored,
    )
    destination = out_root / f"eval_report_{label}.json"
    checks.write_report(destination, report)
    announce(report, destination, args.quiet)
    return checks.exit_code(report)


def from_run_mode(args: argparse.Namespace) -> int:
    """Check a run folder that already exists, without running anything.

    A folder under `results/raw/` is a record of a paid run and is never
    written to, so anything still missing from it is produced in a copy that
    is thrown away afterwards.
    """
    source = Path(args.from_run)
    if not (source / "cases.jsonl").is_file():
        raise Refused(f"{source} is not a run folder")
    label = args.config or source.name
    cases_path = (
        Path(args.cases) if args.cases is not None
        else thresholds.default_cases_path(source)
    )
    if not cases_path.is_file():
        raise Refused(f"no case file at {cases_path}; name one with --cases")

    applied, thresholds_sha, ignored = resolve_thresholds(
        args.thresholds, checks.sha256_of(cases_path)
    )

    complete = all(
        (source / name).is_file() for name in ("policy_report.json", "ledger_summary.json")
    )
    workspace = None
    try:
        if complete:
            folder = source
        else:
            workspace = Path(tempfile.mkdtemp(prefix="eval-from-run-"))
            folder = workspace / source.name
            folder.mkdir()
            for name in ("run.json", "cases.jsonl", "audit_log.sqlite",
                         "policy_report.json", "ledger_summary.json"):
                if (source / name).is_file():
                    shutil.copy2(source / name, folder / name)
            complete_folder(folder, quiet=args.quiet)
        report = report_for(
            folder, cases_path, applied, label,
            thresholds_sha=thresholds_sha,
            target_url_ignored=bool(os.environ.get("TARGET_URL")),
            thresholds_ignored=ignored,
        )
    finally:
        if workspace is not None:
            shutil.rmtree(workspace, ignore_errors=True)
    report["config"]["run_folder"] = str(source)
    destination = Path(args.report)
    checks.write_report(destination, report)
    announce(report, destination, args.quiet)
    return checks.exit_code(report)


def freeze_document() -> dict:
    """The digest of every file the suite decides with, as it stands now."""
    files: dict[str, str] = {}
    for relative in FREEZE_FILES:
        path = REPO_ROOT / relative
        if path.is_file():
            files[relative] = checks.sha256_of(path)
    for tree in FREEZE_TREES:
        root = REPO_ROOT / tree
        if not root.is_dir():
            continue
        for path in sorted((p for p in root.rglob("*") if p.is_file()), key=str):
            files[str(path.relative_to(REPO_ROOT))] = checks.sha256_of(path)
    return {
        "files": dict(sorted(files.items())),
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + "Z",
    }


def freeze_mode(args: argparse.Namespace) -> int:
    if args.out is None:
        raise Refused("usage: suite.py --freeze --out <path>")
    document = freeze_document()
    checks.write_report(Path(args.out), document)
    if not args.quiet:
        print(f"{len(document['files'])} files -> {args.out}")
    return 0


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the suite over a configuration.")
    parser.add_argument("--config", default=None, help="old, new or degraded")
    parser.add_argument("--cases", type=Path, default=None)
    parser.add_argument("--harbour-root", type=Path, default=None)
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--out-root", type=Path, default=Path("results"))
    parser.add_argument("--thresholds", type=Path, default=None)
    parser.add_argument("--from-run", type=Path, default=None)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.freeze:
            if args.from_run is not None or args.config is not None:
                raise Refused("--freeze takes --out and nothing else")
            return freeze_mode(args)
        if args.from_run is not None:
            if args.report is None:
                raise Refused("usage: suite.py --from-run <folder> --report <path>")
            return from_run_mode(args)
        if args.limit is not None and args.limit < 1:
            raise Refused("--limit must be at least 1")
        if args.concurrency < 1:
            raise Refused("--concurrency must be at least 1")
        return run_mode(args)
    except (Refused, checks.Invalid) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    except Failed as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
