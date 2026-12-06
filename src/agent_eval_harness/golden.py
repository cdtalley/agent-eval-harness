"""Golden-trajectory checks: did the agent call the right tools, in the right order, with the
right arguments?

A golden trajectory is written once by someone who knows the correct behavior, then every
prompt or model change is checked against it. Arguments are matched with small, explicit
matchers so a golden file can say "exactly A1001", "about 89.99", or "anything" per field:

    "A1001"                               exact (numbers compared with 1e-9 tolerance)
    {"$approx": 89.99, "tol": 0.005}      numeric tolerance
    {"$regex": "^A\\\\d{4}$"}              full-match regex on str(value)
    {"$one_of": ["apparel", "shoes"]}     membership
    {"$any": true}                        present, any value
    {"$absent": true}                     must not be passed

Ordering modes: ``strict`` (exact sequence, no extras), ``in_order`` (expected calls appear in
order, extra calls allowed) and ``any_order`` (multiset match).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

from agent_eval_harness.tracing import ToolCall, Trajectory

ORDER_MODES = ("strict", "in_order", "any_order")


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str = ""
    source: str = "golden"  # golden | judge

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "passed": self.passed,
            "detail": self.detail,
            "source": self.source,
        }


@dataclass
class ExpectedCall:
    tool: str
    args: dict[str, Any] = field(default_factory=dict)
    exact_args: bool = False  # if True, no unexpected argument keys allowed

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ExpectedCall:
        return cls(d["tool"], d.get("args", {}), bool(d.get("exact_args", False)))


@dataclass
class GoldenTrajectory:
    calls: list[ExpectedCall]
    order: str = "strict"
    forbidden_tools: list[str] = field(default_factory=list)
    max_tool_calls: int | None = None
    allow_tool_errors: bool = False

    def __post_init__(self) -> None:
        if self.order not in ORDER_MODES:
            raise ValueError(f"order must be one of {ORDER_MODES}, got {self.order!r}")

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> GoldenTrajectory:
        return cls(
            calls=[ExpectedCall.from_dict(c) for c in d.get("calls", [])],
            order=d.get("order", "strict"),
            forbidden_tools=list(d.get("forbidden_tools", [])),
            max_tool_calls=d.get("max_tool_calls"),
            allow_tool_errors=bool(d.get("allow_tool_errors", False)),
        )


def match_value(expected: Any, actual: Any) -> bool:
    """Match one argument value against a literal or a ``$matcher`` dict."""
    if isinstance(expected, dict) and len(expected) >= 1 and next(iter(expected)).startswith("$"):
        if "$any" in expected:
            return True
        if "$approx" in expected:
            if isinstance(actual, bool) or not isinstance(actual, int | float):
                return False
            return math.isclose(actual, expected["$approx"], abs_tol=expected.get("tol", 1e-9))
        if "$regex" in expected:
            return re.fullmatch(expected["$regex"], str(actual)) is not None
        if "$one_of" in expected:
            return actual in expected["$one_of"]
        raise ValueError(f"unknown matcher {expected!r}")
    if isinstance(expected, bool) or isinstance(actual, bool):
        return expected is actual
    if isinstance(expected, int | float) and isinstance(actual, int | float):
        return math.isclose(expected, actual, abs_tol=1e-9)
    return bool(expected == actual)


def match_args(expected: ExpectedCall, call: ToolCall) -> list[str]:
    """Return a list of human-readable mismatches (empty means match)."""
    problems = []
    for key, exp in expected.args.items():
        absent = isinstance(exp, dict) and exp.get("$absent") is True
        if absent:
            if key in call.args:
                problems.append(f"{key}: expected absent, got {call.args[key]!r}")
            continue
        if key not in call.args:
            problems.append(f"{key}: missing")
        elif not match_value(exp, call.args[key]):
            problems.append(f"{key}: expected {_show(exp)}, got {call.args[key]!r}")
    if expected.exact_args:
        extra = sorted(set(call.args) - set(expected.args))
        if extra:
            problems.append(f"unexpected args {extra}")
    return problems


def _show(exp: Any) -> str:
    if isinstance(exp, dict) and "$approx" in exp:
        return f"{exp['$approx']} ± {exp.get('tol', 0)}"
    return repr(exp)


def _align(golden: GoldenTrajectory, calls: list[ToolCall]) -> list[ToolCall | None]:
    """Pair each expected call with an actual call (or None) according to the order mode.

    Pairing is by tool name; arguments are judged afterwards so a wrong argument reports as an
    argument failure, not as a missing call.
    """
    if golden.order == "strict":
        return [calls[i] if i < len(calls) else None for i in range(len(golden.calls))]
    paired: list[ToolCall | None] = []
    if golden.order == "in_order":
        pos = 0
        for exp in golden.calls:
            found = None
            for j in range(pos, len(calls)):
                if calls[j].name == exp.tool:
                    found, pos = calls[j], j + 1
                    break
            paired.append(found)
        return paired
    used: set[int] = set()
    for exp in golden.calls:  # any_order: prefer a call whose args also match
        candidates = [j for j, c in enumerate(calls) if j not in used and c.name == exp.tool]
        best = next((j for j in candidates if not match_args(exp, calls[j])), None)
        if best is None and candidates:
            best = candidates[0]
        if best is not None:
            used.add(best)
        paired.append(calls[best] if best is not None else None)
    return paired


def check_trajectory(trajectory: Trajectory, golden: GoldenTrajectory) -> list[CheckResult]:
    calls = trajectory.tool_calls()
    actual_names = [c.name for c in calls]
    expected_names = [c.tool for c in golden.calls]
    results: list[CheckResult] = []

    paired = _align(golden, calls)
    seq_ok = all(
        p is not None and p.name == e.tool for p, e in zip(paired, golden.calls, strict=True)
    )
    if golden.order == "strict":
        seq_ok = seq_ok and len(calls) == len(golden.calls)
    results.append(
        CheckResult(
            "tool_sequence",
            seq_ok,
            "" if seq_ok else f"expected {expected_names} ({golden.order}), got {actual_names}",
        )
    )

    for i, (exp, call) in enumerate(zip(golden.calls, paired, strict=True)):
        if call is None or call.name != exp.tool:
            continue  # already reported by tool_sequence
        problems = match_args(exp, call)
        results.append(CheckResult(f"args[{i}] {exp.tool}", not problems, "; ".join(problems)))

    if golden.forbidden_tools:
        bad = [n for n in actual_names if n in golden.forbidden_tools]
        results.append(CheckResult("forbidden_tools", not bad, f"called {bad}" if bad else ""))
    if golden.max_tool_calls is not None:
        ok = len(calls) <= golden.max_tool_calls
        results.append(
            CheckResult(
                "tool_budget",
                ok,
                "" if ok else f"{len(calls)} calls > budget {golden.max_tool_calls}",
            )
        )
    if not golden.allow_tool_errors:
        errors = [c.name for c in calls if not c.ok]
        results.append(
            CheckResult("tool_errors", not errors, f"errored: {errors}" if errors else "")
        )
    return results
