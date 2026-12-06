from __future__ import annotations

import json

import pytest

from agent_eval_harness.calibration import agreement, calibrate, cohen_kappa, load_labels
from agent_eval_harness.judge import (
    LLMJudge,
    MockJudgeBackend,
    OllamaBackend,
    OpenAICompatibleBackend,
    Reference,
    build_prompt,
    parse_judgement,
)

REF = Reference(
    facts=["Refund R-A1001 issued for $89.99; arrives in 5-7 business days"],
    must_include=["89.99", "5-7 business days"],
    must_not_claim=["store credit"],
)
Q = "Refund order A1001 please."


def test_mock_judge_scores_grounded_reply_5() -> None:
    res = LLMJudge().score(Q, REF, "Refunded $89.99, arriving in 5-7 business days.")
    assert (res.score, res.passed, res.error) == (5, True, "")


@pytest.mark.parametrize(
    ("reply", "max_score"),
    [
        ("Refunded $89.99 plus a store credit, arriving in 5-7 business days.", 3),
        ("Refunded $97.49, arriving in 5-7 business days.", 4),  # unsupported number
        ("Refunded $89.99 within 24 hours.", 3),  # missing point + unsupported number
        ("", 1),
    ],
)
def test_mock_judge_penalizes_problems(reply: str, max_score: int) -> None:
    res = LLMJudge().score(Q, REF, reply)
    assert res.score is not None and res.score <= max_score


def test_mock_judge_is_deterministic() -> None:
    prompt = build_prompt(Q, REF, "Refunded $89.99.")
    assert MockJudgeBackend().complete(prompt) == MockJudgeBackend().complete(prompt)


def test_parse_judgement_tolerates_fences_and_rejects_bad_scores() -> None:
    assert parse_judgement('```json\n{"score": 4, "reasons": ["ok"]}\n```') == (4, ["ok"])
    with pytest.raises(ValueError):
        parse_judgement('{"score": 9}')
    with pytest.raises(ValueError):
        parse_judgement("no json here")


class _Broken:
    name = "broken"

    def complete(self, prompt: str) -> str:
        raise TimeoutError("judge timed out")


def test_backend_failure_never_passes() -> None:
    res = LLMJudge(_Broken()).score(Q, REF, "anything")
    assert res.passed is False and res.score is None and "TimeoutError" in res.error


def test_ollama_backend_uses_generate_api(monkeypatch) -> None:
    seen = {}

    def fake_post(self, url, body, headers):
        seen.update(url=url, body=body)
        return {"response": json.dumps({"score": 2, "reasons": ["wrong amount"]})}

    monkeypatch.setattr(OllamaBackend, "_post", fake_post)
    res = LLMJudge(OllamaBackend(model="llama3.2")).score(Q, REF, "Refunded $5.")
    assert res.score == 2 and not res.passed
    assert seen["url"].endswith("/api/generate") and seen["body"]["format"] == "json"


def test_openai_backend_requires_key_and_sends_bearer(monkeypatch) -> None:
    backend = OpenAICompatibleBackend(api_key_env="AEH_TEST_KEY")
    monkeypatch.delenv("AEH_TEST_KEY", raising=False)
    assert "AEH_TEST_KEY" in LLMJudge(backend).score(Q, REF, "x").error

    seen = {}

    def fake_post(self, url, body, headers):
        seen.update(url=url, headers=headers)
        return {"choices": [{"message": {"content": '{"score": 5, "reasons": []}'}}]}

    monkeypatch.setenv("AEH_TEST_KEY", "sk-test")
    monkeypatch.setattr(OpenAICompatibleBackend, "_post", fake_post)
    assert LLMJudge(backend).score(Q, REF, "x").score == 5
    assert seen["url"].endswith("/chat/completions")
    assert seen["headers"]["Authorization"] == "Bearer sk-test"


def test_cohen_kappa_known_values() -> None:
    h = [True, True, False, False]
    assert cohen_kappa(h, h) == 1.0
    assert cohen_kappa(h, [not x for x in h]) == -1.0
    assert cohen_kappa([True] * 8 + [False] * 2, [True] * 10) == 0.0  # always-pass judge
    a = agreement([True, False, True, False], [True, True, False, False])
    assert (a.tp, a.fp, a.fn, a.tn, a.accuracy) == (1, 1, 1, 1, 0.5)


def test_calibration_on_bundled_labels() -> None:
    examples = load_labels()
    assert len(examples) == 40
    judge = LLMJudge()
    report = calibrate(judge, examples)
    assert judge.threshold == report.threshold
    assert report.held_out.n + report.calibration.n == 40
    assert -1.0 <= report.held_out.kappa <= 1.0
    assert len(report.disagreements) == report.overall.fp + report.overall.fn
