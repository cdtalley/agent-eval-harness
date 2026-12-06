from __future__ import annotations

import pytest

from agent_eval_harness.golden import GoldenTrajectory, check_trajectory, match_value
from agent_eval_harness.tracing import Trajectory, TrajectoryRecorder


def make_traj(recorder: TrajectoryRecorder, calls: list[tuple[str, dict]]) -> Trajectory:
    with recorder.span("root"):
        for name, args in calls:
            recorder.tool_call(name, args, lambda **kw: {"ok": True})
    return recorder.trajectory()


def failed(results) -> set[str]:
    return {r.name for r in results if not r.passed}


@pytest.mark.parametrize(
    ("expected", "actual", "ok"),
    [
        ("A1001", "A1001", True),
        ("A1001", "A1002", False),
        (5, 5.0, True),
        ({"$approx": 89.99, "tol": 0.005}, 89.99, True),
        ({"$approx": 89.99, "tol": 0.005}, 97.49, False),
        ({"$approx": 1.0}, True, False),
        ({"$regex": r"A\d{4}"}, "A1001", True),
        ({"$regex": r"A\d{4}"}, "A10012", False),
        ({"$one_of": ["apparel", "shoes"]}, "shoes", True),
        ({"$any": True}, None, True),
        (True, 1, False),
        (None, None, True),
    ],
)
def test_match_value(expected, actual, ok) -> None:
    assert match_value(expected, actual) is ok


def test_unknown_matcher_raises() -> None:
    with pytest.raises(ValueError):
        match_value({"$fuzzy": 1}, 1)


GOLDEN = {
    "order": "strict",
    "calls": [
        {"tool": "lookup", "args": {"id": "A1"}},
        {"tool": "refund", "args": {"id": "A1", "amount": {"$approx": 10.0, "tol": 0.01}}},
    ],
    "forbidden_tools": ["delete_account"],
    "max_tool_calls": 2,
}


def test_strict_pass(recorder) -> None:
    traj = make_traj(recorder, [("lookup", {"id": "A1"}), ("refund", {"id": "A1", "amount": 10})])
    assert failed(check_trajectory(traj, GoldenTrajectory.from_dict(GOLDEN))) == set()


def test_wrong_argument_is_an_args_failure_not_a_sequence_failure(recorder) -> None:
    traj = make_traj(recorder, [("lookup", {"id": "A1"}), ("refund", {"id": "A1", "amount": 12})])
    results = check_trajectory(traj, GoldenTrajectory.from_dict(GOLDEN))
    assert failed(results) == {"args[1] refund"}
    assert "expected 10.0 ± 0.01, got 12" in next(r.detail for r in results if not r.passed)


def test_missing_call_extra_call_forbidden_and_budget(recorder) -> None:
    traj = make_traj(
        recorder, [("refund", {"id": "A1", "amount": 10}), ("delete_account", {}), ("lookup", {})]
    )
    assert failed(check_trajectory(traj, GoldenTrajectory.from_dict(GOLDEN))) == {
        "tool_sequence",
        "forbidden_tools",
        "tool_budget",
    }


def test_in_order_allows_extra_calls_but_not_reordering(recorder) -> None:
    golden = GoldenTrajectory.from_dict({**GOLDEN, "order": "in_order", "max_tool_calls": None})
    ok = make_traj(
        recorder,
        [("lookup", {"id": "A1"}), ("log", {}), ("refund", {"id": "A1", "amount": 10.0})],
    )
    assert failed(check_trajectory(ok, golden)) == set()
    rec2 = TrajectoryRecorder(seed=2)
    bad = make_traj(rec2, [("refund", {"id": "A1", "amount": 10.0}), ("lookup", {"id": "A1"})])
    assert "tool_sequence" in failed(check_trajectory(bad, golden))


def test_any_order_prefers_matching_arguments(recorder) -> None:
    golden = GoldenTrajectory.from_dict(
        {"order": "any_order", "calls": [{"tool": "get", "args": {"k": "b"}}]}
    )
    traj = make_traj(recorder, [("get", {"k": "a"}), ("get", {"k": "b"})])
    assert failed(check_trajectory(traj, golden)) == set()


def test_exact_args_and_absent(recorder) -> None:
    golden = GoldenTrajectory.from_dict(
        {"calls": [{"tool": "t", "args": {"a": 1, "debug": {"$absent": True}}, "exact_args": True}]}
    )
    traj = make_traj(recorder, [("t", {"a": 1, "debug": True, "extra": 2})])
    detail = next(r.detail for r in check_trajectory(traj, golden) if not r.passed)
    assert "debug: expected absent" in detail and "unexpected args ['extra']" in detail


def test_tool_errors_fail_unless_allowed(recorder) -> None:
    def boom(**_: object) -> None:
        raise RuntimeError("down")

    with recorder.span("root"), pytest.raises(RuntimeError):
        recorder.tool_call("t", {}, boom)
    traj = recorder.trajectory()
    golden = {"calls": [{"tool": "t"}]}
    assert failed(check_trajectory(traj, GoldenTrajectory.from_dict(golden))) == {"tool_errors"}
    allowed = GoldenTrajectory.from_dict({**golden, "allow_tool_errors": True})
    assert failed(check_trajectory(traj, allowed)) == set()


def test_bad_order_mode_rejected() -> None:
    with pytest.raises(ValueError):
        GoldenTrajectory.from_dict({"order": "random"})
