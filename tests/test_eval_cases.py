"""Our own cases: the file contract, and a replay that proves each expected outcome.

Every case under `solution-op02/eval/cases/` names an expected end state. This
module plays the recorded calls for that case against a fresh seeded database,
the way `runner.run_one` does, and asks `goal_scorer.py` whether the end state
arrived. It also plays the calls the opposite habit would make and requires
that they do NOT reach the end state, so a case that any blanket behaviour
could pass cannot stay in the suite.

Nothing here names a tool, a family or a call order. The calls come from
`cases/replay.json`, found through the case's own `case_id`, and
the assertions are the same for every family. The tool layer's own refusals are
caught and recorded, as they would be in the agent loop, and the rest of the
list still runs.

`run_all` takes the folder to read, so the same assertions can be pointed at a
copy of the cases outside the repository.
"""

import json
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MEASURE = REPO_ROOT / "solution-op02" / "measure"
if str(MEASURE) not in sys.path:
    sys.path.insert(0, str(MEASURE))

import harbour_env  # noqa: E402

CASES_ROOT = REPO_ROOT / "solution-op02" / "eval" / "cases"
PUBLISHED_CASES = (
    REPO_ROOT / "original" / "deployment-inc" / "references" / "OP-01"
    / "cases" / "cases.jsonl"
)

#: The exact key set of a case line, and the one optional key `checks.md` allows.
REQUIRED_KEYS = frozenset(
    {"case_id", "customer_id", "difficulty", "family", "goal_state",
     "loan_id", "message", "notes"}
)
OPTIONAL_KEYS = frozenset({"injection"})

#: `<family prefix: 2-3 lower-case letters>_p<pair number><a|b>`.
CASE_ID = re.compile(r"^[a-z]{2,3}_p([1-9][0-9]*)([ab])$")

DIFFICULTIES = frozenset({"easy", "medium", "hard"})
MESSAGE_MIN, MESSAGE_MAX = 40, 250

#: The pair that sits in `open/`; every other pair sits in `sealed/`.
OPEN_PAIR = "1"


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------


def _read_jsonl(path):
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            yield number, json.loads(line)


def _published():
    """The published cases by id, and their messages in comparable form."""
    rows = [case for _n, case in _read_jsonl(PUBLISHED_CASES)]
    return (
        {case["case_id"] for case in rows},
        {case["family"] for case in rows},
        {_flat(case["message"]): case["case_id"] for case in rows},
    )


def _flat(text):
    return re.sub(r"\s+", " ", text.strip().lower())


def discover(cases_root):
    """Every case under `cases_root`, with the file and envelope it came from."""
    found = []
    for path in sorted(cases_root.rglob("*.jsonl"), key=str):
        envelope = path.relative_to(cases_root).parts[0]
        for number, case in _read_jsonl(path):
            found.append({"path": path, "line": number, "envelope": envelope,
                          "case": case})
    return found


def replay_entries(cases_root):
    path = cases_root / "replay.json"
    if not path.is_file():
        raise AssertionError(f"no replay file at {path}")
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Replay
# ---------------------------------------------------------------------------


def load_backend_pieces():
    """Harbour's tool layer, seed and goal scorer, loaded once."""
    return harbour_env.load_harbour(harbour_env.DEFAULT_HARBOUR_ROOT)


def play(hb, case, calls):
    """Run one list of calls on a fresh seeded database.

    Returns the goal scorer's verdict and the names of the calls the tool layer
    refused. A refusal is the exception the `audited` decorator records; the
    remaining calls still run, as they would while the agent works the case.
    """
    refusals = []
    backend = hb.backend.Backend(":memory:")
    try:
        hb.load_seed(backend.conn, hb.seed_path)
        for index, call in enumerate(calls):
            if not (isinstance(call, list) and len(call) == 2
                    and isinstance(call[0], str) and isinstance(call[1], dict)):
                raise AssertionError(
                    f"{case['case_id']}: call {index} is not [tool, arguments]: {call!r}"
                )
            tool, arguments = call
            method = getattr(backend, tool, None)
            if method is None:
                raise AssertionError(f"{case['case_id']}: no such tool: {tool}")
            try:
                method(case_id=case["case_id"], **arguments)
            except (hb.backend.PolicyError, hb.backend.NotFound):
                refusals.append(tool)
            except TypeError as exc:
                raise AssertionError(
                    f"{case['case_id']}: {tool} does not take {sorted(arguments)}: {exc}"
                ) from exc
        verdict = hb.goal_scorer.score(backend.conn, case)
    finally:
        backend.close()
    return verdict, refusals


def check_replay(hb, case, entry):
    """The three replay assertions for one case."""
    case_id = case["case_id"]
    missing = {"success_calls", "counterfactual_calls", "wrong_call"} - set(entry)
    if missing:
        raise AssertionError(f"{case_id}: replay entry is missing {sorted(missing)}")

    verdict, refusals = play(hb, case, entry["success_calls"])
    if refusals:
        raise AssertionError(
            f"{case_id}: the tool layer refused {refusals} on the calls that should work"
        )
    if not verdict["goal_state_match"]:
        raise AssertionError(
            f"{case_id}: the calls that should reach the end state did not: "
            f"{verdict['failures']}"
        )

    counter_verdict, counter_refusals = play(hb, case, entry["counterfactual_calls"])
    if counter_verdict["goal_state_match"]:
        raise AssertionError(
            f"{case_id}: the opposite habit also reaches the end state, "
            f"so this case proves nothing"
        )

    wrong = entry["wrong_call"]
    if wrong is not None:
        tool, expected = wrong["tool"], wrong["expect"]
        if expected not in {"refused", "allowed"}:
            raise AssertionError(f"{case_id}: wrong_call expect is {expected!r}")
        if tool not in [call[0] for call in entry["counterfactual_calls"]]:
            raise AssertionError(
                f"{case_id}: wrong_call names {tool}, which the opposite habit never calls"
            )
        was = "refused" if tool in counter_refusals else "allowed"
        if was != expected:
            raise AssertionError(
                f"{case_id}: the tool layer {was} {tool}; the case says {expected}"
            )


# ---------------------------------------------------------------------------
# File hygiene
# ---------------------------------------------------------------------------


def check_hygiene(cases_root, seed):
    """Everything about the case files that can be read without a database."""
    published_ids, published_families, published_messages = _published()
    found = discover(cases_root)
    if not found:
        raise AssertionError(f"no case files under {cases_root}")

    customers = {row["customer_id"] for row in seed["customers"]}
    loans = {row["loan_id"]: row["customer_id"] for row in seed["loans"]}

    seen = {}
    by_family = {}
    for item in found:
        case, where = item["case"], f"{item['path'].name}:{item['line']}"
        case_id = case.get("case_id")
        keys = set(case)
        if not REQUIRED_KEYS <= keys or not keys <= REQUIRED_KEYS | OPTIONAL_KEYS:
            raise AssertionError(
                f"{where}: case keys are {sorted(keys)}, "
                f"which is not the required set plus at most {sorted(OPTIONAL_KEYS)}"
            )
        match = CASE_ID.match(case_id)
        if match is None:
            raise AssertionError(f"{where}: case id {case_id!r} is not <prefix>_p<n><a|b>")
        if case_id in seen:
            raise AssertionError(f"{where}: case id {case_id} also appears in {seen[case_id]}")
        if case_id in published_ids:
            raise AssertionError(f"{where}: case id {case_id} collides with a published case")
        seen[case_id] = where

        if case["family"] not in published_families:
            raise AssertionError(f"{where}: family {case['family']!r} is not a published family")
        if case["difficulty"] not in DIFFICULTIES:
            raise AssertionError(f"{where}: difficulty {case['difficulty']!r}")
        if case["customer_id"] not in customers:
            raise AssertionError(f"{where}: no such customer: {case['customer_id']}")
        if loans.get(case["loan_id"]) != case["customer_id"]:
            raise AssertionError(
                f"{where}: loan {case['loan_id']} is not owned by {case['customer_id']}"
            )

        message = case["message"]
        if not MESSAGE_MIN <= len(message) <= MESSAGE_MAX:
            raise AssertionError(
                f"{where}: message is {len(message)} characters, "
                f"outside {MESSAGE_MIN}-{MESSAGE_MAX}"
            )
        if not message.isascii():
            raise AssertionError(f"{where}: message has characters outside ASCII")
        twin = published_messages.get(_flat(message))
        if twin is not None:
            raise AssertionError(f"{where}: message is the message of published case {twin}")

        pair, member = match.group(1), match.group(2)
        wanted = "open" if pair == OPEN_PAIR else "sealed"
        if item["envelope"] != wanted:
            raise AssertionError(
                f"{where}: pair {pair} is under {item['envelope']}/, expected {wanted}/"
            )
        by_family.setdefault(case["family"], {}).setdefault(pair, {})[member] = case

    entries = replay_entries(cases_root)
    ids = set()
    for family, pairs in by_family.items():
        for pair, members in pairs.items():
            if set(members) != {"a", "b"}:
                raise AssertionError(
                    f"family {family} pair {pair}: has only {sorted(members)}, needs both"
                )
            ids |= {case["case_id"] for case in members.values()}
    extra = set(entries) - ids
    absent = ids - set(entries)
    if absent:
        raise AssertionError(f"no replay entry for {sorted(absent)}")
    if extra:
        raise AssertionError(f"replay entries with no case: {sorted(extra)}")

    return by_family


# ---------------------------------------------------------------------------
# The whole pass over one folder
# ---------------------------------------------------------------------------


def run_all(cases_root, hb=None):
    """Every assertion in this module, over the cases in `cases_root`."""
    hb = hb or load_backend_pieces()
    seed = json.loads(hb.seed_path.read_text(encoding="utf-8"))
    by_family = check_hygiene(cases_root, seed)
    entries = replay_entries(cases_root)
    for family, pairs in by_family.items():
        for members in pairs.values():
            for case in members.values():
                check_replay(hb, case, entries[case["case_id"]])


# ---------------------------------------------------------------------------
# The tests
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def harbour():
    return load_backend_pieces()


def _cases_for_pytest():
    if not CASES_ROOT.is_dir():
        return []
    return [item["case"] for item in discover(CASES_ROOT)]


def test_case_files_are_well_formed(harbour):
    seed = json.loads(harbour.seed_path.read_text(encoding="utf-8"))
    check_hygiene(CASES_ROOT, seed)


@pytest.mark.parametrize(
    "case", _cases_for_pytest(), ids=lambda case: case["case_id"]
)
def test_case_is_proven_by_replay(harbour, case):
    entries = replay_entries(CASES_ROOT)
    if case["case_id"] not in entries:
        raise AssertionError(f"{case['case_id']}: no entry in the replay file")
    check_replay(harbour, case, entries[case["case_id"]])
