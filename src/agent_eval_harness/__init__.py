"""agent-eval-harness: regression tests and tracing for tool-using LLM agents."""

__version__ = "0.1.0"

from agent_eval_harness.golden import CheckResult, GoldenTrajectory, check_trajectory
from agent_eval_harness.judge import LLMJudge, MockJudgeBackend, Reference
from agent_eval_harness.suite import compare, load_suite, run_suite
from agent_eval_harness.tracing import Trajectory, TrajectoryRecorder

__all__ = [
    "CheckResult",
    "GoldenTrajectory",
    "LLMJudge",
    "MockJudgeBackend",
    "Reference",
    "Trajectory",
    "TrajectoryRecorder",
    "check_trajectory",
    "compare",
    "load_suite",
    "run_suite",
]
