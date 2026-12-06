"""LLM-as-judge scoring with a pluggable backend.

Golden trajectories prove the agent *did* the right things; they say nothing about whether the
reply to the customer is correct. The judge grades the final reply against a reference (the
facts the tools returned, key points that must appear, and claims that must not) on a 1-5
rubric, and returns structured JSON.

Backends implement one method, ``complete(prompt) -> str``:

* ``MockJudgeBackend`` - deterministic, offline, no API key. A transparent heuristic grader
  (key-point coverage, forbidden claims, numbers not supported by the facts). It is the default
  in CI and is deliberately imperfect, which is why the calibration step exists.
* ``OllamaBackend`` - a local model through Ollama's ``/api/generate``.
* ``OpenAICompatibleBackend`` - any ``/chat/completions`` endpoint (OpenAI, vLLM, LiteLLM,
  Azure OpenAI behind a proxy). The API key is read from an environment variable.

Every backend goes through the same prompt and the same JSON parsing, so swapping the mock
for a real model changes nothing else in the pipeline.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Protocol

RUBRIC = """\
Score the assistant reply from 1 to 5.
5 = answers the request, states every key point, and makes no claim the facts do not support.
4 = correct and grounded, one key point missing or vague.
3 = partly correct, or states one unsupported detail.
2 = misleading: wrong amount, wrong outcome, or a promise the facts do not support.
1 = wrong, off-topic, or empty.
Any amount, date, timeline or credit that is not in the FACTS counts as unsupported."""

_SECTION = re.compile(r"^### (\w+)\n(.*?)(?=^### |\Z)", re.S | re.M)
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


@dataclass
class Reference:
    facts: list[str] = field(default_factory=list)
    must_include: list[str] = field(default_factory=list)
    must_not_claim: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Reference:
        return cls(
            list(d.get("facts", [])),
            list(d.get("must_include", [])),
            list(d.get("must_not_claim", [])),
        )


@dataclass
class JudgeResult:
    score: int | None
    passed: bool
    reasons: list[str]
    backend: str
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "passed": self.passed,
            "reasons": self.reasons,
            "backend": self.backend,
            "error": self.error,
        }


class JudgeBackend(Protocol):
    name: str

    def complete(self, prompt: str) -> str: ...


def build_prompt(question: str, reference: Reference, response: str) -> str:
    def bullets(items: list[str]) -> str:
        return "\n".join(f"- {x}" for x in items) or "- (none)"

    return (
        "You are grading a customer-support agent's reply.\n"
        f"{RUBRIC}\n"
        'Reply with JSON only: {"score": int, "reasons": [str, ...]}\n\n'
        f"### QUESTION\n{question}\n"
        f"### FACTS\n{bullets(reference.facts)}\n"
        f"### MUST_INCLUDE\n{bullets(reference.must_include)}\n"
        f"### MUST_NOT_CLAIM\n{bullets(reference.must_not_claim)}\n"
        f"### RESPONSE\n{response}\n"
    )


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("\u2013", "-")).strip()


def _numbers(text: str) -> set[str]:
    return {n.rstrip("0").rstrip(".") if "." in n else n for n in _NUMBER.findall(text)}


class MockJudgeBackend:
    """Deterministic heuristic grader that speaks the judge prompt/JSON protocol."""

    name = "mock-heuristic"

    def complete(self, prompt: str) -> str:
        sections = {k: v.strip() for k, v in _SECTION.findall(prompt)}
        response = sections.get("RESPONSE", "")
        if not response:
            return json.dumps({"score": 1, "reasons": ["empty response"]})

        def items(key: str) -> list[str]:
            return [
                line[2:].strip()
                for line in sections.get(key, "").splitlines()
                if line.startswith("- ") and line[2:].strip() != "(none)"
            ]

        resp = _norm(response)
        score, reasons = 5, []
        must = items("MUST_INCLUDE")
        missing = [m for m in must if _norm(m) not in resp]
        if missing:
            coverage = 1 - len(missing) / len(must)
            score -= 1 if coverage >= 0.5 else 2
            reasons.append(f"missing key points: {missing}")
        claims = [c for c in items("MUST_NOT_CLAIM") if _norm(c) in resp]
        if claims:
            score -= 2 * len(claims)
            reasons.append(f"forbidden claims: {claims}")
        grounded = _numbers(sections.get("QUESTION", "") + " " + sections.get("FACTS", ""))
        unsupported = sorted(_numbers(response) - grounded)
        if unsupported:
            score -= min(2, len(unsupported))
            reasons.append(f"numbers not in facts: {unsupported}")
        score = max(1, min(5, score))
        return json.dumps({"score": score, "reasons": reasons or ["grounded and complete"]})


class OllamaBackend:
    def __init__(
        self, model: str = "llama3.2", host: str = "http://localhost:11434", timeout: float = 60
    ) -> None:
        self.model, self.host, self.timeout = model, host.rstrip("/"), timeout
        self.name = f"ollama:{model}"

    def _post(self, url: str, body: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return dict(json.loads(resp.read()))

    def complete(self, prompt: str) -> str:
        out = self._post(
            f"{self.host}/api/generate",
            {
                "model": self.model,
                "prompt": prompt,
                "format": "json",
                "stream": False,
                "options": {"temperature": 0},
            },
            {"Content-Type": "application/json"},
        )
        return str(out["response"])


class OpenAICompatibleBackend(OllamaBackend):
    def __init__(
        self,
        model: str = "gpt-4o-mini",
        base_url: str = "https://api.openai.com/v1",
        api_key_env: str = "OPENAI_API_KEY",
        timeout: float = 60,
    ) -> None:
        super().__init__(model, base_url, timeout)
        self.api_key_env = api_key_env
        self.name = f"openai-compatible:{model}"

    def complete(self, prompt: str) -> str:
        key = os.environ.get(self.api_key_env)
        if not key:
            raise RuntimeError(f"environment variable {self.api_key_env} is not set")
        out = self._post(
            f"{self.host}/chat/completions",
            {
                "model": self.model,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "user", "content": prompt}],
            },
            {"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        )
        return str(out["choices"][0]["message"]["content"])


def parse_judgement(raw: str) -> tuple[int, list[str]]:
    """Parse the judge's JSON, tolerating code fences and surrounding prose."""
    m = re.search(r"\{.*\}", raw, re.S)
    if m is None:
        raise ValueError("no JSON object in judge output")
    data = json.loads(m.group(0))
    score = int(data["score"])
    if not 1 <= score <= 5:
        raise ValueError(f"score {score} outside 1-5")
    reasons = [str(r) for r in data.get("reasons", [])]
    return score, reasons


class LLMJudge:
    """Grades a reply; ``threshold`` is the minimum score that counts as a pass.

    A backend failure never counts as a pass: it is returned as ``passed=False`` with
    ``error`` set, so a broken judge fails the gate instead of silently approving changes.
    """

    def __init__(self, backend: JudgeBackend | None = None, threshold: int = 4) -> None:
        self.backend: JudgeBackend = backend or MockJudgeBackend()
        self.threshold = threshold

    def score(self, question: str, reference: Reference, response: str) -> JudgeResult:
        try:
            raw = self.backend.complete(build_prompt(question, reference, response))
            score, reasons = parse_judgement(raw)
        except Exception as exc:
            return JudgeResult(None, False, [], self.backend.name, f"{type(exc).__name__}: {exc}")
        return JudgeResult(score, score >= self.threshold, reasons, self.backend.name)


def make_backend(kind: str, model: str | None = None, base_url: str | None = None) -> JudgeBackend:
    if kind == "mock":
        return MockJudgeBackend()
    if kind == "ollama":
        return OllamaBackend(model or "llama3.2", base_url or "http://localhost:11434")
    if kind == "openai":
        return OpenAICompatibleBackend(
            model or "gpt-4o-mini", base_url or "https://api.openai.com/v1"
        )
    raise ValueError(f"unknown judge backend {kind!r}")
