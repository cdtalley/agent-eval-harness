from __future__ import annotations

import itertools

import pytest

from agent_eval_harness.tracing import TrajectoryRecorder


@pytest.fixture
def recorder() -> TrajectoryRecorder:
    ticks = itertools.count(1_000_000_000, 1_000_000)  # 1 ms per clock read
    return TrajectoryRecorder("test-agent", clock=lambda: next(ticks), seed=7)
