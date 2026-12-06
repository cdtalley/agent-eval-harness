"""Command line interface.

agent-eval run [--suite PATH] [--variant NAME | --agent module:factory] [--baseline FILE]
agent-eval calibrate [--labels FILE] [--min-kappa 0.6]
agent-eval demo --out docs
agent-eval variants

Exit codes: 0 = no regression, 1 = regression (or judge below --min-kappa), 2 = usage error.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from agent_eval_harness.calibration import calibrate, load_labels
from agent_eval_harness.demo_agent import VARIANTS, SupportAgent
from agent_eval_harness.judge import LLMJudge, make_backend
from agent_eval_harness.report import calibration_markdown, suite_markdown
from agent_eval_harness.suite import Agent, compare, load_suite, run_suite


def _add_judge_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--judge", choices=["mock", "ollama", "openai", "none"], default="mock")
    p.add_argument("--judge-model", default=None)
    p.add_argument("--judge-url", default=None, help="base URL for the ollama/openai backend")


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="agent-eval", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="run a suite; exit 1 on regression")
    run.add_argument("--suite", default=None, help="suite JSON (default: bundled support suite)")
    run.add_argument("--variant", default="baseline", help="demo agent variant")
    run.add_argument("--agent", default=None, help="your agent as module:factory")
    run.add_argument("--baseline", type=Path, default=None, help="baseline results JSON")
    run.add_argument("--threshold", type=int, default=4, help="judge pass threshold (1-5)")
    run.add_argument("--out", type=Path, default=None, help="write results JSON here")
    run.add_argument("--traces", type=Path, default=None, help="write OTLP traces here")
    run.add_argument("--report", type=Path, default=None, help="write a markdown report here")
    _add_judge_args(run)

    cal = sub.add_parser("calibrate", help="measure judge agreement with labeled replies")
    cal.add_argument("--labels", type=Path, default=None)
    cal.add_argument("--min-kappa", type=float, default=None)
    cal.add_argument("--out", type=Path, default=None)
    _add_judge_args(cal)

    demo = sub.add_parser("demo", help="baseline + simulated regressions + calibration")
    demo.add_argument("--out", type=Path, default=Path("docs"))

    sub.add_parser("variants", help="list demo agent variants")
    return p


def _load_agent(spec: str) -> Agent:
    module, _, attr = spec.partition(":")
    if not attr:
        raise ValueError("--agent must look like package.module:factory")
    if os.getcwd() not in sys.path:  # console scripts don't put the working dir on sys.path
        sys.path.insert(0, os.getcwd())
    factory = getattr(importlib.import_module(module), attr)
    return factory() if callable(factory) and not hasattr(factory, "run") else factory


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)

    if args.cmd == "variants":
        for v in VARIANTS.values():
            print(f"{v.name:22} {v.description}")
        return 0

    if args.cmd == "demo":
        from agent_eval_harness.demo import run_demo

        summary = run_demo(args.out)
        cal = summary["calibration"]["held_out_split"]
        print(f"baseline: {summary['baseline']['passed']}/{summary['n_cases']} cases pass")
        for name, v in summary["variants"].items():
            print(
                f"{name:22} {v['passed']}/{v['n_cases']} pass, "
                f"{len(v['regressions'])} regressions, gate exit {v['gate_exit_code']}"
            )
        print(f"judge held-out kappa: {cal['kappa']:.3f} (agreement {cal['accuracy']:.1%})")
        print(f"Artifacts written to {args.out}/")
        return 0

    judge = None
    if args.judge != "none":
        judge = LLMJudge(make_backend(args.judge, args.judge_model, args.judge_url))

    if args.cmd == "calibrate":
        assert judge is not None, "calibration needs a judge backend"
        report = calibrate(judge, load_labels(args.labels))
        print(calibration_markdown(report))
        if args.out:
            args.out.write_text(json.dumps(report.to_dict(), indent=2) + "\n")
        if args.min_kappa is not None and report.held_out.kappa < args.min_kappa:
            print(
                f"FAIL: held-out kappa {report.held_out.kappa:.3f} < {args.min_kappa}",
                file=sys.stderr,
            )
            return 1
        return 0

    try:
        suite = load_suite(args.suite)
        if args.agent:
            agent: Agent = _load_agent(args.agent)
        elif args.variant in VARIANTS:
            agent = SupportAgent(args.variant)
        else:
            parser.error(f"unknown variant {args.variant!r}; see `agent-eval variants`")
        baseline = json.loads(args.baseline.read_text()) if args.baseline else None
    except (OSError, ValueError, ImportError, AttributeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if judge is not None:
        judge.threshold = args.threshold

    result = run_suite(suite, agent, judge, trace_dir=args.traces)
    cmp = compare(result, baseline)
    report = suite_markdown(result, cmp)
    print(report)
    if args.out:
        args.out.write_text(
            json.dumps({**result.to_dict(), "comparison": cmp.to_dict()}, indent=2) + "\n"
        )
    if args.report:
        args.report.write_text(report)
    if cmp.is_regression:
        print(f"REGRESSION: {len(cmp.regressions)} case(s) newly failing", file=sys.stderr)
        return 1
    return 0
