"""OpenTelemetry-style trajectory recorder.

Every agent run is recorded as one trace: a root ``invoke_agent`` span, one ``chat`` span per
model (planner) call and one ``execute_tool`` span per tool call. Attribute names follow the
OpenTelemetry GenAI semantic conventions (``gen_ai.operation.name``, ``gen_ai.tool.name``,
``gen_ai.tool.call.arguments`` ...), so a trace can be exported as OTLP JSON and loaded into
any OTel-compatible backend (Jaeger, Tempo, Honeycomb, Phoenix).

The recorder is dependency-free on purpose: the harness runs in CI without a collector, and the
same spans are what the golden-trajectory checks read.
"""

from __future__ import annotations

import json
import random
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

TOOL_NAME = "gen_ai.tool.name"
TOOL_ARGS = "gen_ai.tool.call.arguments"
TOOL_RESULT = "gen_ai.tool.call.result"
OPERATION = "gen_ai.operation.name"
AGENT_INPUT = "agent.input"
AGENT_OUTPUT = "agent.output"


@dataclass
class SpanEvent:
    name: str
    time_ns: int
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass
class Span:
    name: str
    trace_id: str
    span_id: str
    parent_span_id: str | None
    start_ns: int
    end_ns: int = 0
    kind: str = "INTERNAL"
    attributes: dict[str, Any] = field(default_factory=dict)
    status: str = "UNSET"
    status_message: str = ""
    events: list[SpanEvent] = field(default_factory=list)

    @property
    def duration_ms(self) -> float:
        return max(0, self.end_ns - self.start_ns) / 1e6

    def set_attribute(self, key: str, value: Any) -> None:
        self.attributes[key] = value

    def add_event(self, name: str, time_ns: int, **attributes: Any) -> None:
        self.events.append(SpanEvent(name, time_ns, attributes))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Span:
        events = [SpanEvent(**e) for e in d.get("events", [])]
        return cls(**{**d, "events": events})


@dataclass
class ToolCall:
    """A tool call as read back from an ``execute_tool`` span."""

    name: str
    args: dict[str, Any]
    result: Any
    ok: bool
    span_id: str


@dataclass
class Trajectory:
    trace_id: str
    service_name: str
    spans: list[Span]

    @property
    def root(self) -> Span:
        for s in self.spans:
            if s.parent_span_id is None:
                return s
        raise ValueError("trajectory has no root span")

    @property
    def output(self) -> str:
        return str(self.root.attributes.get(AGENT_OUTPUT, ""))

    @property
    def duration_ms(self) -> float:
        return self.root.duration_ms

    def tool_calls(self) -> list[ToolCall]:
        calls = []
        for s in sorted(self.spans, key=lambda s: s.start_ns):
            if s.attributes.get(OPERATION) != "execute_tool":
                continue
            raw_result = s.attributes.get(TOOL_RESULT)
            calls.append(
                ToolCall(
                    name=str(s.attributes[TOOL_NAME]),
                    args=json.loads(s.attributes.get(TOOL_ARGS, "{}")),
                    result=json.loads(raw_result) if raw_result is not None else None,
                    ok=s.status != "ERROR",
                    span_id=s.span_id,
                )
            )
        return calls

    def llm_calls(self) -> int:
        return sum(1 for s in self.spans if s.attributes.get(OPERATION) == "chat")

    def to_dict(self) -> dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "service_name": self.service_name,
            "spans": [s.to_dict() for s in self.spans],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Trajectory:
        return cls(d["trace_id"], d["service_name"], [Span.from_dict(s) for s in d["spans"]])

    def to_otlp(self) -> dict[str, Any]:
        """Export as an OTLP/JSON ``ExportTraceServiceRequest`` body."""
        kinds = {"INTERNAL": 1, "SERVER": 2, "CLIENT": 3}
        status = {"UNSET": 0, "OK": 1, "ERROR": 2}
        spans = []
        for s in self.spans:
            span: dict[str, Any] = {
                "traceId": s.trace_id,
                "spanId": s.span_id,
                "name": s.name,
                "kind": kinds.get(s.kind, 1),
                "startTimeUnixNano": str(s.start_ns),
                "endTimeUnixNano": str(s.end_ns),
                "attributes": [_otlp_attr(k, v) for k, v in s.attributes.items()],
                "events": [
                    {
                        "name": e.name,
                        "timeUnixNano": str(e.time_ns),
                        "attributes": [_otlp_attr(k, v) for k, v in e.attributes.items()],
                    }
                    for e in s.events
                ],
                "status": {"code": status[s.status], "message": s.status_message},
            }
            if s.parent_span_id:
                span["parentSpanId"] = s.parent_span_id
            spans.append(span)
        return {
            "resourceSpans": [
                {
                    "resource": {"attributes": [_otlp_attr("service.name", self.service_name)]},
                    "scopeSpans": [{"scope": {"name": "agent_eval_harness"}, "spans": spans}],
                }
            ]
        }

    def save(self, path: Path, otlp: bool = False) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        body = self.to_otlp() if otlp else self.to_dict()
        path.write_text(json.dumps(body, indent=2) + "\n")

    @classmethod
    def load(cls, path: Path) -> Trajectory:
        return cls.from_dict(json.loads(path.read_text()))


def _otlp_attr(key: str, value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        v: dict[str, Any] = {"boolValue": value}
    elif isinstance(value, int):
        v = {"intValue": str(value)}
    elif isinstance(value, float):
        v = {"doubleValue": value}
    else:
        v = {"stringValue": value if isinstance(value, str) else json.dumps(value)}
    return {"key": key, "value": v}


class TrajectoryRecorder:
    """Records nested spans for one agent run.

    ``clock`` and ``seed`` make traces reproducible in tests; by default real wall-clock time
    and random IDs are used, as an OTel SDK would.
    """

    def __init__(
        self,
        service_name: str = "agent",
        clock: Callable[[], int] | None = None,
        seed: int | None = None,
    ) -> None:
        self.service_name = service_name
        self._clock = clock or time.time_ns
        self._rng = random.Random(seed) if seed is not None else random.SystemRandom()
        self.trace_id = self._hex(16)
        self._spans: list[Span] = []
        self._stack: list[Span] = []

    def _hex(self, n_bytes: int) -> str:
        return f"{self._rng.getrandbits(n_bytes * 8):0{n_bytes * 2}x}"

    @contextmanager
    def span(self, name: str, kind: str = "INTERNAL", **attributes: Any) -> Iterator[Span]:
        parent = self._stack[-1].span_id if self._stack else None
        s = Span(name, self.trace_id, self._hex(8), parent, self._clock(), kind=kind)
        s.attributes.update(attributes)
        self._spans.append(s)
        self._stack.append(s)
        try:
            yield s
        except Exception as exc:
            s.status, s.status_message = "ERROR", f"{type(exc).__name__}: {exc}"
            s.add_event("exception", self._clock(), **{"exception.type": type(exc).__name__})
            raise
        else:
            if s.status == "UNSET":
                s.status = "OK"
        finally:
            s.end_ns = self._clock()
            self._stack.pop()

    def tool_call(self, name: str, args: dict[str, Any], fn: Callable[..., Any]) -> Any:
        """Run ``fn(**args)`` inside an ``execute_tool`` span and record args and result."""
        with self.span(
            f"execute_tool {name}",
            kind="INTERNAL",
            **{OPERATION: "execute_tool", TOOL_NAME: name, TOOL_ARGS: json.dumps(args)},
        ) as s:
            result = fn(**args)
            s.set_attribute(TOOL_RESULT, json.dumps(result, default=str))
            return result

    def trajectory(self) -> Trajectory:
        if self._stack:
            raise RuntimeError("trajectory requested while spans are still open")
        return Trajectory(self.trace_id, self.service_name, list(self._spans))
