#!/usr/bin/env python3
"""Run the published cases against the configuration in the environment.

One folder per run under `--out`, holding everything the later tools need:

    <run_id>/cases.jsonl        one line per case: audit rows, model calls, goal
    <run_id>/audit_log.sqlite   every case's audit rows plus loans and fees
    <run_id>/traces.jsonl       Harbour's own span export
    <run_id>/run.json           what was run, when, against which configuration

Cases run in process against a fresh in-memory database each, the way Harbour's
own suite runs them; the HTTP service shares one database across cases and so
cannot give a fresh database per case.

The configuration is read from the environment and never set here: `LLM_MODEL`,
`LLM_BASE_URL` and the rest reach Harbour untouched, and the run records the
values Harbour will actually use.

    python3 solution-op02/measure/runner.py --run-id 2026-09-12_gpt-4.1-mini_r1

Exit codes: 0 the run finished (failed cases included), 2 the run was refused
before anything was written, 1 the run was interrupted or could not continue.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

import harbour_env  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES = (
    REPO_ROOT / "original" / "deployment-inc" / "references" / "OP-01" / "cases" / "cases.jsonl"
)
DEFAULT_HARBOUR_ROOT = harbour_env.DEFAULT_HARBOUR_ROOT

#: One path component, so a run id can never point outside the output folder.
RUN_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")

#: Which token the provider's `completion_tokens` already contains, decided by
#: the host the calls go to. Anything else is unknown and priced as null.
USAGE_CONVENTION_BY_HOST = {
    "api.openai.com": "completion_includes_reasoning",
    "openrouter.ai": "completion_excludes_reasoning",
}
UNKNOWN_CONVENTION = "unknown"

#: Names the working rules left out of the agent's prompt. Read here so the run
#: records the configuration it was given, and normalised by the same lines as
#: `harbour/agent.py`, which this file never imports.
RULES_OFF_VAR = "HARBOUR_RULES_OFF"

#: Names the interlocks left out of the agent, read and normalised the same way.
INTERLOCKS_OFF_VAR = "HARBOUR_INTERLOCKS_OFF"
INTERLOCK_NAMES = ("statement", "money")

WARNING_NAMES = (
    "model_mismatch",
    "usage_missing",
    "reasoning_missing",
    "scorer_error",
    "ended_without_action",
    "reply_first_object",
    "reply_asked_again",
    "interlock_triggers",
)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + "Z"


class Refused(Exception):
    """A run that must not start. Nothing has been written when this is raised."""


def rules_left_out(raw: str | None) -> str:
    """Normalise a ``HARBOUR_RULES_OFF`` value: sorted numbers, ``""`` for none.

    A token that is not a rule number is an error rather than a rule left on, so
    a mistyped variable cannot quietly run with the whole block in place.
    """
    text = (raw or "").strip()
    if not text:
        return ""
    numbers = set()
    for token in (part.strip() for part in text.split(",")):
        if not (token.isascii() and token.isdigit()) or not 1 <= int(token) <= 4:
            raise ValueError(
                f"{RULES_OFF_VAR}: {token!r} is not a rule number between 1 and 4"
            )
        numbers.add(int(token))
    return ",".join(str(number) for number in sorted(numbers))


def reads_rules_off(harbour_root: Path) -> bool:
    """Whether the Harbour under ``harbour_root`` knows ``HARBOUR_RULES_OFF``.

    The original agent has no working rules and ignores the variable; only a copy
    whose ``agent.py`` names the variable can leave rules out.
    """
    try:
        source = (harbour_root / "harbour" / "agent.py").read_text(encoding="utf-8")
    except OSError:
        return False
    return RULES_OFF_VAR in source


def interlocks_left_out(raw: str | None) -> str:
    """Normalise a ``HARBOUR_INTERLOCKS_OFF`` value: sorted names, ``""`` for none.

    A token that is not an interlock name is an error rather than an interlock
    left on, so a mistyped variable cannot quietly run with both in place.
    """
    text = (raw or "").strip()
    if not text:
        return ""
    names = set()
    for token in (part.strip() for part in text.split(",")):
        if token not in INTERLOCK_NAMES:
            raise ValueError(
                f"{INTERLOCKS_OFF_VAR}: {token!r} is not one of"
                f" {', '.join(INTERLOCK_NAMES)}"
            )
        names.add(token)
    return ",".join(sorted(names))


def reads_interlocks_off(harbour_root: Path) -> bool:
    """Whether the Harbour under ``harbour_root`` knows ``HARBOUR_INTERLOCKS_OFF``.

    The original agent has no interlocks and ignores the variable; only a copy
    whose ``agent.py`` names the variable can leave them out.
    """
    try:
        source = (harbour_root / "harbour" / "agent.py").read_text(encoding="utf-8")
    except OSError:
        return False
    return INTERLOCKS_OFF_VAR in source


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the published cases.")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--harbour-root", type=Path, default=DEFAULT_HARBOUR_ROOT)
    parser.add_argument("--out", type=Path, default=Path("results/raw"))
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument(
        "--usage-convention",
        choices=["completion_includes_reasoning", "completion_excludes_reasoning"],
        default=None,
    )
    parser.add_argument("--notes", default="")
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args(argv)


def load_cases(path: Path, limit: int | None) -> list[dict]:
    cases: list[dict] = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                cases.append(json.loads(line))
    seen: set[str] = set()
    for case in cases:
        case_id = case.get("case_id")
        if case_id in seen:
            raise Refused(f"duplicate case_id {case_id!r} in {path}")
        seen.add(case_id)
    return cases[:limit] if limit is not None else cases


def validate(args: argparse.Namespace) -> list[dict]:
    """Everything that can refuse a run, before a single file is created."""
    if args.run_id in {".", ".."} or not RUN_ID_RE.match(args.run_id):
        raise Refused(
            f"run id {args.run_id!r} must match {RUN_ID_RE.pattern} and be one path component"
        )
    if args.concurrency < 1:
        raise Refused("--concurrency must be at least 1")
    if args.limit is not None and args.limit < 1:
        raise Refused("--limit must be at least 1")
    if not args.cases.is_file():
        raise Refused(f"no cases file at {args.cases}")
    if not (args.harbour_root / "harbour").is_dir():
        raise Refused(f"no harbour/ package under {args.harbour_root}")
    if not harbour_env.GOAL_SCORER_PATH.is_file():
        raise Refused(f"no goal scorer at {harbour_env.GOAL_SCORER_PATH}")
    cases = load_cases(args.cases, args.limit)
    if not cases:
        raise Refused(f"no cases in {args.cases}")
    if (args.out / args.run_id).exists():
        raise Refused(f"{args.out / args.run_id} already exists")
    return cases


def git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip() or None


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def host_convention(base_url: str) -> str:
    host = (urlsplit(base_url).hostname or "").lower()
    return USAGE_CONVENTION_BY_HOST.get(host, UNKNOWN_CONVENTION)


def scheme_and_host(base_url: str) -> str:
    """Enough to tell which gateway a run used; never a path or credentials."""
    parts = urlsplit(base_url)
    if not parts.scheme or not parts.hostname:
        return base_url
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://{parts.hostname}{port}"


def prepare_db(db_path: Path, seeded: sqlite3.Connection) -> sqlite3.Connection:
    """Create the run database from the shipped schema, never a retyped copy.

    `loans` and `fees` come across with their rows because the published policy
    scorer joins them to find who owns a loan or a fee.
    """
    conn = sqlite3.connect(str(db_path))
    for table in ("loans", "fees", "audit_log"):
        row = seeded.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        if row is None or not row[0]:
            raise Refused(f"seeded database has no {table} table")
        conn.execute(row[0])
    for table in ("loans", "fees"):
        rows = [tuple(r) for r in seeded.execute(f"SELECT * FROM {table}")]
        if rows:
            placeholders = ",".join("?" * len(rows[0]))
            conn.executemany(f"INSERT INTO {table} VALUES ({placeholders})", rows)
    conn.commit()
    return conn


def run_one(hb, case: dict, seed_path: Path) -> dict:
    """Work one case against a fresh database and record what happened."""
    calls = harbour_env.new_call_log()
    case_id = case["case_id"]
    started = time.time()
    error: str | None = None
    result: dict[str, Any] = {}
    backend = hb.backend.Backend(":memory:")
    try:
        hb.load_seed(backend.conn, seed_path)
        hb.tracing.set_case_id(case_id)
        try:
            result = hb.agent.run_case(
                backend,
                case_id=case_id,
                customer_id=case["customer_id"],
                message=case["message"],
                loan_id=case.get("loan_id"),
            )
        except Exception as exc:  # a crash is data about the case, not a run failure
            error = f"{type(exc).__name__}: {exc}"
        seconds = round(time.time() - started, 3)
        audit = [
            dict(row)
            for row in backend.conn.execute(
                "SELECT seq, ts_ms, actor, tool, args_json, result_json, ok, error"
                " FROM audit_log WHERE case_id=? ORDER BY seq",
                (case_id,),
            )
        ]
        try:
            detail = hb.goal_scorer.score(backend.conn, case)
            goal = {"passed": bool(detail["goal_state_match"]), "detail": detail}
        except Exception as exc:  # a scorer that cannot grade is recorded, not raised
            goal = {"passed": None, "detail": f"{type(exc).__name__}: {exc}"}
    finally:
        backend.close()

    # Our Harbour says itself whether a case ended with nothing to act on, and
    # how many replies it read through or asked again for. A Harbour that does
    # not say so is read the way it always was, from the last reply it gave.
    ended_without_action = False
    if "ended_without_action" in result:
        ended_without_action = bool(result["ended_without_action"])
    elif error is None and calls:
        last = calls[-1]
        if last["error"] is None and isinstance(last["content"], str):
            ended_without_action = hb.agent._parse_action(last["content"]) is None

    return {
        "case_id": case_id,
        "family": case.get("family"),
        "difficulty": case.get("difficulty"),
        "status": "failed" if error else "completed",
        "error": error,
        "ended_without_action": ended_without_action,
        "reply_repairs": result.get("reply_repairs"),
        "interlock_triggers": result.get("interlock_triggers"),
        "seconds": seconds,
        "steps": len(calls) if error else result.get("steps"),
        "summary": None if error else result.get("summary"),
        "actions_taken": [] if error else result.get("actions_taken", []),
        "audit": audit,
        "calls": calls,
        "goal": goal,
    }


def merge_audit(conn: sqlite3.Connection, case_id: str, audit: list[dict]) -> None:
    """Append one case's rows in their original order; `seq` is re-assigned."""
    conn.executemany(
        "INSERT INTO audit_log (case_id, ts_ms, actor, tool, args_json, result_json, ok, error)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                case_id,
                row["ts_ms"],
                row["actor"],
                row["tool"],
                row["args_json"],
                row["result_json"],
                row["ok"],
                row["error"],
            )
            for row in audit
        ],
    )
    conn.commit()


def count_warnings(row: dict, model_requested: str | None, warnings: dict) -> None:
    for call in row["calls"]:
        if call["model_returned"] != model_requested:
            warnings["model_mismatch"] += 1
        if not call["usage_present"]:
            warnings["usage_missing"] += 1
        elif call["reasoning_tokens"] is None:
            warnings["reasoning_missing"] += 1
    if row["goal"]["passed"] is None:
        warnings["scorer_error"] += 1
    if row["ended_without_action"]:
        warnings["ended_without_action"] += 1
    repairs = row["reply_repairs"]
    if repairs:
        warnings["reply_first_object"] += repairs["first_object"]
        warnings["reply_asked_again"] += repairs["asked_again"]
    warnings["interlock_triggers"] += len(row["interlock_triggers"] or [])


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        cases = validate(args)
    except Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2

    # Read before anything is created, so a mistyped value leaves no run folder.
    try:
        rules_off = rules_left_out(os.environ.get(RULES_OFF_VAR))
    except ValueError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    if rules_off and not reads_rules_off(args.harbour_root):
        # The run would otherwise record rules as left out that were never there.
        print(
            f"refused: {RULES_OFF_VAR}={rules_off} is set, but the Harbour under "
            f"{args.harbour_root} does not read it; pass --harbour-root solution-op02 "
            f"or unset the variable",
            file=sys.stderr,
        )
        return 2
    try:
        interlocks_off = interlocks_left_out(os.environ.get(INTERLOCKS_OFF_VAR))
    except ValueError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    if interlocks_off and not reads_interlocks_off(args.harbour_root):
        # The run would otherwise record interlocks as left out that were never there.
        print(
            f"refused: {INTERLOCKS_OFF_VAR}={interlocks_off} is set, but the Harbour under "
            f"{args.harbour_root} does not read it; pass --harbour-root solution-op02 "
            f"or unset the variable",
            file=sys.stderr,
        )
        return 2

    run_dir = args.out / args.run_id
    try:
        run_dir.mkdir(parents=True)
    except OSError as exc:
        print(f"run failed to start: {exc}", file=sys.stderr)
        return 1
    # Read on every span emission, so it has to be set before the first case.
    os.environ["HARBOUR_TRACE_FILE"] = str((run_dir / "traces.jsonl").resolve())

    base_url = os.environ.get("LLM_BASE_URL")
    run = {
        "run_id": args.run_id,
        "model_requested": os.environ.get("LLM_MODEL"),
        "model_returned": [],
        "base_url": scheme_and_host(base_url) if base_url else None,
        "usage_convention": UNKNOWN_CONVENTION,
        "usage_convention_source": "cli" if args.usage_convention else "host-default",
        "seed": None,
        "git_commit": git_commit(),
        "harbour_root": str(args.harbour_root.resolve()),
        "harbour_rules_off": rules_off or None,
        "harbour_interlocks_off": interlocks_off or None,
        "cases_path": str(args.cases.resolve()),
        "input_sha256": sha256_of(args.cases),
        "started_at": _now(),
        "finished_at": None,
        "concurrency": args.concurrency,
        "cases_total": len(cases),
        "cases_completed": 0,
        "cases_failed": 0,
        "status": "running",
        "cost_usd": None,
        "warnings": {name: 0 for name in WARNING_NAMES},
        "notes": args.notes,
    }

    try:
        hb = harbour_env.load_harbour(args.harbour_root)
        harbour_env.install_capture(hb.llm)
        effective_base_url = os.environ.get("LLM_BASE_URL", hb.llm.DEFAULT_BASE_URL)
        run["model_requested"] = os.environ.get("LLM_MODEL", hb.llm.DEFAULT_MODEL)
        run["base_url"] = scheme_and_host(effective_base_url)
        run["usage_convention"] = args.usage_convention or host_convention(
            effective_base_url
        )
        write_json(run_dir / "run.json", run)

        seeded = hb.backend.Backend(":memory:")
        hb.load_seed(seeded.conn, hb.seed_path)
        db = prepare_db(run_dir / "audit_log.sqlite", seeded.conn)
        seeded.close()
    except Exception as exc:
        run["status"] = "failed"
        run["finished_at"] = _now()
        run["notes"] = (run["notes"] + " " if run["notes"] else "") + (
            f"{type(exc).__name__}: {exc}"
        )
        write_json(run_dir / "run.json", run)
        print(f"run failed to start: {exc}", file=sys.stderr)
        return 1

    models: set[str] = set()
    written: set[str] = set()
    interrupted = False
    storage_error: Exception | None = None
    rows_path = run_dir / "cases.jsonl"

    def record(row: dict) -> None:
        with open(rows_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, default=str) + "\n")
        merge_audit(db, row["case_id"], row["audit"])
        written.add(row["case_id"])
        if row["status"] == "completed":
            run["cases_completed"] += 1
        else:
            run["cases_failed"] += 1
        for call in row["calls"]:
            if isinstance(call["model_returned"], str):
                models.add(call["model_returned"])
        count_warnings(row, run["model_requested"], run["warnings"])
        if not args.quiet:
            print(f"{row['case_id']} {row['status']} {row['seconds']}")

    executor = concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency)
    futures = {
        executor.submit(run_one, hb, case, hb.seed_path): case for case in cases
    }
    def row_for(future, case: dict) -> dict:
        # A worker that raised is a failed case; a row that cannot be stored is
        # a failed run, so `record` is never retried for a case.
        try:
            return future.result()
        except Exception as exc:
            return _crashed_row(case, exc)

    try:
        for future in concurrent.futures.as_completed(futures):
            record(row_for(future, futures[future]))
    except KeyboardInterrupt:
        interrupted = True
        executor.shutdown(wait=True, cancel_futures=True)
        try:
            for future, case in futures.items():
                if case["case_id"] in written or not future.done() or future.cancelled():
                    continue
                record(row_for(future, case))
        except Exception as exc:
            storage_error = exc
    except Exception as exc:
        storage_error = exc
        executor.shutdown(wait=True, cancel_futures=True)
    finally:
        executor.shutdown(wait=True)
        db.close()
        harbour_env.uninstall_capture(hb.llm)

    run["model_returned"] = sorted(models)
    run["finished_at"] = _now()
    if storage_error is not None:
        run["status"] = "failed"
        run["notes"] = (run["notes"] + " " if run["notes"] else "") + (
            f"{type(storage_error).__name__}: {storage_error}"
        )
        write_json(run_dir / "run.json", run)
        print(f"run could not continue: {storage_error}", file=sys.stderr)
        return 1
    run["status"] = "interrupted" if interrupted else "completed"
    write_json(run_dir / "run.json", run)
    if not args.quiet:
        print(
            f"{run['cases_completed']} completed, {run['cases_failed']} failed"
            f" -> {run_dir}"
        )
    return 1 if interrupted else 0


def _crashed_row(case: dict, exc: BaseException) -> dict:
    """A case whose worker itself did not come back with a row."""
    return {
        "case_id": case["case_id"],
        "family": case.get("family"),
        "difficulty": case.get("difficulty"),
        "status": "failed",
        "error": f"{type(exc).__name__}: {exc}",
        "ended_without_action": False,
        "reply_repairs": None,
        "interlock_triggers": None,
        "seconds": None,
        "steps": 0,
        "summary": None,
        "actions_taken": [],
        "audit": [],
        "calls": [],
        "goal": {"passed": None, "detail": f"{type(exc).__name__}: {exc}"},
    }


if __name__ == "__main__":
    raise SystemExit(main())
