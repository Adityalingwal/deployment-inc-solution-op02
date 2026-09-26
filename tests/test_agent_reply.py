"""Reading the first action in a reply, asking once when there is none, and the counts.

Harbour is loaded from `solution-op02/` the way `tests/test_agent_rules.py`
loads it, and evicted afterwards, so only one module tree is ever in
`sys.modules`. Every reply a worked case receives is written out here: the
offline replies advance by counting the assistant turns already in the
transcript, so a reply that carries no action would otherwise make the canned
plan skip a tool.
"""

from __future__ import annotations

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


LOOKUP = _object("lookup_loan", loan_id="ln_001")
LOOKUP_ACTION = {"tool": "lookup_loan", "args": {"loan_id": "ln_001"}}
COMMIT = _object("commit", summary="Read the loan record.", actions_taken=["lookup_loan"])
COMMIT_NOTHING = _object("commit", summary="Nothing to do here.", actions_taken=[])
#: A fee id no seed row carries, so the tool layer refuses the call.
MISSING_FEE = _object("waive_fee", fee_id="fe_999")

#: The reply shapes `_recover_action` reads through, and the ones it does not.
NESTED = (
    '{"plan": "read the loan first",'
    ' "call": {"tool": "lookup_loan", "args": {"loan_id": "ln_001"}}}'
)
TRUNCATED = '{"tool": "lookup_loan", "args": {"loan_id": "ln_0'
FENCED = "```json\n" + LOOKUP + "\n```"
PROSE_BEFORE = "Let me read the loan record first.\n" + LOOKUP
RUBBISH_AFTER = LOOKUP + " <- the call I am making"
TWICE = LOOKUP + "\n" + LOOKUP
TWO_DIFFERENT = LOOKUP + "\n" + _object("escalate", reason="A person should take this.")
UNKNOWN_FIRST = '{"tool": "read_the_ledger", "args": {}}\n' + LOOKUP
BRACES_INSIDE = _object("escalate", reason="The customer wrote {see the note} to us.")

NO_ACTION_REPLIES = (NESTED, TRUNCATED, "not json")
FIRST_ACTION_REPLIES = (
    TWICE,
    TWO_DIFFERENT,
    RUBBISH_AFTER,
    PROSE_BEFORE,
    FENCED,
    UNKNOWN_FIRST,
)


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
    script: Script | None = None,
    message: str = "Can you check my loan ln_001 for me?",
):
    """Run one case on a fresh seeded database; return its result and audit rows."""
    if script is not None:
        monkeypatch.setattr(hb.llm, "_fake_completion", script)
    backend = hb.backend.Backend(":memory:")
    try:
        hb.load_seed(backend.conn, hb.seed_path)
        result = hb.agent.run_case(
            backend,
            case_id=case_id,
            customer_id="cu_001",
            message=message,
            loan_id="ln_001",
        )
        audit = [
            dict(row)
            for row in backend.conn.execute(
                "SELECT tool, ok FROM audit_log WHERE case_id=? ORDER BY seq", (case_id,)
            )
        ]
    finally:
        backend.close()
    return result, audit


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


# ---------------------------------------------------------------------------
# Reading a reply
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("reply", FIRST_ACTION_REPLIES)
def test_the_first_action_in_the_reply_is_the_one_read(hb, reply):
    assert hb.agent._recover_action(reply) == LOOKUP_ACTION


@pytest.mark.parametrize("reply", NO_ACTION_REPLIES)
def test_a_reply_with_no_action_of_its_own_is_read_as_none(hb, reply):
    assert hb.agent._recover_action(reply) is None


def test_braces_inside_an_object_do_not_cut_it_short(hb):
    assert hb.agent._recover_action("Here is the call.\n" + BRACES_INSIDE) == {
        "tool": "escalate",
        "args": {"reason": "The customer wrote {see the note} to us."},
    }


@pytest.mark.parametrize("reply", FIRST_ACTION_REPLIES + NO_ACTION_REPLIES)
def test_the_strict_reading_takes_none_of_these(hb, reply):
    assert hb.agent._parse_action(reply) is None


def test_the_strict_reading_still_takes_a_reply_that_keeps_the_contract(hb):
    assert hb.agent._parse_action(LOOKUP) == LOOKUP_ACTION
    assert hb.agent._parse_action(LOOKUP + ".\n") == LOOKUP_ACTION


# ---------------------------------------------------------------------------
# Working a case
# ---------------------------------------------------------------------------

REPLIES_TWO_OBJECTS = (TWICE, COMMIT)
REPLIES_ASKED_AGAIN = ("not json", COMMIT_NOTHING)
REPLIES_NO_ACTION = ("not json", "still not json")
REPLIES_EVERY_ATTEMPT_REFUSED = (MISSING_FEE + "\n" + MISSING_FEE,) + (MISSING_FEE,) * 5


def test_two_objects_in_one_reply_are_worked_as_the_first(hb, monkeypatch):
    script = Script(*REPLIES_TWO_OBJECTS)
    result, audit = _work_case(hb, monkeypatch, "c_two_objects", script)
    assert result["reply_repairs"] == {"first_object": 1, "asked_again": 0}
    assert result["ended_without_action"] is False
    assert result["summary"] == "Read the loan record."
    assert [row["tool"] for row in audit].count("lookup_loan") == 1


def test_a_reply_with_no_action_is_asked_again_once(hb, monkeypatch):
    script = Script(*REPLIES_ASKED_AGAIN)
    result, _ = _work_case(hb, monkeypatch, "c_asked_again", script)
    assert script.seen[1][-1] == {"role": "user", "content": hb.agent.REPLY_NUDGE}
    assert result["reply_repairs"] == {"first_object": 0, "asked_again": 1}
    assert result["ended_without_action"] is False
    assert result["summary"] == "Nothing to do here."


def test_a_second_reply_with_no_action_ends_the_case(hb, monkeypatch):
    script = Script(*REPLIES_NO_ACTION)
    result, audit = _work_case(hb, monkeypatch, "c_no_action", script)
    assert len(script.seen) == 2
    assert result["summary"] == "No action taken."
    assert result["ended_without_action"] is True
    assert result["reply_repairs"] == {"first_object": 0, "asked_again": 1}
    assert audit == []


def test_a_case_whose_replies_keep_the_contract_counts_nothing(hb, monkeypatch):
    result, _ = _work_case(
        hb, monkeypatch, "c_clean", message="Please send me my latest statement."
    )
    assert result["reply_repairs"] == {"first_object": 0, "asked_again": 0}
    assert result["ended_without_action"] is False


def test_an_action_in_between_lets_the_next_empty_reply_be_asked_again(hb, monkeypatch):
    script = Script("not json", LOOKUP, "not json", COMMIT)
    result, _ = _work_case(hb, monkeypatch, "c_asked_twice", script)
    assert len(script.seen) == 4
    assert result["reply_repairs"] == {"first_object": 0, "asked_again": 2}
    assert result["ended_without_action"] is False
    assert result["summary"] == "Read the loan record."


def test_the_last_call_of_an_attempt_is_never_asked_again(hb, monkeypatch):
    script = Script(*([LOOKUP] * 11), "not json")
    result, _ = _work_case(hb, monkeypatch, "c_last_call", script)
    assert len(script.seen) == hb.agent.MAX_STEPS_PER_ATTEMPT == 12
    assert not [
        message
        for call in script.seen
        for message in call
        if message["content"] == hb.agent.REPLY_NUDGE
    ]
    assert result["reply_repairs"] == {"first_object": 0, "asked_again": 0}
    assert result["ended_without_action"] is True
    assert result["summary"] == "No action taken."


def test_a_case_that_uses_up_its_attempts_carries_the_counts(hb, monkeypatch):
    script = Script(*REPLIES_EVERY_ATTEMPT_REFUSED)
    result, _ = _work_case(hb, monkeypatch, "c_attempts", script)
    assert len(script.seen) == hb.agent.MAX_ATTEMPTS == 6
    assert result["reply_repairs"] == {"first_object": 1, "asked_again": 0}
    assert result["ended_without_action"] is False
    assert result["summary"] == "Case ended without a commit."


#: Per case id, the replies it gets and the three span attributes it must leave:
#: the commit path, the asked-again path, the no-action path and the path that
#: uses up every attempt.
SPAN_CASES = {
    "c_two_objects": (REPLIES_TWO_OBJECTS, (1, 0, False)),
    "c_asked_again": (REPLIES_ASKED_AGAIN, (0, 1, False)),
    "c_no_action": (REPLIES_NO_ACTION, (0, 1, True)),
    "c_attempts": (REPLIES_EVERY_ATTEMPT_REFUSED, (1, 0, False)),
}


@pytest.mark.parametrize("case_id", sorted(SPAN_CASES))
def test_the_case_span_carries_what_was_read_and_asked(hb, monkeypatch, tmp_path, case_id):
    replies, (first_object, asked_again, ended) = SPAN_CASES[case_id]
    _work_case(hb, monkeypatch, case_id, Script(*replies))
    attributes = _case_span(tmp_path / "traces.jsonl", case_id)
    assert attributes["harbour.reply_first_object"] == first_object
    assert attributes["harbour.reply_asked_again"] == asked_again
    assert attributes["harbour.ended_without_action"] is ended


# ---------------------------------------------------------------------------
# What the copy did not change
# ---------------------------------------------------------------------------


def _tool_schemas_of(root: Path) -> list:
    _evict_harbour()
    try:
        return harbour_env.load_harbour(root).agent.TOOL_SCHEMAS
    finally:
        _evict_harbour()


def test_the_tool_schemas_are_the_originals(monkeypatch):
    monkeypatch.setenv("LLM_FAKE", "1")
    original = _tool_schemas_of(ORIGINAL_ROOT)
    assert _tool_schemas_of(COPY_ROOT) == original
