"""Markdown reports for suite runs, baseline comparisons and judge calibration."""

from __future__ import annotations

from agent_eval_harness.calibration import CalibrationReport
from agent_eval_harness.suite import Comparison, SuiteResult


def suite_markdown(result: SuiteResult, comparison: Comparison | None = None) -> str:
    lines = [
        f"## Suite `{result.suite}` on `{result.agent}`",
        "",
        f"- Passed **{result.passed}/{len(result.cases)}** cases "
        f"(judge: `{result.judge_backend}`, pass threshold {result.judge_threshold})",
    ]
    if comparison is not None:
        verdict = "REGRESSION" if comparison.is_regression else "no regression"
        lines.append(f"- Gate verdict vs baseline: **{verdict}**")
        if comparison.regressions:
            lines.append(f"- Newly failing: {', '.join(f'`{c}`' for c in comparison.regressions)}")
        if comparison.fixed:
            lines.append(f"- Fixed: {', '.join(f'`{c}`' for c in comparison.fixed)}")
    lines += [
        "",
        "| Case | Result | Tool calls | Judge | Failed checks |",
        "|---|---|---|---:|---|",
    ]
    for c in result.cases:
        failed = [f"{k.name}: {k.detail}" for k in c.checks if not k.passed]
        score = c.judge["score"] if c.judge else ""
        lines.append(
            f"| `{c.case_id}` | {'pass' if c.passed else '**FAIL**'} | "
            f"{' → '.join(c.tool_calls) or '(none)'} | {score} | "
            f"{'<br>'.join(_cell(f) for f in failed)} |"
        )
    return "\n".join(lines) + "\n"


def calibration_markdown(report: CalibrationReport) -> str:
    h = report.held_out
    lines = [
        f"## Judge calibration (`{report.backend}`)",
        "",
        f"- Threshold chosen on the calibration split: score >= **{report.threshold}**",
        f"- Held-out split: n={h.n}, agreement **{h.accuracy:.1%}**, Cohen's kappa "
        f"**{h.kappa:.3f}** (TP {h.tp}, FP {h.fp}, FN {h.fn}, TN {h.tn})",
        f"- All examples: n={report.overall.n}, agreement {report.overall.accuracy:.1%}, "
        f"kappa {report.overall.kappa:.3f}",
        "- Kappa by threshold (calibration split): "
        + ", ".join(f"{t}: {k:.3f}" for t, k in report.per_threshold_kappa.items()),
        "",
        "| Example | Label | Judge score | Judge reasons | Reply |",
        "|---|---|---:|---|---|",
    ]
    for d in report.disagreements:
        lines.append(
            f"| {d['id']} | {d['human']} | {d['judge_score']} | "
            f"{_cell('; '.join(d['judge_reasons']))} | {_cell(d['response'])} |"
        )
    return "\n".join(lines) + "\n"


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")
