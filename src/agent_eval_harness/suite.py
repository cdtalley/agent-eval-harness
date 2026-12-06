"""Run a suite of cases through an agent, check each trajectory and reply, and compare the
result with a stored baseline to decide whether the change is a regression."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any, Protocol

from agent_eval_harness import __version__
from agent_eval_harness.golden import CheckResult, GoldenTrajectory, check_trajectory
from agent_eval_harness.judge import LLMJudge, Reference
from agent_eval_harness.tracing import Trajectory, TrajectoryRecorder


class Agent(Protocol):
    name: str

    def run(self, ticket: str, recorder: TrajectoryRecorder) -> str: ...


@dataclass
class Case:
    case_id: str
    input: str
    golden: GoldenTrajectory
    reference: Reference | None = None
    tags: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Case:
        ref = d.get("reference")
        return cls(
            d["id"],
            d["input"],
            GoldenTrajectory.from_dict(d.get("golden", {})),
            Reference.from_dict(ref) if ref else None,
            list(d.get("tags", [])),
        )


@dataclass
class Suite:
    name: str
    cases: list[Case]

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Suite:
        ids = [c["id"] for c in d["cases"]]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate case ids in suite")
        return cls(d["name"], [Case.from_dict(c) for c in d["cases"]])


def load_suite(path: str | Path | None = None) -> Suite:
    """Load a suite JSON file, or the bundled ``support`` suite when ``path`` is None."""
    if path is None or str(path) == "support":
        text = resources.files("agent_eval_harness").joinpath("data/support_suite.json").read_text()
    else:
        text = Path(path).read_text()
    return Suite.from_dict(json.loads(text))


@dataclass
class CaseResult:
    case_id: str
    passed: bool
    checks: list[CheckResult]
    judge: dict[str, Any] | None
    tool_calls: list[str]
    llm_calls: int
    latency_ms: float
    trace_id: str
    output: str

    @property
    def failed_sources(self) -> set[str]:
        return {c.source for c in self.checks if not c.passed}

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "passed": self.passed,
            "checks": [c.to_dict() for c in self.checks],
            "judge": self.judge,
            "tool_calls": self.tool_calls,
            "llm_calls": self.llm_calls,
            "latency_ms": round(self.latency_ms, 3),
            "trace_id": self.trace_id,
            "output": self.output,
        }


@dataclass
class SuiteResult:
    suite: str
    agent: str
    judge_backend: str
    judge_threshold: int
    cases: list[CaseResult]
    wall_ms: float

    @property
    def passed(self) -> int:
        return sum(c.passed for c in self.cases)

    @property
    def pass_rate(self) -> float:
        return self.passed / len(self.cases) if self.cases else 0.0

    def to_dict(self) -> dict[str, Any]:
        scores = [c.judge["score"] for c in self.cases if c.judge and c.judge["score"] is not None]
        return {
            "harness_version": __version__,
            "suite": self.suite,
            "agent": self.agent,
            "judge_backend": self.judge_backend,
            "judge_threshold": self.judge_threshold,
            "n_cases": len(self.cases),
            "passed": self.passed,
            "pass_rate": round(self.pass_rate, 4),
            "mean_judge_score": round(sum(scores) / len(scores), 3) if scores else None,
            "wall_ms": round(self.wall_ms, 3),
            "cases": [c.to_dict() for c in self.cases],
        }


def run_case(
    case: Case,
    agent: Agent,
    judge: LLMJudge | None,
    recorder_factory: Callable[[], TrajectoryRecorder],
) -> tuple[CaseResult, Trajectory]:
    recorder = recorder_factory()
    t0 = time.perf_counter()
    try:
        output = agent.run(case.input, recorder)
        crash = ""
    except Exception as exc:
        output, crash = "", f"{type(exc).__name__}: {exc}"
    latency = (time.perf_counter() - t0) * 1000
    traj = recorder.trajectory()

    checks: list[CheckResult] = []
    if crash:
        checks.append(CheckResult("agent_crash", False, crash))
    checks.extend(check_trajectory(traj, case.golden))
    judge_dict = None
    if judge is not None and case.reference is not None:
        jr = judge.score(case.input, case.reference, output)
        judge_dict = jr.to_dict()
        detail = jr.error or f"score {jr.score} (threshold {judge.threshold}); " + "; ".join(
            jr.reasons
        )
        checks.append(CheckResult("judge", jr.passed, detail, source="judge"))

    result = CaseResult(
        case.case_id,
        all(c.passed for c in checks),
        checks,
        judge_dict,
        [c.name for c in traj.tool_calls()],
        traj.llm_calls(),
        latency,
        traj.trace_id,
        output,
    )
    return result, traj


def run_suite(
    suite: Suite,
    agent: Agent,
    judge: LLMJudge | None = None,
    trace_dir: Path | None = None,
    recorder_factory: Callable[[], TrajectoryRecorder] | None = None,
) -> SuiteResult:
    factory = recorder_factory or (lambda: TrajectoryRecorder(service_name=agent.name))
    t0 = time.perf_counter()
    results = []
    for case in suite.cases:
        res, traj = run_case(case, agent, judge, factory)
        results.append(res)
        if trace_dir is not None:
            traj.save(Path(trace_dir) / f"{case.case_id}.otlp.json", otlp=True)
    return SuiteResult(
        suite.name,
        agent.name,
        judge.backend.name if judge else "none",
        judge.threshold if judge else 0,
        results,
        (time.perf_counter() - t0) * 1000,
    )


@dataclass
class Comparison:
    regressions: list[str]  # passed in baseline, failing now
    fixed: list[str]
    still_failing: list[str]
    new_cases: list[str]
    missing_cases: list[str]
    baseline_pass_rate: float | None
    current_pass_rate: float

    @property
    def is_regression(self) -> bool:
        return bool(self.regressions or self.missing_cases)

    def to_dict(self) -> dict[str, Any]:
        return {
            "regressions": self.regressions,
            "fixed": self.fixed,
            "still_failing": self.still_failing,
            "new_cases": self.new_cases,
            "missing_cases": self.missing_cases,
            "baseline_pass_rate": self.baseline_pass_rate,
            "current_pass_rate": round(self.current_pass_rate, 4),
            "is_regression": self.is_regression,
        }


def compare(current: SuiteResult, baseline: dict[str, Any] | None) -> Comparison:
    """Compare against a baseline ``SuiteResult.to_dict()``.

    With no baseline every failing case counts as a regression, so a fresh suite must be green.
    New cases that fail also count: adding a test that fails should block the merge.
    """
    now = {c.case_id: c.passed for c in current.cases}
    if baseline is None:
        failing = [k for k, ok in now.items() if not ok]
        return Comparison(failing, [], [], [], [], None, current.pass_rate)
    before = {c["case_id"]: bool(c["passed"]) for c in baseline["cases"]}
    regressions = [k for k, ok in now.items() if k in before and before[k] and not ok]
    new_failing = [k for k, ok in now.items() if k not in before and not ok]
    return Comparison(
        regressions=regressions + new_failing,
        fixed=[k for k, ok in now.items() if k in before and not before[k] and ok],
        still_failing=[k for k, ok in now.items() if k in before and not before[k] and not ok],
        new_cases=[k for k in now if k not in before],
        missing_cases=[k for k in before if k not in now],
        baseline_pass_rate=float(baseline["pass_rate"]),
        current_pass_rate=current.pass_rate,
    )
