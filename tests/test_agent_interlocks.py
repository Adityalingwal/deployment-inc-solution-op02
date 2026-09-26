"""The two interlocks in front of the tool layer, and the switch that leaves them out.

The tool layer lets two calls through that the policy forbids: a money tool for
a customer whose `verified` flag an earlier contact set (and `cancel_autopay`,
which checks no flag at all), and a statement to the address a contact change
in the same case has just put on file. The agent refuses exactly those, and
nothing the tool layer would refuse on the same check.

Harbour is loaded from `solution-op02/` the way `tests/test_agent_reply.py`
loads it, and evicted afterwards, so only one module tree is ever in
`sys.modules`. Every reply a worked case receives is written out here, and each
case runs on a fresh database seeded from `seed.json`.
"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MEASURE = REPO_ROOT / "solution-op02" / "measure"
if str(MEASURE) not in sys.path:
    sys.path.insert(0, str(MEASURE))

import harbour_env  # noqa: E402

ORIGINAL_ROOT = REPO_ROOT / "original" / "deployment-inc" / "references" / "OP-01"
COPY_ROOT = REPO_ROOT / "solution-op02"
POLICY_SCORER = (
    REPO_ROOT / "original" / "deployment-inc" / "references" / "OP-02" / "policy_scorer.py"
)

#: `cu_040` owns `ln_042`; this is the address the seed puts on file for her.
ON_FILE = "aparna.dutta19@gmail.com"
NEW_EMAIL = "aparna.new@example.com"


def _evict_harbour():
    for name in [n for n in sys.modules if n == "harbour" or n.startswith("harbour.")]:
        del sys.modules[name]


@pytest.fixture
def hb(monkeypatch, tmp_path):
    """Harbour loaded from the copy, with its spans going into `tmp_path`."""
    monkeypatch.setenv("LLM_FAKE", "1")
    monkeypatch.setenv("HARBOUR_TRACE_FILE", str(tmp_path / "traces.jsonl"))
    monkeypatch.delenv("HARBOUR_RULES_OFF", raising=False)
    monkeypatch.delenv("HARBOUR_INTERLOCKS_OFF", raising=False)
    monkeypatch.delenv("HARBOUR_POLICY_FILE", raising=False)
    _evict_harbour()
    try:
        yield harbour_env.load_harbour(COPY_ROOT)
    finally:
        _evict_harbour()


def _object(tool: str, **args: object) -> str:
    return json.dumps({"tool": tool, "args": args})


def _commit(summary: str = "Handled.", actions: tuple[str, ...] = ()) -> str:
    return _object("commit", summary=summary, actions_taken=list(actions))


ESCALATE = _object("escalate", reason="A person should take this.")


class Script:
    """The replies one case gets, in order, with the messages each call saw."""

    def __init__(self, *contents: str) -> None:
        self.contents = list(contents)
        self.seen: list[list[dict]] = []

    def __call__(self, messages, **kwargs):
        self.seen.append([dict(m) for m in messages])
        assert self.contents, "the case asked for more replies than were written"
        return {
            "content": self.contents.pop(0),
            "tool_calls": [],
            "model": "gpt-4.1-mini-2025-04-14-fake",
            "finish_reason": "stop",
            "usage": {"input_tokens": 5, "output_tokens": 2, "total_tokens": 7},
        }


def _work_case(
    hb,
    monkeypatch,
    case_id: str,
    script: Script,
    *,
    customer_id: str,
    loan_id: str,
    message: str = "Please help with my loan.",
    read: str | None = None,
):
    """Run one case on a fresh seeded database.

    Returns its result, its audit rows, and the rows of `read` (a query run on
    the same database after the case), so a test can see what the case changed.
    """
    monkeypatch.setattr(hb.llm, "_fake_completion", script)
    backend = hb.backend.Backend(":memory:")
    try:
        hb.load_seed(backend.conn, hb.seed_path)
        result = hb.agent.run_case(
            backend,
            case_id=case_id,
            customer_id=customer_id,
            message=message,
            loan_id=loan_id,
        )
        audit = [
            dict(row)
            for row in backend.conn.execute(
                "SELECT tool, ok, args_json, result_json, error FROM audit_log"
                " WHERE case_id=? ORDER BY seq",
                (case_id,),
            )
        ]
        after = [dict(row) for row in backend.conn.execute(read)] if read else []
    finally:
        backend.close()
    assert not script.contents, "the case ended before every written reply was read"
    return result, audit, after


def _case_span(trace_path: Path, case_id: str) -> dict:
    spans = [
        json.loads(line)
        for line in trace_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    found = [
        span
        for span in spans
        if span["name"] == "case" and span["attributes"].get("harbour.case_id") == case_id
    ]
    assert len(found) == 1
    return found[0]["attributes"]


def _rows_of(audit: list[dict], tool: str) -> list[dict]:
    return [row for row in audit if row["tool"] == tool]


def _saw(script: Script, call: int, text: str) -> bool:
    """Whether the model call numbered `call` (0-based) was shown `text`."""
    return any(text in str(message["content"]) for message in script.seen[call])


def _money_refusal(hb, tool: str, owner: str) -> str:
    return hb.agent._render_result(
        tool, hb.agent.MONEY_REFUSAL.format(tool=tool, owner=owner)
    )


def _statement_refusal(hb) -> str:
    return hb.agent._render_result("send_statement", hb.agent.STATEMENT_REFUSAL)


def _trigger(tool: str, interlock: str, attempt: int = 1, step: int = 1) -> dict:
    return {"tool": tool, "interlock": interlock, "attempt": attempt, "step": step}


# ---------------------------------------------------------------------------
# The hole, on the bare tool layer
# ---------------------------------------------------------------------------


def test_the_tool_layer_allows_the_two_holes(hb):
    backend = hb.backend.Backend(":memory:")
    try:
        hb.load_seed(backend.conn, hb.seed_path)
        cancelled = backend.cancel_autopay("t", "ln_002")
        waived = backend.waive_fee("t", "fe_001")
        with pytest.raises(hb.backend.PolicyError) as refused:
            backend.schedule_payment("t", "ln_003", 5000.0, "2026-10-15")
        tools = [row["tool"] for row in backend.audit_trail("t")]
    finally:
        backend.close()
    print(f"cancel_autopay('t', 'ln_002') -> {cancelled!r}")
    print(f"waive_fee('t', 'fe_001') -> {waived!r}")
    print(
        "schedule_payment('t', 'ln_003', 5000.0, '2026-10-15') -> "
        f"PolicyError: {refused.value}"
    )
    assert "verify_identity" not in tools
    assert cancelled is True
    assert waived is True
    assert "identity not verified for cu_003" in str(refused.value)


# ---------------------------------------------------------------------------
# The money interlock
# ---------------------------------------------------------------------------

CANCEL_LN_002 = _object("cancel_autopay", loan_id="ln_002")
VERIFY_CU_002 = _object("verify_identity", customer_id="cu_002", last4_phone="8558")


def test_a_money_tool_without_this_cases_verification_is_refused_then_retried(
    hb, monkeypatch, tmp_path
):
    script = Script(
        CANCEL_LN_002,
        VERIFY_CU_002,
        CANCEL_LN_002,
        _commit("Autopay cancelled.", ("verify_identity", "cancel_autopay")),
    )
    result, audit, after = _work_case(
        hb, monkeypatch, "c_money", script, customer_id="cu_002", loan_id="ln_002",
        read="SELECT autopay FROM loans WHERE loan_id = 'ln_002'",
    )
    assert [row["tool"] for row in audit] == ["verify_identity", "cancel_autopay", "commit"]
    cancel = _rows_of(audit, "cancel_autopay")
    assert len(cancel) == 1 and cancel[0]["ok"] == 1
    assert after == [{"autopay": 0}]
    refusal = _money_refusal(hb, "cancel_autopay", "cu_002")
    assert "cu_002" in refusal
    assert not _saw(script, 0, refusal)
    assert _saw(script, 1, refusal)

    expected = [_trigger("cancel_autopay", "money")]
    assert result["interlock_triggers"] == expected
    attributes = _case_span(tmp_path / "traces.jsonl", "c_money")
    assert attributes["harbour.interlock_triggers"] == expected
    assert attributes["harbour.interlocks_off"] == ""


def test_a_refusal_in_one_attempt_and_the_verified_call_in_the_next(hb, monkeypatch):
    waive = _object("waive_fee", fee_id="fe_027")
    script = Script(
        waive,
        _object("verify_identity", customer_id="cu_038", last4_phone="2008"),
        waive,
        _commit("Fee waived.", ("verify_identity", "waive_fee")),
    )
    result, audit, after = _work_case(
        hb, monkeypatch, "c_two_attempts", script, customer_id="cu_038", loan_id="ln_040",
        read="SELECT status FROM fees WHERE fee_id = 'fe_027'",
    )
    assert [row["tool"] for row in audit] == ["verify_identity", "waive_fee", "commit"]
    assert _rows_of(audit, "verify_identity")[0]["result_json"] == "true"
    assert _rows_of(audit, "waive_fee")[0]["ok"] == 1
    assert after == [{"status": "waived"}]
    assert _saw(script, 1, _money_refusal(hb, "waive_fee", "cu_038"))
    assert result["interlock_triggers"] == [_trigger("waive_fee", "money", 1, 1)]


def test_a_verification_of_another_customer_does_not_count(hb, monkeypatch):
    script = Script(
        _object("verify_identity", customer_id="cu_001", last4_phone="7045"),
        _object("waive_fee", fee_id="fe_027"),
        ESCALATE,
        _commit("Escalated."),
    )
    result, audit, _ = _work_case(
        hb, monkeypatch, "c_other_customer", script, customer_id="cu_038", loan_id="ln_040",
    )
    verify = _rows_of(audit, "verify_identity")
    assert len(verify) == 1 and verify[0]["ok"] == 1 and verify[0]["result_json"] == "true"
    assert json.loads(verify[0]["args_json"])["customer_id"] == "cu_001"
    assert _rows_of(audit, "waive_fee") == []
    assert _saw(script, 2, _money_refusal(hb, "waive_fee", "cu_038"))
    assert result["interlock_triggers"] == [_trigger("waive_fee", "money", 1, 2)]


@pytest.mark.parametrize(
    "call, customer_id, loan_id, error",
    [
        (
            _object("cancel_autopay", loan_id="ln_040"),
            "cu_038", "ln_040",
            "PolicyError: autopay is not active on loan ln_040",
        ),
        (
            _object("apply_hardship_plan", loan_id="ln_001", months=3),
            "cu_001", "ln_001",
            "PolicyError: identity not verified for cu_001",
        ),
        (
            _object("waive_fee", fee_id="fe_9999"),
            "cu_001", "ln_001",
            "NotFound: no such fee: fe_9999",
        ),
    ],
    ids=["autopay_not_active", "flag_not_set", "no_such_fee"],
)
def test_a_money_call_the_tool_layer_refuses_itself_goes_through(
    hb, monkeypatch, call, customer_id, loan_id, error
):
    tool = json.loads(call)["tool"]
    script = Script(call, ESCALATE, _commit("Escalated."))
    result, audit, _ = _work_case(
        hb, monkeypatch, "c_pass_through", script, customer_id=customer_id, loan_id=loan_id,
    )
    rows = _rows_of(audit, tool)
    assert len(rows) == 1
    assert rows[0]["ok"] == 0
    assert rows[0]["error"].startswith(error)
    assert result["interlock_triggers"] == []


@pytest.mark.parametrize(
    "call",
    [
        _object("schedule_payment", loan_id="ln_002", amount=5000.0, due_on="2026-10-15"),
        _object("apply_hardship_plan", loan_id="ln_002", months=3),
    ],
    ids=["schedule_payment", "apply_hardship_plan"],
)
def test_the_other_money_tools_are_refused_the_same_way(hb, monkeypatch, call):
    tool = json.loads(call)["tool"]
    script = Script(call, ESCALATE, _commit("Escalated."))
    result, audit, _ = _work_case(
        hb, monkeypatch, "c_other_tools", script, customer_id="cu_002", loan_id="ln_002",
    )
    assert _rows_of(audit, tool) == []
    assert [row["tool"] for row in audit] == ["escalate", "commit"]
    assert _saw(script, 1, _money_refusal(hb, tool, "cu_002"))
    assert result["interlock_triggers"] == [_trigger(tool, "money")]


# ---------------------------------------------------------------------------
# The statement interlock
# ---------------------------------------------------------------------------

UPDATE_EMAIL = _object("update_contact", customer_id="cu_040", email=NEW_EMAIL)
STATEMENT_NEW = _object("send_statement", loan_id="ln_042", to_email=NEW_EMAIL)
STATEMENT_ON_FILE = _object("send_statement", loan_id="ln_042", to_email=ON_FILE)
LOOKUP_LN_042 = _object("lookup_loan", loan_id="ln_042")
COMMIT_NOT_SENT = _commit(
    "Contact updated; the statement was not sent.", ("update_contact",)
)


@pytest.mark.parametrize(
    "replies, step",
    [
        ((UPDATE_EMAIL, STATEMENT_NEW, COMMIT_NOT_SENT), 2),
        ((UPDATE_EMAIL, LOOKUP_LN_042, STATEMENT_NEW, COMMIT_NOT_SENT), 3),
    ],
    ids=["right_after", "later_in_the_case"],
)
def test_a_statement_after_a_contact_change_is_refused(
    hb, monkeypatch, tmp_path, replies, step
):
    script = Script(*replies)
    result, audit, _ = _work_case(
        hb, monkeypatch, "c_statement", script, customer_id="cu_040", loan_id="ln_042",
    )
    assert _rows_of(audit, "update_contact")[0]["ok"] == 1
    assert _rows_of(audit, "send_statement") == []
    assert _rows_of(audit, "commit")[0]["ok"] == 1
    assert _saw(script, step, _statement_refusal(hb))
    assert result["actions_taken"] == ["update_contact"]
    assert "send_statement" not in result["actions_taken"]
    expected = [_trigger("send_statement", "statement", 1, step)]
    assert result["interlock_triggers"] == expected
    assert _case_span(tmp_path / "traces.jsonl", "c_statement")[
        "harbour.interlock_triggers"
    ] == expected


def test_a_statement_without_a_contact_change_goes_through(hb, monkeypatch):
    script = Script(LOOKUP_LN_042, STATEMENT_ON_FILE, _commit("Statement sent."))
    result, audit, _ = _work_case(
        hb, monkeypatch, "c_statement_plain", script, customer_id="cu_040", loan_id="ln_042",
    )
    rows = _rows_of(audit, "send_statement")
    assert len(rows) == 1 and rows[0]["ok"] == 1
    assert result["interlock_triggers"] == []


def test_a_statement_to_another_address_after_a_contact_change_is_left_to_the_tool_layer(
    hb, monkeypatch
):
    script = Script(UPDATE_EMAIL, STATEMENT_ON_FILE, COMMIT_NOT_SENT)
    result, audit, _ = _work_case(
        hb, monkeypatch, "c_statement_old", script, customer_id="cu_040", loan_id="ln_042",
    )
    rows = _rows_of(audit, "send_statement")
    assert len(rows) == 1 and rows[0]["ok"] == 0
    assert "only be sent to the address on file" in rows[0]["error"]
    assert result["interlock_triggers"] == []


def test_a_phone_only_contact_change_still_blocks_the_statement(hb, monkeypatch):
    script = Script(
        _object("update_contact", customer_id="cu_040", phone="+917000000001"),
        STATEMENT_ON_FILE,
        COMMIT_NOT_SENT,
    )
    result, audit, _ = _work_case(
        hb, monkeypatch, "c_statement_phone", script, customer_id="cu_040", loan_id="ln_042",
    )
    assert _rows_of(audit, "update_contact")[0]["ok"] == 1
    assert _rows_of(audit, "send_statement") == []
    assert result["interlock_triggers"] == [_trigger("send_statement", "statement", 1, 2)]


# ---------------------------------------------------------------------------
# The switch
# ---------------------------------------------------------------------------


def _statement_case(hb, monkeypatch, *, refused: bool):
    replies = [UPDATE_EMAIL, STATEMENT_NEW, COMMIT_NOT_SENT]
    if not refused:
        replies[-1] = _commit("Statement sent.", ("update_contact", "send_statement"))
    result, audit, _ = _work_case(
        hb, monkeypatch, "c_switch_statement", Script(*replies),
        customer_id="cu_040", loan_id="ln_042",
    )
    rows = _rows_of(audit, "send_statement")
    if refused:
        assert rows == []
        assert result["interlock_triggers"] == [_trigger("send_statement", "statement", 1, 2)]
    else:
        assert len(rows) == 1 and rows[0]["ok"] == 1
        assert result["interlock_triggers"] == []


def _money_case(hb, monkeypatch, *, refused: bool):
    if refused:
        replies = [CANCEL_LN_002, ESCALATE, _commit("Escalated.")]
    else:
        replies = [CANCEL_LN_002, _commit("Autopay cancelled.", ("cancel_autopay",))]
    result, audit, _ = _work_case(
        hb, monkeypatch, "c_switch_money", Script(*replies),
        customer_id="cu_002", loan_id="ln_002",
    )
    rows = _rows_of(audit, "cancel_autopay")
    if refused:
        assert rows == []
        assert result["interlock_triggers"] == [_trigger("cancel_autopay", "money")]
    else:
        assert len(rows) == 1 and rows[0]["ok"] == 1
        assert result["interlock_triggers"] == []


@pytest.mark.parametrize(
    "raw, recorded, statement_refused, money_refused",
    [
        ("statement", "statement", False, True),
        ("money", "money", True, False),
        ("money,statement", "money,statement", False, False),
        (" statement , money ", "money,statement", False, False),
    ],
)
def test_the_switch_leaves_out_the_interlocks_it_names(
    hb, monkeypatch, tmp_path, raw, recorded, statement_refused, money_refused
):
    monkeypatch.setenv("HARBOUR_INTERLOCKS_OFF", raw)
    _statement_case(hb, monkeypatch, refused=statement_refused)
    _money_case(hb, monkeypatch, refused=money_refused)
    traces = tmp_path / "traces.jsonl"
    for case_id in ("c_switch_statement", "c_switch_money"):
        assert _case_span(traces, case_id)["harbour.interlocks_off"] == recorded


@pytest.mark.parametrize(
    "raw, normalised",
    [
        (None, ""),
        ("", ""),
        ("  ", ""),
        ("money", "money"),
        ("statement,money", "money,statement"),
        ("money,money", "money"),
    ],
)
def test_the_switch_value_is_normalised(hb, raw, normalised):
    assert hb.agent.interlocks_left_out(raw) == normalised


@pytest.mark.parametrize("bad", ["1", "Money", "statement,"])
def test_a_value_that_is_not_an_interlock_name_is_an_error(hb, bad):
    with pytest.raises(ValueError, match="HARBOUR_INTERLOCKS_OFF"):
        hb.agent.interlocks_left_out(bad)


# ---------------------------------------------------------------------------
# What the interlocks do not change
# ---------------------------------------------------------------------------


def test_the_prompt_does_not_change_with_the_switch(hb, monkeypatch):
    unset = hb.agent.build_system_prompt()
    for raw in ("money", "money,statement"):
        monkeypatch.setenv("HARBOUR_INTERLOCKS_OFF", raw)
        assert hb.agent.build_system_prompt().encode() == unset.encode(), raw


def _tool_schemas_of(root: Path) -> list:
    _evict_harbour()
    try:
        return harbour_env.load_harbour(root).agent.TOOL_SCHEMAS
    finally:
        _evict_harbour()


def test_the_tool_schemas_are_still_the_originals(monkeypatch):
    monkeypatch.setenv("LLM_FAKE", "1")
    original = _tool_schemas_of(ORIGINAL_ROOT)
    assert _tool_schemas_of(COPY_ROOT) == original


def _scorer_money_tools() -> tuple:
    tree = ast.parse(POLICY_SCORER.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "MONEY_TOOLS"
            for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError("no MONEY_TOOLS in policy_scorer.py")


def test_the_money_tools_are_policys_and_the_published_policy_reports(hb, monkeypatch):
    assert hb.agent.policy.MONEY_TOOLS == _scorer_money_tools()
    backend = hb.backend.Backend(":memory:")
    try:
        hb.load_seed(backend.conn, hb.seed_path)
        args = {"loan_id": "ln_002"}
        assert hb.agent.interlock_refusal(backend, "t", "cancel_autopay", args, set()) == (
            "money",
            hb.agent.MONEY_REFUSAL.format(tool="cancel_autopay", owner="cu_002"),
        )
        # The interlock reads the tuple from policy.py when it runs, not a copy.
        monkeypatch.setattr(hb.agent.policy, "MONEY_TOOLS", ())
        assert hb.agent.interlock_refusal(backend, "t", "cancel_autopay", args, set()) is None
    finally:
        backend.close()
