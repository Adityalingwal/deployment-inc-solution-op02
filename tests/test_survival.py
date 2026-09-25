"""How our Harbour copy behaves when the model never answers, under load, and across a restart.

All offline: the fake model, or a loopback server that accepts connections and
never writes a byte. Everything is written under pytest's temporary directory.

- A model that never answers must end each case cleanly and must not stop the
  run. The runner is started as a child process, the way `make run` starts it.
- Eighty cases at once through the runner must give each case exactly the tool
  calls it gets when the cases run one at a time: the fake model is a pure
  function of the transcript and every case has its own database.
- Eight cases at once through the HTTP service, the concurrency of the
  company's own runs, must all be answered, with the health check answering
  while they are in flight. The service shares one database across cases, so
  there is no one-at-a-time comparison here.
- Eighty cases at once through the HTTP service are sent and measured: how
  many are answered, how the others end, and the wall seconds are printed,
  and nothing about the replies is asserted.
- A service restarted on the same database file keeps what was written and does
  not load the seed a second time.

Wall seconds are printed and never asserted: a timing on one machine is no
guarantee on another.
"""

from __future__ import annotations

import http.client
import importlib
import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MEASURE = REPO_ROOT / "solution-op02" / "measure"
if str(MEASURE) not in sys.path:
    sys.path.insert(0, str(MEASURE))

import harbour_env  # noqa: E402

COPY_ROOT = REPO_ROOT / "solution-op02"
COPY = COPY_ROOT / "harbour"
RUNNER = "solution-op02/measure/runner.py"
PUBLISHED_CASES = (
    REPO_ROOT / "original" / "deployment-inc" / "references" / "OP-01" / "cases" / "cases.jsonl"
)
LOAD = 80
GATE = 8


def first_cases(count: int) -> list[dict]:
    cases = []
    with open(PUBLISHED_CASES, "r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                cases.append(json.loads(line))
            if len(cases) == count:
                break
    assert len(cases) == count
    return cases


def read_lines(path: Path) -> list[dict]:
    with open(path, "r", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def _evict_harbour():
    for name in [n for n in sys.modules if n == "harbour" or n.startswith("harbour.")]:
        del sys.modules[name]


# --------------------------------------------------------------------------- #
# A model that never answers
# --------------------------------------------------------------------------- #


class SilentServer:
    """Accepts every connection, counts it, keeps it open, and never writes a byte.

    Connections stay open until `close`, so the client meets a read timeout
    rather than a closed connection.
    """

    def __init__(self):
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(64)
        self.listener.settimeout(0.1)
        self.port = self.listener.getsockname()[1]
        self.accepted: list[socket.socket] = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._accept, daemon=True)
        self._thread.start()

    def _accept(self):
        while not self._stop.is_set():
            try:
                conn, _ = self.listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            self.accepted.append(conn)

    def close(self):
        self._stop.set()
        self._thread.join()
        for conn in self.accepted:
            conn.close()
        self.listener.close()


def test_a_model_that_never_answers_ends_each_case_and_not_the_run(tmp_path):
    server = SilentServer()
    try:
        env = dict(os.environ)
        for name in ("LLM_FAKE", "LLM_MODEL", "LLM_API_KEY"):
            env.pop(name, None)
        env["LLM_BASE_URL"] = f"http://127.0.0.1:{server.port}/v1"
        env["LLM_TIMEOUT"] = "1"
        env["LLM_MAX_RETRIES"] = "2"
        out = tmp_path / "raw"
        try:
            done = subprocess.run(
                [
                    sys.executable, RUNNER,
                    "--run-id", "silent",
                    "--harbour-root", "solution-op02",
                    "--limit", "3",
                    "--concurrency", "3",
                    "--out", str(out),
                    "--quiet",
                ],
                cwd=REPO_ROOT,
                env=env,
                timeout=60,
                capture_output=True,
            )
        except subprocess.TimeoutExpired as exc:
            pytest.fail(f"the runner did not finish within 60 s: {exc}")
        connections = len(server.accepted)
    finally:
        server.close()

    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    rows = read_lines(out / "silent" / "cases.jsonl")
    assert len(rows) == 3
    for row in rows:
        assert row["status"] == "failed", row["case_id"]
        assert "transport error" in row["error"], row["error"]
        assert "timed out" in row["error"], row["error"]
        assert row["audit"] == [], row["case_id"]
    run_json = json.loads((out / "silent" / "run.json").read_text(encoding="utf-8"))
    assert run_json["status"] == "completed"
    assert run_json["cases_failed"] == 3
    assert connections == 6


# --------------------------------------------------------------------------- #
# Load through the runner
# --------------------------------------------------------------------------- #


def _run_offline(out: Path, run_id: str, concurrency: int) -> float:
    env = dict(os.environ)
    env["LLM_FAKE"] = "1"
    started = time.time()
    done = subprocess.run(
        [
            sys.executable, RUNNER,
            "--run-id", run_id,
            "--harbour-root", "solution-op02",
            "--limit", str(LOAD),
            "--concurrency", str(concurrency),
            "--out", str(out),
            "--quiet",
        ],
        cwd=REPO_ROOT,
        env=env,
        timeout=300,
        capture_output=True,
    )
    seconds = time.time() - started
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    return seconds


def _check_folder(folder: Path, case_ids: list[str]) -> dict[str, dict]:
    rows = read_lines(folder / "cases.jsonl")
    assert len(rows) == LOAD
    by_id = {row["case_id"]: row for row in rows}
    assert sorted(by_id) == sorted(case_ids)
    for row in rows:
        assert row["status"] == "completed", (row["case_id"], row["error"])
        assert row["audit"], row["case_id"]

    fields = ("tool", "args_json", "result_json", "ok", "error")
    conn = sqlite3.connect(folder / "audit_log.sqlite")
    try:
        for case_id, row in by_id.items():
            stored = conn.execute(
                "SELECT tool, args_json, result_json, ok, error FROM audit_log"
                " WHERE case_id=? ORDER BY seq",
                (case_id,),
            ).fetchall()
            expected = [tuple(entry[f] for f in fields) for entry in row["audit"]]
            assert stored == expected, case_id
    finally:
        conn.close()

    seen = set()
    with open(folder / "traces.jsonl", "r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                seen.add(json.loads(line)["attributes"].get("harbour.case_id"))
    assert set(case_ids) <= seen
    return by_id


def test_eighty_cases_at_once_through_the_runner_match_one_at_a_time(tmp_path):
    case_ids = [case["case_id"] for case in first_cases(LOAD)]
    parallel_seconds = _run_offline(tmp_path / "parallel", "load", LOAD)
    serial_seconds = _run_offline(tmp_path / "serial", "load", 1)
    print(
        f"\nrunner, {LOAD} cases: concurrency {LOAD} {parallel_seconds:.2f} s,"
        f" concurrency 1 {serial_seconds:.2f} s"
    )

    parallel = _check_folder(tmp_path / "parallel" / "load", case_ids)
    serial = _check_folder(tmp_path / "serial" / "load", case_ids)

    def calls(row):
        return [(a["tool"], a["args_json"], a["ok"], a["error"]) for a in row["audit"]]

    for case_id in case_ids:
        assert calls(parallel[case_id]) == calls(serial[case_id]), case_id


# --------------------------------------------------------------------------- #
# Load through the HTTP service, and a restart
# --------------------------------------------------------------------------- #


@pytest.fixture
def copy_service(monkeypatch, tmp_path):
    """Our copy's `service` module, on a database file under `tmp_path`.

    Other tests import Harbour from the originals, so the cached modules go
    before the copy is loaded and again afterwards.
    """
    db = tmp_path / "harbour.db"
    monkeypatch.setenv("LLM_FAKE", "1")
    monkeypatch.setenv("HARBOUR_DB", str(db))
    monkeypatch.setenv("HARBOUR_TRACE_FILE", str(tmp_path / "traces.jsonl"))
    saved_path = list(sys.path)
    _evict_harbour()
    try:
        harbour_env.load_harbour(COPY_ROOT)
        service = importlib.import_module("harbour.service")
        assert Path(service.__file__).resolve().is_relative_to(COPY.resolve())
        yield SimpleNamespace(service=service, db=db)
    finally:
        _evict_harbour()
        sys.path[:] = saved_path


class Running:
    """One server built with `make_server` and served from a thread."""

    def __init__(self, service):
        self.server = service.make_server(host="127.0.0.1", port=0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()


def request(port: int, method: str, path: str, payload: dict | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
    try:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {} if body is None else {"Content-Type": "application/json"}
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        return response.status, response.read().decode("utf-8", "replace")
    finally:
        conn.close()


def case_body(case: dict) -> dict:
    return {
        "case_id": case["case_id"],
        "customer_id": case["customer_id"],
        "message": case["message"],
        "loan_id": case.get("loan_id"),
    }


def _service_load(service, cases: list[dict]) -> SimpleNamespace:
    """Sends every case as one `POST /case` at the same moment, with `/healthz` polled throughout.

    Nothing raised by a sender or by the health thread is swallowed: each one
    is recorded in `failures` or `health_failures` for the caller to judge.
    """
    running = Running(service)
    lock = threading.Lock()
    go = threading.Event()
    all_in = threading.Event()
    state = {"outstanding": 0, "unfinished": len(cases)}
    replies: list[tuple[str, int, str]] = []
    failures: list[str] = []
    health: list[tuple[int, bool, bool]] = []
    health_failures: list[str] = []

    def send(case):
        try:
            go.wait()
            with lock:
                state["outstanding"] += 1
            try:
                status, body = request(running.port, "POST", "/case", case_body(case))
            finally:
                with lock:
                    state["outstanding"] -= 1
            with lock:
                replies.append((case["case_id"], status, body))
        except Exception as exc:  # recorded for the caller
            with lock:
                failures.append(f"sender {case['case_id']}: {type(exc).__name__}: {exc}")
        finally:
            with lock:
                state["unfinished"] -= 1
                if state["unfinished"] == 0:
                    all_in.set()

    def watch():
        try:
            while not all_in.is_set():
                with lock:
                    at_send = state["outstanding"] > 0
                status, _ = request(running.port, "GET", "/healthz")
                with lock:
                    at_reply = state["outstanding"] > 0
                health.append((status, at_send, at_reply))
                all_in.wait(0.02)
        except Exception as exc:  # recorded for the caller
            with lock:
                health_failures.append(f"health: {type(exc).__name__}: {exc}")

    senders = [threading.Thread(target=send, args=(case,)) for case in cases]
    watcher = threading.Thread(target=watch)
    started = time.time()
    try:
        for thread in senders:
            thread.start()
        watcher.start()
        go.set()
        for thread in senders:
            thread.join()
        watcher.join()
        seconds = time.time() - started
    finally:
        go.set()
        all_in.set()
        running.stop()
    return SimpleNamespace(
        replies=replies,
        failures=failures,
        health=health,
        health_failures=health_failures,
        inside=[entry for entry in health if entry[1] and entry[2]],
        seconds=seconds,
    )


def test_eight_cases_at_once_through_the_service_are_all_answered(copy_service):
    cases = first_cases(GATE)
    load = _service_load(copy_service.service, cases)
    print(
        f"\nservice, {GATE} cases at once: {load.seconds:.2f} s,"
        f" {len(load.health)} health calls, {len(load.inside)} inside the load"
    )

    assert load.failures == []
    assert load.health_failures == []
    assert len(load.replies) == GATE
    for case_id, status, body in load.replies:
        assert status == 200, (case_id, status, body)
        assert "database is locked" not in body, case_id

    conn = sqlite3.connect(copy_service.db)
    try:
        with_rows = {
            r[0] for r in conn.execute("SELECT DISTINCT case_id FROM audit_log")
        }
        locked = conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE error LIKE '%database is locked%'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert {case["case_id"] for case in cases} <= with_rows
    assert locked == 0


def test_eighty_cases_at_once_through_the_service_are_measured(copy_service):
    load = _service_load(copy_service.service, first_cases(LOAD))
    answered = sum(1 for _, status, _ in load.replies if status == 200)
    other = [
        f"sender {case_id}: HTTP {status}" for case_id, status, _ in load.replies if status != 200
    ]
    print(
        f"\nservice, {LOAD} cases at once: {answered} of {LOAD} answered with HTTP 200,"
        f" {len(load.failures) + len(other)} not, {load.seconds:.2f} s;"
        f" {len(load.health)} health calls, {len(load.inside)} inside the load"
    )
    for line in load.failures + other + load.health_failures:
        print(line)


def test_a_restarted_service_keeps_its_database_and_does_not_seed_it_again(copy_service):
    first, second = first_cases(2)

    def audit_of(case_id):
        conn = sqlite3.connect(copy_service.db)
        try:
            return conn.execute(
                "SELECT seq, tool, args_json, result_json, ok, error FROM audit_log"
                " WHERE case_id=? ORDER BY seq",
                (case_id,),
            ).fetchall()
        finally:
            conn.close()

    def customers():
        conn = sqlite3.connect(copy_service.db)
        try:
            return conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        finally:
            conn.close()

    running = Running(copy_service.service)
    try:
        status, body = request(running.port, "POST", "/case", case_body(first))
        assert status == 200, body
    finally:
        running.stop()
    audit_before = audit_of(first["case_id"])
    customers_before = customers()
    assert audit_before
    assert customers_before > 0

    running = Running(copy_service.service)
    try:
        status, body = request(running.port, "GET", "/healthz")
        assert status == 200, body
        assert audit_of(first["case_id"]) == audit_before
        assert customers() == customers_before
        status, body = request(running.port, "POST", "/case", case_body(second))
        assert status == 200, body
        assert customers() == customers_before
    finally:
        running.stop()
