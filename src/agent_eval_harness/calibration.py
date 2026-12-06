"""Calibrate the judge against labeled examples before trusting it as a gate.

An LLM judge is a model, and a model needs a validation set. ``calibrate`` scores every labeled
reply once, then:

1. picks the pass threshold (score >= t) that maximizes Cohen's kappa on a calibration split,
2. reports agreement, kappa and the confusion matrix on the held-out split at that threshold.

Kappa corrects raw agreement for chance: a judge that passes everything on a set that is 80%
"pass" has 80% agreement and kappa 0. A common reading is 0.41-0.60 moderate, 0.61-0.80
substantial, above 0.80 almost perfect (Landis & Koch, 1977).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from agent_eval_harness.judge import LLMJudge, Reference


@dataclass
class LabeledExample:
    example_id: str
    question: str
    reference: Reference
    response: str
    label: bool  # True = acceptable reply


@dataclass
class Agreement:
    n: int
    accuracy: float
    kappa: float
    tp: int
    fp: int
    fn: int
    tn: int

    def to_dict(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in ("n", "accuracy", "kappa", "tp", "fp", "fn", "tn")}


def cohen_kappa(human: list[bool], judge: list[bool]) -> float:
    if len(human) != len(judge) or not human:
        raise ValueError("need two equal-length, non-empty label lists")
    n = len(human)
    po = sum(h == j for h, j in zip(human, judge, strict=True)) / n
    ph, pj = sum(human) / n, sum(judge) / n
    pe = ph * pj + (1 - ph) * (1 - pj)
    if pe == 1.0:
        return 1.0 if po == 1.0 else 0.0
    return (po - pe) / (1 - pe)


def agreement(human: list[bool], judge: list[bool]) -> Agreement:
    pairs = list(zip(human, judge, strict=True))
    return Agreement(
        n=len(pairs),
        accuracy=sum(h == j for h, j in pairs) / len(pairs),
        kappa=cohen_kappa(human, judge),
        tp=sum(h and j for h, j in pairs),
        fp=sum((not h) and j for h, j in pairs),
        fn=sum(h and not j for h, j in pairs),
        tn=sum((not h) and (not j) for h, j in pairs),
    )


def load_labels(path: Path | None = None) -> list[LabeledExample]:
    """Load labeled examples. With no path, loads the bundled synthetic set."""
    if path is None:
        text = resources.files("agent_eval_harness").joinpath("data/judge_labels.json").read_text()
    else:
        text = Path(path).read_text()
    data = json.loads(text)
    scenarios = data["scenarios"]
    out = []
    for item in data["examples"]:
        sc = scenarios[item["scenario"]]
        out.append(
            LabeledExample(
                item["id"],
                sc["question"],
                Reference.from_dict(sc["reference"]),
                item["response"],
                item["label"] == "pass",
            )
        )
    return out


@dataclass
class CalibrationReport:
    backend: str
    threshold: int
    calibration: Agreement
    held_out: Agreement
    overall: Agreement
    per_threshold_kappa: dict[int, float]
    disagreements: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "backend": self.backend,
            "threshold": self.threshold,
            "calibration_split": self.calibration.to_dict(),
            "held_out_split": self.held_out.to_dict(),
            "overall": self.overall.to_dict(),
            "per_threshold_kappa": {
                str(k): round(v, 4) for k, v in self.per_threshold_kappa.items()
            },
            "disagreements": self.disagreements,
        }


def calibrate(judge: LLMJudge, examples: list[LabeledExample]) -> CalibrationReport:
    """Choose the threshold on even-indexed examples, report on odd-indexed ones."""
    if len(examples) < 4:
        raise ValueError("need at least 4 labeled examples")
    scored = []
    for ex in examples:
        res = judge.score(ex.question, ex.reference, ex.response)
        scored.append((ex, res.score if res.score is not None else 0, res.reasons))
    cal = scored[0::2]
    held = scored[1::2]

    def kappa_at(rows: list[tuple[LabeledExample, int, list[str]]], t: int) -> float:
        return cohen_kappa([r[0].label for r in rows], [r[1] >= t for r in rows])

    per_t = {t: kappa_at(cal, t) for t in range(2, 6)}
    best = max(per_t, key=lambda t: (per_t[t], -abs(t - 4)))  # ties: prefer the rubric's 4

    def agree(rows: list[tuple[LabeledExample, int, list[str]]]) -> Agreement:
        return agreement([r[0].label for r in rows], [r[1] >= best for r in rows])

    disagreements = [
        {
            "id": ex.example_id,
            "human": "pass" if ex.label else "fail",
            "judge_score": s,
            "judge_reasons": reasons,
            "response": ex.response,
        }
        for ex, s, reasons in scored
        if ex.label != (s >= best)
    ]
    judge.threshold = best
    return CalibrationReport(
        judge.backend.name, best, agree(cal), agree(held), agree(scored), per_t, disagreements
    )
