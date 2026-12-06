from __future__ import annotations

import json

import pytest

from agent_eval_harness.cli import main
from agent_eval_harness.demo_agent import VARIANTS, SupportAgent
from agent_eval_harness.judge import LLMJudge
from agent_eval_harness.suite import Suite, compare, load_suite, run_suite


@pytest.fixture(scope="module")
def suite() -> Suite:
    return load_suite()


@pytest.fixture(scope="module")
def baseline(suite):
    return run_suite(suite, SupportAgent("baseline"), LLMJudge())


def test_baseline_agent_passes_every_case(baseline) -> None:
    assert baseline.passed == len(baseline.cases) == 12
    assert not compare(baseline, None).is_regression


@pytest.mark.parametrize("variant", [v for v in VARIANTS if v != "baseline"])
def test_every_simulated_regression_is_caught(suite, baseline, variant) -> None:
    res = run_suite(suite, SupportAgent(variant), LLMJudge())
    cmp = compare(res, baseline.to_dict())
    assert cmp.is_regression and cmp.regressions


def test_hallucination_is_invisible_to_golden_checks(suite) -> None:
    res = run_suite(suite, SupportAgent("hallucinated_reply"), LLMJudge())
    assert all("golden" not in c.failed_sources for c in res.cases)
    assert any("judge" in c.failed_sources for c in res.cases)


def test_skip_policy_refunds_a_non_refundable_gift_card(suite) -> None:
    res = run_suite(suite, SupportAgent("skip_policy_check"), None)
    gift = next(c for c in res.cases if c.case_id == "refund_nonrefundable_giftcard")
    assert gift.tool_calls == ["lookup_order", "issue_refund"]
    assert {k.name for k in gift.checks if not k.passed} >= {"tool_sequence", "forbidden_tools"}


def test_compare_tracks_fixed_new_and_missing(baseline) -> None:
    base = baseline.to_dict()
    base["cases"][0]["passed"] = False
    base["cases"].append({"case_id": "retired_case", "passed": True})
    del base["cases"][1]
    cmp = compare(baseline, base)
    assert cmp.fixed == [baseline.cases[0].case_id]
    assert cmp.new_cases == [baseline.cases[1].case_id]
    assert cmp.missing_cases == ["retired_case"] and cmp.is_regression


def test_cli_gate_exit_codes(tmp_path, capsys) -> None:
    base = tmp_path / "baseline.json"
    assert main(["run", "--out", str(base), "--traces", str(tmp_path / "tr")]) == 0
    assert len(list((tmp_path / "tr").glob("*.otlp.json"))) == 12
    assert main(["run", "--baseline", str(base)]) == 0
    assert main(["run", "--variant", "refund_with_shipping", "--baseline", str(base)]) == 1
    assert "REGRESSION" in capsys.readouterr().err
    assert main(["run", "--suite", str(tmp_path / "missing.json")]) == 2
    saved = json.loads(base.read_text())
    assert saved["passed"] == 12 and saved["comparison"]["is_regression"] is False


def test_cli_plugs_in_external_agent(tmp_path, monkeypatch) -> None:
    (tmp_path / "my_agent.py").write_text(
        "from agent_eval_harness.demo_agent import SupportAgent\n"
        "def build():\n    return SupportAgent('skip_policy_check')\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    assert main(["run", "--agent", "my_agent:build", "--judge", "none"]) == 1


def test_cli_calibrate_min_kappa_gate() -> None:
    assert main(["calibrate", "--min-kappa", "-1"]) == 0
    assert main(["calibrate", "--min-kappa", "1.01"]) == 1


def test_demo_writes_artifacts(tmp_path) -> None:
    assert main(["demo", "--out", str(tmp_path)]) == 0
    results = json.loads((tmp_path / "results.json").read_text())
    assert results["data"] == "synthetic"
    assert results["baseline"]["passed"] == 12
    assert all(v["gate_exit_code"] == 1 for v in results["variants"].values())
    assert (tmp_path / "report.md").read_text().startswith("# agent-eval-harness demo report")
    assert (tmp_path / "baseline.json").exists()
