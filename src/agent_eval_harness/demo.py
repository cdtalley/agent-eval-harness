"""End-to-end demo: baseline run, three simulated regressions, judge calibration.

Writes to ``out``: ``baseline.json`` (the CI gate's reference), ``results.json`` (all numbers
quoted in the README), ``report.md`` and one OTLP trace per case under ``traces/``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agent_eval_harness.calibration import calibrate, load_labels
from agent_eval_harness.demo_agent import VARIANTS, SupportAgent
from agent_eval_harness.judge import LLMJudge
from agent_eval_harness.report import calibration_markdown, suite_markdown
from agent_eval_harness.suite import compare, load_suite, run_suite


def run_demo(out: Path) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    suite = load_suite()

    judge = LLMJudge()
    cal = calibrate(judge, load_labels())  # sets judge.threshold from the calibration split

    baseline = run_suite(suite, SupportAgent("baseline"), judge, trace_dir=out / "traces")
    base_dict = baseline.to_dict()
    (out / "baseline.json").write_text(json.dumps(base_dict, indent=2) + "\n")

    sections = [suite_markdown(baseline, compare(baseline, None))]
    variants: dict[str, Any] = {}
    for name, variant in VARIANTS.items():
        if name == "baseline":
            continue
        res = run_suite(suite, SupportAgent(name), judge)
        cmp = compare(res, base_dict)
        golden_only = [c.case_id for c in res.cases if c.failed_sources == {"golden"}]
        judge_only = [c.case_id for c in res.cases if c.failed_sources == {"judge"}]
        both = [c.case_id for c in res.cases if c.failed_sources == {"golden", "judge"}]
        variants[name] = {
            "description": variant.description,
            "passed": res.passed,
            "n_cases": len(res.cases),
            "regressions": cmp.regressions,
            "caught_by_golden_only": golden_only,
            "caught_by_judge_only": judge_only,
            "caught_by_both": both,
            "gate_exit_code": 1 if cmp.is_regression else 0,
            "wall_ms": round(res.wall_ms, 3),
        }
        sections.append(
            f"### Variant `{name}`: {variant.description}\n\n" + suite_markdown(res, cmp)
        )

    summary = {
        "suite": suite.name,
        "n_cases": len(suite.cases),
        "data": "synthetic",
        "judge_backend": judge.backend.name,
        "calibration": cal.to_dict(),
        "baseline": {
            "passed": baseline.passed,
            "pass_rate": round(baseline.pass_rate, 4),
            "tool_calls": sum(len(c.tool_calls) for c in baseline.cases),
            "llm_calls": sum(c.llm_calls for c in baseline.cases),
            "wall_ms": round(baseline.wall_ms, 3),
        },
        "variants": variants,
    }
    (out / "results.json").write_text(json.dumps(summary, indent=2) + "\n")
    report = "# agent-eval-harness demo report (synthetic data)\n\n" + "\n".join(
        [calibration_markdown(cal), *sections]
    )
    (out / "report.md").write_text(report)
    return summary
