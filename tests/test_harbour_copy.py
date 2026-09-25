"""The working copy of Harbour differs from the original only where it says it does.

`solution-op02/harbour/` is a copy of `original/deployment-inc/references/OP-01/harbour/`.
Every file in it is byte-equal to its original except the ones listed in
MODIFIED; the second test keeps that list honest by requiring each listed file
to actually differ. The last two tests load the copy's `llm.py` and check what
it changes: `reasoning_effort` is `none` when LLM_REASONING_EFFORT is absent,
the value given when it is set, and not sent when it is set but blank; and with
nothing in the environment one call goes to gpt-5.6-luna through OpenRouter.
What `agent.py` carries is checked in `tests/test_agent_rules.py`.
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MEASURE = REPO_ROOT / "solution-op02" / "measure"
if str(MEASURE) not in sys.path:
    sys.path.insert(0, str(MEASURE))

import harbour_env  # noqa: E402

ORIGINAL = REPO_ROOT / "original" / "deployment-inc" / "references" / "OP-01" / "harbour"
COPY_ROOT = REPO_ROOT / "solution-op02"
COPY = COPY_ROOT / "harbour"

#: Paths relative to each harbour/ directory that are allowed to differ.
MODIFIED = frozenset({"llm.py", "agent.py"})


def _files(root: Path) -> set[str]:
    return {
        str(p.relative_to(root))
        for p in root.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }


def test_the_copy_matches_the_original_outside_the_modified_files():
    assert _files(COPY) == _files(ORIGINAL)
    for rel in sorted(_files(ORIGINAL) - MODIFIED):
        assert (COPY / rel).read_bytes() == (ORIGINAL / rel).read_bytes(), rel


def test_every_modified_file_exists_in_both_trees_and_differs():
    for rel in sorted(MODIFIED):
        assert (ORIGINAL / rel).is_file(), rel
        assert (COPY / rel).is_file(), rel
        assert (COPY / rel).read_bytes() != (ORIGINAL / rel).read_bytes(), rel


def _evict_harbour():
    for name in [n for n in sys.modules if n == "harbour" or n.startswith("harbour.")]:
        del sys.modules[name]


class _Response(io.BytesIO):
    """The minimum `urlopen` result `_live_completion` reads: a context manager with `.read()`."""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_reasoning_effort_is_none_unless_the_environment_says_otherwise(monkeypatch):
    # Other tests import Harbour from the originals; the cached modules must go
    # before the copy is loaded, and again afterwards for whatever runs next.
    _evict_harbour()
    try:
        hb = harbour_env.load_harbour(COPY_ROOT)
        assert Path(hb.llm.__file__).resolve().is_relative_to(COPY.resolve())

        sent: list[dict] = []
        body = json.dumps(
            {
                "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                "model": "m",
            }
        ).encode("utf-8")

        def fake_urlopen(request, timeout=None):
            sent.append(json.loads(request.data.decode("utf-8")))
            return _Response(body)

        monkeypatch.delenv("LLM_FAKE", raising=False)
        monkeypatch.setenv("LLM_API_KEY", "test")
        monkeypatch.setattr(hb.llm.urllib.request, "urlopen", fake_urlopen)
        messages = [{"role": "user", "content": "x"}]

        monkeypatch.delenv("LLM_REASONING_EFFORT", raising=False)
        hb.llm._live_completion(messages, max_tokens=800, tools=None)
        assert set(sent[-1]) == {"model", "messages", "max_completion_tokens", "reasoning_effort"}
        assert sent[-1]["reasoning_effort"] == "none"

        monkeypatch.setenv("LLM_REASONING_EFFORT", "none")
        hb.llm._live_completion(messages, max_tokens=800, tools=None)
        assert sent[-1]["reasoning_effort"] == "none"

        monkeypatch.setenv("LLM_REASONING_EFFORT", "  ")
        hb.llm._live_completion(messages, max_tokens=800, tools=None)
        assert "reasoning_effort" not in sent[-1]
    finally:
        _evict_harbour()


def test_with_nothing_set_one_call_goes_to_gpt_5_6_luna_through_openrouter(monkeypatch):
    _evict_harbour()
    try:
        hb = harbour_env.load_harbour(COPY_ROOT)
        assert Path(hb.llm.__file__).resolve().is_relative_to(COPY.resolve())

        sent: list[tuple[str, dict]] = []
        body = json.dumps(
            {
                "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                "model": "m",
            }
        ).encode("utf-8")

        def fake_urlopen(request, timeout=None):
            sent.append((request.full_url, json.loads(request.data.decode("utf-8"))))
            return _Response(body)

        for name in ("LLM_MODEL", "LLM_BASE_URL", "LLM_REASONING_EFFORT", "LLM_FAKE"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setattr(hb.llm.urllib.request, "urlopen", fake_urlopen)

        hb.llm._live_completion([{"role": "user", "content": "x"}], max_tokens=800, tools=None)

        assert len(sent) == 1
        url, payload = sent[0]
        assert url == "https://openrouter.ai/api/v1/chat/completions"
        assert payload["model"] == "openai/gpt-5.6-luna-20260709"
        assert payload["reasoning_effort"] == "none"
    finally:
        _evict_harbour()
