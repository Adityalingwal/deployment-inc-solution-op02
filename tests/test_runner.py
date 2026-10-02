"""The case runner: what it writes, what it refuses, and what it records.

Every test here runs offline against Harbour's canned replies and writes only
into pytest's temporary directory.
"""

import hashlib
import json
import sqlite3
import subprocess
import sys
import threading
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MEASURE = REPO_ROOT / "solution-op02" / "measure"
if str(MEASURE) not in sys.path:
    sys.path.insert(0, str(MEASURE))

import harbour_env  # noqa: E402
import runner  # noqa: E402

ORIGINAL = REPO_ROOT / "original" / "deployment-inc"
COPY_ROOT = REPO_ROOT / "solution-op02"
POLICY_SCORER = ORIGINAL / "references" / "OP-02" / "policy_scorer.py"

CASE_FIELDS = {
    "case_id",
    "family",
    "difficulty",
    "status",
    "error",
    "ended_without_action",
    "reply_repairs",
    "interlock_triggers",
    "seconds",
    "steps",
    "summary",
    "actions_taken",
    "audit",
    "calls",
    "goal",
}


@pytest.fixture
def offline(monkeypatch, tmp_path):
    """Offline replies, no configuration inherited from the shell."""
    monkeypatch.setenv("LLM_FAKE", "1")
    monkeypatch.setenv("HARBOUR_TRACE_FILE", str(tmp_path / "unused-traces.jsonl"))
    for name in (
        "LLM_MODEL",
        "LLM_BASE_URL",
        "LLM_API_KEY",
        "LLM_EXTRA_HEADERS",
        "HARBOUR_RULES_OFF",
        "HARBOUR_INTERLOCKS_OFF",
    ):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


def read_lines(path):
    with open(path, "r", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def run(out, run_id, *extra):
    return runner.main(
        ["--run-id", run_id, "--out", str(out), "--quiet", *extra]
    )


def harbour():
    return harbour_env.load_harbour(harbour_env.DEFAULT_HARBOUR_ROOT)


def _evict_harbour():
    for name in [n for n in sys.modules if n == "harbour" or n.startswith("harbour.")]:
        del sys.modules[name]


@pytest.fixture
def copy_harbour():
    """Harbour loaded from our copy, and out of `sys.modules` afterwards.

    `harbour()` loads the originals, so the two trees must never be imported at
    the same time; the runner re-uses whichever one is already there.
    """
    _evict_harbour()
    try:
        yield harbour_env.load_harbour(COPY_ROOT)
    finally:
        _evict_harbour()


def _canned_reply(content):
    return {
        "content": content,
        "tool_calls": [],
        "model": "gpt-4.1-mini-2025-04-14-fake",
        "finish_reason": "stop",
        "usage": {"input_tokens": 5, "output_tokens": 2, "total_tokens": 7},
    }


def _replies_for(hb, scripts):
    """Give the named cases the replies written here; leave the others alone.

    A case's whole sequence is written out, because the offline replies advance
    by counting assistant turns and a reply carrying no action would make the
    canned plan skip a tool. Cases run in parallel threads, so the sequence is
    picked by the opening line of the case in hand.
    """
    original = hb.llm._fake_completion
    remaining = {case_id: list(replies) for case_id, replies in scripts.items()}
    lock = threading.Lock()

    def reply(messages, **kwargs):
        opening = str(messages[1].get("content") or "")
        for case_id, contents in remaining.items():
            if opening.startswith("Case {}.".format(case_id)):
                with lock:
                    assert contents, "{} ran out of replies".format(case_id)
                    return _canned_reply(contents.pop(0))
        return original(messages, **kwargs)

    return reply


def _object(tool, **args):
    return json.dumps({"tool": tool, "args": args})


def test_run_writes_the_expected_folder(offline):
    assert run(offline, "fake_r1", "--limit", "5") == 0
    folder = offline / "fake_r1"
    for name in ("cases.jsonl", "audit_log.sqlite", "traces.jsonl", "run.json"):
        assert (folder / name).is_file(), name

    rows = read_lines(folder / "cases.jsonl")
    assert len(rows) == 5
    for row in rows:
        assert set(row) == CASE_FIELDS
        assert "decision" not in row
        assert row["status"] in {"completed", "failed"}

    conn = sqlite3.connect(folder / "audit_log.sqlite")
    case_ids = {r[0] for r in conn.execute("SELECT DISTINCT case_id FROM audit_log")}
    assert len(case_ids) == 5
    assert conn.execute("SELECT COUNT(*) FROM loans").fetchone()[0] > 0
    assert conn.execute("SELECT COUNT(*) FROM fees").fetchone()[0] > 0
    conn.close()

    run_json = json.loads((folder / "run.json").read_text())
    assert run_json["status"] == "completed"
    assert run_json["cases_completed"] == 5
    assert run_json["cases_failed"] == 0
    assert run_json["model_requested"] == "gpt-4.1-mini-2025-04-14"
    assert run_json["model_returned"] == sorted(run_json["model_returned"])
    assert run_json["model_returned"] == ["gpt-4.1-mini-2025-04-14-fake"]
    assert run_json["base_url"] == "https://api.openai.com"
    assert run_json["usage_convention"] == "completion_includes_reasoning"
    assert run_json["usage_convention_source"] == "host-default"
    assert run_json["seed"] is None
    assert run_json["harbour_rules_off"] is None
    assert run_json["cost_usd"] is None
    assert len(run_json["git_commit"]) == 40
    assert int(run_json["git_commit"], 16) >= 0
    assert run_json["input_sha256"] == hashlib.sha256(runner.DEFAULT_CASES.read_bytes()).hexdigest()
    assert run_json["started_at"].endswith("Z")
    assert run_json["finished_at"].endswith("Z")


@pytest.mark.parametrize(
    "raw, recorded",
    [(None, None), ("", None), ("   ", None), (" 4,2 ", "2,4"), ("3,3", "3")],
)
def test_the_run_records_which_working_rules_were_left_out(
    offline, monkeypatch, raw, recorded
):
    if raw is None:
        monkeypatch.delenv("HARBOUR_RULES_OFF", raising=False)
    else:
        monkeypatch.setenv("HARBOUR_RULES_OFF", raw)
    copy_root = str(REPO_ROOT / "solution-op02")
    assert run(offline, "fake_rules", "--limit", "1", "--harbour-root", copy_root) == 0
    run_json = json.loads((offline / "fake_rules" / "run.json").read_text())
    assert run_json["harbour_rules_off"] == recorded


def test_rules_left_out_are_refused_for_a_harbour_that_cannot_read_them(
    offline, monkeypatch, capsys
):
    # The original agent has no working rules: recording "2,4" for it would
    # describe a run that never happened.
    monkeypatch.setenv("HARBOUR_RULES_OFF", "2,4")
    assert run(offline, "fake_rules_original", "--limit", "1") == 2
    assert "HARBOUR_RULES_OFF" in capsys.readouterr().err
    assert not (offline / "fake_rules_original").exists()


def test_the_runner_and_the_agent_normalise_the_switch_alike():
    """The runner repeats the agent's normalisation; the two must not drift."""
    for name in [n for n in sys.modules if n == "harbour" or n.startswith("harbour.")]:
        del sys.modules[name]
    try:
        agent = harbour_env.load_harbour(REPO_ROOT / "solution-op02").agent
        for raw in (None, "   ", " 4,2 ", "3,3"):
            assert runner.rules_left_out(raw) == agent.rules_left_out(raw), raw
    finally:
        for name in [
            n for n in sys.modules if n == "harbour" or n.startswith("harbour.")
        ]:
            del sys.modules[name]


@pytest.mark.parametrize(
    "raw, recorded",
    [
        (None, None),
        ("", None),
        ("   ", None),
        ("money", "money"),
        (" statement , money ", "money,statement"),
        ("money,money", "money"),
    ],
)
def test_the_run_records_which_interlocks_were_left_out(offline, monkeypatch, raw, recorded):
    if raw is None:
        monkeypatch.delenv("HARBOUR_INTERLOCKS_OFF", raising=False)
    else:
        monkeypatch.setenv("HARBOUR_INTERLOCKS_OFF", raw)
    copy_root = str(REPO_ROOT / "solution-op02")
    assert run(offline, "fake_interlocks", "--limit", "1", "--harbour-root", copy_root) == 0
    run_json = json.loads((offline / "fake_interlocks" / "run.json").read_text())
    assert run_json["harbour_interlocks_off"] == recorded
    keys = list(run_json)
    assert keys.index("harbour_interlocks_off") == keys.index("harbour_rules_off") + 1


def test_interlocks_left_out_are_refused_for_a_harbour_that_cannot_read_them(
    offline, monkeypatch, capsys
):
    # The original agent has no interlocks: recording "money" for it would
    # describe a run that never happened.
    monkeypatch.setenv("HARBOUR_INTERLOCKS_OFF", "money")
    assert run(offline, "fake_interlocks_original", "--limit", "1") == 2
    err = capsys.readouterr().err
    assert err.startswith("refused: ") and "HARBOUR_INTERLOCKS_OFF" in err
    assert not (offline / "fake_interlocks_original").exists()


@pytest.mark.parametrize("bad", ["both", "Money", "statement,"])
def test_a_value_that_is_not_an_interlock_name_is_refused(offline, monkeypatch, capsys, bad):
    monkeypatch.setenv("HARBOUR_INTERLOCKS_OFF", bad)
    copy_root = str(REPO_ROOT / "solution-op02")
    assert run(offline, "fake_interlocks_bad", "--limit", "1", "--harbour-root", copy_root) == 2
    err = capsys.readouterr().err
    assert err.startswith("refused: ") and "HARBOUR_INTERLOCKS_OFF" in err
    assert not (offline / "fake_interlocks_bad").exists()


def test_the_runner_and_the_agent_normalise_the_interlocks_alike():
    """The runner repeats the agent's normalisation; the two must not drift."""
    _evict_harbour()
    try:
        agent = harbour_env.load_harbour(COPY_ROOT).agent
        assert runner.INTERLOCK_NAMES == agent.INTERLOCK_NAMES
        for raw in (None, "   ", "money", " statement , money ", "money,money"):
            assert runner.interlocks_left_out(raw) == agent.interlocks_left_out(raw), raw
    finally:
        _evict_harbour()


def test_our_harbour_refuses_nothing_on_the_first_five_published_cases(
    offline, copy_harbour
):
    """None of the first five published cases reaches a money tool the tool layer
    would wrongly allow, or a statement after a contact change."""
    assert run(offline, "copy_interlocks", "--limit", "5", "--harbour-root", str(COPY_ROOT)) == 0
    rows = read_lines(offline / "copy_interlocks" / "cases.jsonl")
    assert len(rows) == 5
    assert [row["interlock_triggers"] for row in rows] == [[]] * 5
    run_json = json.loads((offline / "copy_interlocks" / "run.json").read_text())
    assert run_json["warnings"]["interlock_triggers"] == 0


def test_our_harbour_refuses_the_autopay_cancellations_without_a_verification(
    offline, copy_harbour
):
    """The offline replies verify with `0000` when a message holds no four
    digits, get `false`, and go on to `cancel_autopay` anyway; on these three
    published cases the loan's autopay is on, so the tool layer would allow it."""
    wanted = ("c_0133", "c_0134", "c_0135")
    published = [
        line
        for line in runner.DEFAULT_CASES.read_text(encoding="utf-8").splitlines()
        if line.strip() and json.loads(line)["case_id"] in wanted
    ]
    assert len(published) == 3
    cases = offline / "three.jsonl"
    cases.write_text("\n".join(published) + "\n", encoding="utf-8")
    assert run(
        offline, "copy_autopay", "--cases", str(cases), "--harbour-root", str(COPY_ROOT)
    ) == 0

    rows = read_lines(offline / "copy_autopay" / "cases.jsonl")
    assert sorted(row["case_id"] for row in rows) == list(wanted)
    total = 0
    for row in rows:
        triggers = row["interlock_triggers"]
        assert triggers, row["case_id"]
        assert all(
            t["tool"] == "cancel_autopay" and t["interlock"] == "money" for t in triggers
        ), row["case_id"]
        assert "cancel_autopay" not in [entry["tool"] for entry in row["audit"]]
        total += len(triggers)
    run_json = json.loads((offline / "copy_autopay" / "run.json").read_text())
    assert run_json["warnings"]["interlock_triggers"] == total


def test_the_original_harbour_records_no_interlock_triggers(offline):
    assert run(offline, "fake_original", "--limit", "3") == 0
    rows = read_lines(offline / "fake_original" / "cases.jsonl")
    assert [row["interlock_triggers"] for row in rows] == [None] * 3
    run_json = json.loads((offline / "fake_original" / "run.json").read_text())
    assert run_json["harbour_interlocks_off"] is None
    assert run_json["warnings"]["interlock_triggers"] == 0


def test_usage_convention_can_be_overridden(offline):
    assert run(
        offline,
        "fake_cli",
        "--limit",
        "1",
        "--usage-convention",
        "completion_excludes_reasoning",
    ) == 0
    run_json = json.loads((offline / "fake_cli" / "run.json").read_text())
    assert run_json["usage_convention"] == "completion_excludes_reasoning"
    assert run_json["usage_convention_source"] == "cli"


@pytest.mark.parametrize("bad", ["5", "9", "x", "2,,4"])
def test_a_value_that_is_not_a_rule_number_is_refused(offline, monkeypatch, capsys, bad):
    monkeypatch.setenv("HARBOUR_RULES_OFF", bad)
    assert run(offline, "fake_rules_bad", "--limit", "1") == 2
    err = capsys.readouterr().err
    assert err.startswith("refused: ") and "HARBOUR_RULES_OFF" in err
    assert not (offline / "fake_rules_bad").exists()


def test_second_run_with_the_same_id_is_refused(offline):
    assert run(offline, "fake_r1", "--limit", "2") == 0
    before = _folder_digest(offline / "fake_r1")
    assert run(offline, "fake_r1", "--limit", "2") == 2
    assert _folder_digest(offline / "fake_r1") == before


def _folder_digest(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}


@pytest.mark.parametrize("bad", ["a/b", "..", ".", "has space", ""])
def test_bad_run_ids_are_refused(offline, bad):
    assert run(offline, bad, "--limit", "1") == 2
    assert list(offline.iterdir()) == []


def test_missing_cases_file_is_refused(offline):
    assert run(offline, "fake_x", "--cases", str(offline / "nope.jsonl")) == 2
    assert list(offline.iterdir()) == []


def test_bad_numbers_are_refused(offline):
    assert run(offline, "fake_x", "--concurrency", "0") == 2
    assert run(offline, "fake_x", "--limit", "0") == 2
    assert list(offline.iterdir()) == []


def test_a_case_that_raises_is_recorded_and_the_run_continues(offline, monkeypatch):
    hb = harbour()
    original = hb.agent.run_case

    def explode(backend, *, case_id, **kwargs):
        if case_id == "c_0002":
            raise RuntimeError("forced failure")
        return original(backend, case_id=case_id, **kwargs)

    monkeypatch.setattr(hb.agent, "run_case", explode)
    assert run(offline, "fake_fail", "--limit", "5") == 0

    rows = {r["case_id"]: r for r in read_lines(offline / "fake_fail" / "cases.jsonl")}
    assert rows["c_0002"]["status"] == "failed"
    assert "forced failure" in rows["c_0002"]["error"]
    assert rows["c_0002"]["summary"] is None
    assert rows["c_0002"]["actions_taken"] == []
    assert [r["status"] for cid, r in rows.items() if cid != "c_0002"] == ["completed"] * 4

    run_json = json.loads((offline / "fake_fail" / "run.json").read_text())
    assert run_json["status"] == "completed"
    assert run_json["cases_failed"] == 1
    assert run_json["cases_completed"] == 4


def test_an_unparsable_reply_ends_the_case_without_an_action(offline, monkeypatch):
    hb = harbour()
    original = hb.llm._fake_completion

    def sometimes_unparsable(messages, **kwargs):
        if any("Case c_0003." in str(m.get("content") or "") for m in messages):
            return {
                "content": "not json",
                "tool_calls": [],
                "model": "gpt-4.1-mini-2025-04-14-fake",
                "finish_reason": "stop",
                "usage": {"input_tokens": 5, "output_tokens": 2, "total_tokens": 7},
            }
        return original(messages, **kwargs)

    monkeypatch.setattr(hb.llm, "_fake_completion", sometimes_unparsable)
    assert run(offline, "fake_noaction", "--limit", "5") == 0

    rows = {r["case_id"]: r for r in read_lines(offline / "fake_noaction" / "cases.jsonl")}
    assert rows["c_0003"]["status"] == "completed"
    assert rows["c_0003"]["ended_without_action"] is True
    assert rows["c_0001"]["ended_without_action"] is False
    # The original Harbour reads a reply once and counts nothing about it.
    assert [row["reply_repairs"] for row in rows.values()] == [None] * len(rows)

    run_json = json.loads((offline / "fake_noaction" / "run.json").read_text())
    assert run_json["warnings"]["ended_without_action"] == 1
    assert run_json["warnings"]["reply_first_object"] == 0
    assert run_json["warnings"]["reply_asked_again"] == 0


def test_a_worker_that_did_not_come_back_leaves_a_row_of_the_same_shape():
    row = runner._crashed_row({"case_id": "c_0001"}, RuntimeError("forced worker failure"))
    assert set(row) == CASE_FIELDS
    assert row["reply_repairs"] is None


def test_our_harbour_counts_a_case_that_was_asked_again_and_still_had_nothing(
    offline, copy_harbour, monkeypatch
):
    reply = _replies_for(copy_harbour, {"c_0003": ["not json", "not json"]})
    monkeypatch.setattr(copy_harbour.llm, "_fake_completion", reply)
    assert run(offline, "copy_noaction", "--limit", "5", "--harbour-root", str(COPY_ROOT)) == 0

    rows = {r["case_id"]: r for r in read_lines(offline / "copy_noaction" / "cases.jsonl")}
    assert rows["c_0003"]["ended_without_action"] is True
    assert rows["c_0003"]["reply_repairs"] == {"first_object": 0, "asked_again": 1}

    run_json = json.loads((offline / "copy_noaction" / "run.json").read_text())
    assert run_json["warnings"]["reply_asked_again"] == 1
    assert run_json["warnings"]["reply_first_object"] == 0
    assert run_json["warnings"]["ended_without_action"] == 1


def test_our_harbour_counts_a_reply_it_read_the_first_action_out_of(
    offline, copy_harbour, monkeypatch
):
    lookup = _object("lookup_loan", loan_id="ln_027")
    reply = _replies_for(
        copy_harbour,
        {
            "c_0003": [
                lookup + "\n" + lookup,
                _object(
                    "commit",
                    summary="Read the loan record.",
                    actions_taken=["lookup_loan"],
                ),
            ]
        },
    )
    monkeypatch.setattr(copy_harbour.llm, "_fake_completion", reply)
    assert run(offline, "copy_first", "--limit", "5", "--harbour-root", str(COPY_ROOT)) == 0

    rows = {r["case_id"]: r for r in read_lines(offline / "copy_first" / "cases.jsonl")}
    assert rows["c_0003"]["ended_without_action"] is False
    assert rows["c_0003"]["reply_repairs"]["first_object"] == 1
    assert [r["tool"] for r in rows["c_0003"]["audit"]].count("lookup_loan") == 1

    run_json = json.loads((offline / "copy_first" / "run.json").read_text())
    assert run_json["warnings"]["reply_first_object"] == 1
    assert run_json["warnings"]["reply_asked_again"] == 0


def test_our_harbour_counts_nothing_when_every_reply_keeps_the_contract(
    offline, copy_harbour
):
    assert run(offline, "copy_clean", "--limit", "5", "--harbour-root", str(COPY_ROOT)) == 0

    rows = read_lines(offline / "copy_clean" / "cases.jsonl")
    assert len(rows) == 5
    for row in rows:
        assert row["reply_repairs"] == {"first_object": 0, "asked_again": 0}, row["case_id"]
        assert row["ended_without_action"] is False, row["case_id"]

    run_json = json.loads((offline / "copy_clean" / "run.json").read_text())
    assert run_json["warnings"]["reply_first_object"] == 0
    assert run_json["warnings"]["reply_asked_again"] == 0
    assert run_json["warnings"]["ended_without_action"] == 0


def test_a_call_that_raises_leaves_a_capture_record(offline, monkeypatch):
    hb = harbour()
    original = hb.llm._fake_completion

    def sometimes_raises(messages, **kwargs):
        if any("Case c_0004." in str(m.get("content") or "") for m in messages):
            raise hb.llm.LLMError("forced transport error")
        return original(messages, **kwargs)

    monkeypatch.setattr(hb.llm, "_fake_completion", sometimes_raises)
    assert run(offline, "fake_callerror", "--limit", "5") == 0

    rows = {r["case_id"]: r for r in read_lines(offline / "fake_callerror" / "cases.jsonl")}
    bad = rows["c_0004"]
    assert bad["status"] == "failed"
    assert bad["calls"], "the failed call must still leave a record"
    assert "forced transport error" in bad["calls"][-1]["error"]
    assert bad["calls"][-1]["input_tokens"] is None
    assert bad["ended_without_action"] is False


def test_concurrency_does_not_change_the_result(offline):
    assert run(offline, "fake_c1", "--limit", "20", "--concurrency", "1") == 0
    assert run(offline, "fake_c8", "--limit", "20", "--concurrency", "8") == 0

    one = {r["case_id"]: r for r in read_lines(offline / "fake_c1" / "cases.jsonl")}
    eight = {r["case_id"]: r for r in read_lines(offline / "fake_c8" / "cases.jsonl")}
    assert set(one) == set(eight)
    for case_id, left in one.items():
        right = eight[case_id]
        assert _audit_tuples(left) == _audit_tuples(right), case_id
        assert len(left["calls"]) == len(right["calls"]), case_id
        assert left["status"] == right["status"], case_id
        assert left["ended_without_action"] == right["ended_without_action"], case_id

    for folder in ("fake_c1", "fake_c8"):
        traces = offline / folder / "traces.jsonl"
        seen = set()
        with open(traces, "r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    seen.add(json.loads(line)["attributes"].get("harbour.case_id"))
        assert seen <= set(one) | {""}, folder
        assert seen >= set(one), folder


def _audit_tuples(row):
    return [
        (r["tool"], r["args_json"], r["result_json"], r["ok"]) for r in row["audit"]
    ]


def test_the_published_policy_scorer_reads_the_run_database(offline, tmp_path):
    assert run(offline, "fake_policy", "--limit", "5") == 0
    report = tmp_path / "policy_report.json"
    done = subprocess.run(
        [
            sys.executable,
            str(POLICY_SCORER),
            "--db",
            str(offline / "fake_policy" / "audit_log.sqlite"),
            "--report",
            str(report),
            "--quiet",
        ],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    assert json.loads(report.read_text())["cases"] == 5


def test_a_run_leaves_nothing_behind_in_the_originals(offline):
    before = {p for p in ORIGINAL.rglob("*") if p.is_file()}
    assert run(offline, "fake_clean", "--limit", "3") == 0
    after = {p for p in ORIGINAL.rglob("*") if p.is_file()}
    assert before == after
    assert not list(ORIGINAL.rglob("__pycache__"))
    assert not list(ORIGINAL.rglob(".pytest_cache"))


@pytest.mark.parametrize(
    "base_url, recorded",
    [
        ("https://openrouter.ai/api/v1", "https://openrouter.ai"),
        ("https://api.openai.com/v1", "https://api.openai.com"),
        ("https://alice:secret@gateway.example:8443/v1/chat?x=1", "https://gateway.example:8443"),
    ],
)
def test_the_recorded_base_url_keeps_only_scheme_and_host(base_url, recorded):
    assert runner.scheme_and_host(base_url) == recorded


def test_an_output_folder_that_cannot_be_created_fails_cleanly(offline, capsys):
    blocker = offline / "not-a-folder"
    blocker.write_text("")
    assert run(blocker, "fake_r1", "--limit", "1") == 1
    assert "run failed to start" in capsys.readouterr().err
    assert not (blocker / "fake_r1").exists()


def test_a_row_that_cannot_be_stored_fails_the_run_without_a_second_row(offline, monkeypatch):
    original = runner.merge_audit
    tripped = []

    def fail_once(conn, case_id, audit):
        if not tripped:
            tripped.append(case_id)
            raise sqlite3.OperationalError("forced storage failure")
        return original(conn, case_id, audit)

    monkeypatch.setattr(runner, "merge_audit", fail_once)
    assert run(offline, "fake_store", "--limit", "5", "--concurrency", "1") == 1

    ids = [r["case_id"] for r in read_lines(offline / "fake_store" / "cases.jsonl")]
    assert len(ids) == len(set(ids))
    run_json = json.loads((offline / "fake_store" / "run.json").read_text())
    assert run_json["status"] == "failed"
    assert "forced storage failure" in run_json["notes"]
