"""Load Harbour from a chosen root and capture what its model calls returned.

Harbour is imported and never edited. Everything a run needs to record about a
model call — timing, returned model, finish reason, token usage and the reply
text — is taken by wrapping two functions on `harbour.llm` at runtime.

Two wrappers are needed rather than one. `llm.complete` gives the reply and the
timing. `llm._normalise` is the only place the provider's raw `usage` object is
visible: Harbour's own normalisation drops the reasoning and cache breakdowns
and turns an absent `usage` into zeros, which would make "the provider sent no
usage" indistinguishable from "the provider sent zeros".

`goal_scorer.py` is loaded by file path from the untouched originals whatever
Harbour root is passed, because it belongs to the published case set and is
never copied.
"""

from __future__ import annotations

import contextvars
import functools
import importlib
import importlib.util
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_HARBOUR_ROOT = REPO_ROOT / "original" / "deployment-inc" / "references" / "OP-01"
GOAL_SCORER_PATH = DEFAULT_HARBOUR_ROOT / "goal_scorer.py"

#: Records of the model calls made while working one case. The runner installs a
#: fresh list per case; each worker thread has its own context, so nothing
#: crosses between cases.
_calls: contextvars.ContextVar = contextvars.ContextVar("measure_calls", default=None)

#: The provider's raw `usage` object for the call in flight. `_NOT_SEEN` means
#: `_normalise` did not run, which is the offline path.
_NOT_SEEN = object()
_raw_usage: contextvars.ContextVar = contextvars.ContextVar(
    "measure_raw_usage", default=_NOT_SEEN
)

#: What is recorded about one model call, in this order.
CALL_FIELDS = (
    "index", "started_at", "seconds", "model_returned", "finish_reason",
    "usage_present", "input_tokens", "output_tokens", "reasoning_tokens",
    "cached_tokens", "content", "error",
)

_installed: Any = None


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def load_harbour(root: Path) -> SimpleNamespace:
    """Import Harbour from `root` and return the pieces a run needs."""
    # Importing must leave no __pycache__ behind: the originals are verified
    # byte for byte and their folder holds nothing but the import.
    sys.dont_write_bytecode = True
    root = Path(root).resolve()
    if not (root / "harbour").is_dir():
        raise FileNotFoundError(f"no harbour/ package under {root}")
    if str(root) in sys.path:
        sys.path.remove(str(root))
    sys.path.insert(0, str(root))
    return SimpleNamespace(
        root=root,
        agent=importlib.import_module("harbour.agent"),
        backend=importlib.import_module("harbour.backend"),
        llm=importlib.import_module("harbour.llm"),
        tracing=importlib.import_module("harbour.tracing"),
        load_seed=importlib.import_module("harbour.seed_data").load_seed,
        seed_path=root / "harbour" / "seed.json",
        goal_scorer=_by_path("harbour_goal_scorer", GOAL_SCORER_PATH),
    )


def _by_path(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def new_call_log() -> list:
    """Start collecting calls for one case and return the list they land in."""
    log: list = []
    _calls.set(log)
    return log


def install_capture(llm_module) -> None:
    """Wrap the model path so calls are recorded. Safe to call twice."""
    global _installed
    if getattr(llm_module.complete, "_capture_original", None) is None:
        llm_module.complete = _wrap_complete(llm_module.complete)
    if getattr(llm_module._normalise, "_capture_original", None) is None:
        llm_module._normalise = _wrap_normalise(llm_module._normalise)
    _installed = llm_module


def uninstall_capture(llm_module=None) -> None:
    """Put the original functions back."""
    global _installed
    module = llm_module if llm_module is not None else _installed
    if module is None:
        return
    for name in ("complete", "_normalise"):
        original = getattr(getattr(module, name), "_capture_original", None)
        if original is not None:
            setattr(module, name, original)
    _installed = None


def _wrap_normalise(original):
    @functools.wraps(original)
    def wrapper(raw, model):
        _raw_usage.set(raw.get("usage") if isinstance(raw, dict) else None)
        return original(raw, model)

    wrapper._capture_original = original
    return wrapper


def _wrap_complete(original):
    @functools.wraps(original)
    def wrapper(messages, **kwargs):
        log = _calls.get()
        record = dict.fromkeys(CALL_FIELDS)
        record["started_at"] = _now()
        record["usage_present"] = False
        _raw_usage.set(_NOT_SEEN)
        started = time.time()
        result = None
        try:
            result = original(messages, **kwargs)
            return result
        except BaseException as exc:  # recorded, then re-raised unchanged
            record["error"] = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            record["seconds"] = round(time.time() - started, 6)
            _fill(record, result, _raw_usage.get())
            if log is not None:
                record["index"] = len(log) + 1
                log.append(record)

    wrapper._capture_original = original
    return wrapper


def _fill(record: dict, result, raw_usage) -> None:
    if isinstance(result, dict):
        record["model_returned"] = result.get("model")
        record["finish_reason"] = result.get("finish_reason")
        record["content"] = result.get("content")
    if raw_usage is _NOT_SEEN:
        # The offline path builds its own usage and never reaches `_normalise`,
        # so those counts are real but carry no reasoning or cache breakdown.
        usage = result.get("usage") if isinstance(result, dict) else None
        if isinstance(usage, dict) and usage:
            record["usage_present"] = True
            record["input_tokens"] = usage.get("input_tokens")
            record["output_tokens"] = usage.get("output_tokens")
        return
    if isinstance(raw_usage, dict) and raw_usage:
        record["usage_present"] = True
        record["input_tokens"] = raw_usage.get("prompt_tokens")
        record["output_tokens"] = raw_usage.get("completion_tokens")
        completion_details = raw_usage.get("completion_tokens_details")
        if isinstance(completion_details, dict):
            record["reasoning_tokens"] = completion_details.get("reasoning_tokens")
        prompt_details = raw_usage.get("prompt_tokens_details")
        if isinstance(prompt_details, dict):
            record["cached_tokens"] = prompt_details.get("cached_tokens")
