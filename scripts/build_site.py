"""Build the static demo page for agent-eval-harness into site/.

Reads the committed output of `make demo` (docs/results.json). Standard library only,
so it runs in a plain Vercel build container with no install step.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from site_lib import (chart_card, code, flow, hbar, page, section, stats, table, write_site)  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
R = json.loads((ROOT / "docs/results.json").read_text())
V = R["variants"]
B = R["baseline"]
C = R["calibration"]
n = R["n_cases"]
assert R["data"] == "synthetic"

hero_stats = stats(
    [
        (f'{B["passed"]}/{n}', "baseline cases pass; the gate exits 0"),
        ("3 of 3", "simulated regressions fail the gate (exit 1)"),
        (f'{C["held_out_split"]["kappa"]:.2f}', "judge kappa on held-out replies (moderate), not the calibration split"),
        (f'{B["wall_ms"]:.0f} ms', "to run the whole suite, golden checks and judge, offline"),
    ]
)

arch = flow(
    nodes={
        "suite": ("Suite JSON", "tickets, golden trajectories", 0, 0),
        "agent": ("Agent under test", "demo agent or --agent module", 1, 0),
        "trace": ("Trace recorder", "OTel GenAI spans", 2, 0),
        "golden": ("Golden checks", "sequence, args, forbidden", 0, 1),
        "judge": ("Calibrated judge", "1-5 rubric, kappa-checked", 1, 1),
        "otlp": ("OTLP JSON traces", "Jaeger, Tempo, Phoenix", 2, 1),
        "cmp": ("Compare to baseline", "newly failing, fixed, missing", 0, 2),
        "gate": ("CI gate", "exit 1 blocks the merge", 1, 2),
    },
    edges=[
        ("suite", "agent", None),
        ("agent", "trace", None),
        ("trace", "golden", None),
        ("trace", "judge", None),
        ("trace", "otlp", None),
        ("golden", "cmp", None),
        ("cmp", "gate", None),
    ],
    mobile_order=["suite", "agent", "trace", "golden", "judge", "cmp", "gate"],
)

order = ["baseline", "skip_policy_check", "refund_with_shipping", "hallucinated_reply"]
bars = [("baseline", B["passed"], "#6d9bff")] + [
    (k, V[k]["passed"], "#e0707a") for k in order[1:]
]
bar_svg = hbar(bars, vmax=n, title="Cases passing out of 12, by variant", fmt="{:.0f}", unit=f"/{n}")

variant_rows = [
    [
        f"<code>{k}</code>",
        V[k]["description"],
        f'{V[k]["passed"]}/{V[k]["n_cases"]}',
        len(V[k]["regressions"]),
        len(V[k]["caught_by_golden_only"]),
        len(V[k]["caught_by_judge_only"]),
        len(V[k]["caught_by_both"]),
        V[k]["gate_exit_code"],
    ]
    for k in order[1:]
]
variants_tbl = table(
    ["Variant", "What changed", "Passing", "Newly failing", "Golden only", "Judge only", "Both", "Gate exit"],
    variant_rows,
    numeric=(2, 3, 4, 5, 6, 7),
)

cs, ho, ov = C["calibration_split"], C["held_out_split"], C["overall"]
cal_tbl = table(
    ["Split", "n", "Agreement", "Cohen's kappa", "TP", "FP", "FN", "TN"],
    [
        [f"Calibration (threshold score &gt;= {C['threshold']} chosen here)", cs["n"], f'{cs["accuracy"]:.1%}', f'{cs["kappa"]:.3f}', cs["tp"], cs["fp"], cs["fn"], cs["tn"]],
        ["<strong>Held-out</strong>", ho["n"], f'<strong>{ho["accuracy"]:.1%}</strong>', f'<strong>{ho["kappa"]:.3f}</strong>', ho["tp"], ho["fp"], ho["fn"], ho["tn"]],
        ["All", ov["n"], f'{ov["accuracy"]:.1%}', f'{ov["kappa"]:.3f}', ov["tp"], ov["fp"], ov["fn"], ov["tn"]],
    ],
    numeric=(1, 2, 3, 4, 5, 6, 7),
)

dis_rows = [
    [d["id"], d["human"], d["judge_score"], d["response"]] for d in C["disagreements"]
]
dis_tbl = table(["Reply", "Human label", "Judge score", "Text"], dis_rows, numeric=(2,))

body = ""
body += section(
    "what",
    "What it does",
    "<p>Teams ship agents that call real tools: refund APIs, CRMs, ticketing. A prompt edit, a vendor model deprecation or a cheaper model swap can break "
    "the agent's decisions without raising an error: it skips a policy check, refunds the wrong amount, or tells the customer something no tool returned.</p>"
    "<p>This harness records every run as an OpenTelemetry-style trace, checks the tool calls against golden trajectories (which tools, in what order, "
    "with which arguments), and grades the reply with an LLM-as-judge that has been calibrated against labeled examples. It compares the run with a stored "
    "baseline and exits non-zero on any regression, so it can sit in CI as a release gate.</p>",
)
body += section("arch", "Architecture", arch, "One run produces traces, golden-check results and judge scores. The gate compares them with the baseline.")
body += section(
    "results",
    "Results",
    hero_stats
    + chart_card("Cases passing by variant (out of 12)", bar_svg, "The baseline passes all 12. Each simulated prompt or model change fails the gate.")
    + "<h3>Which check caught what</h3>"
    + variants_tbl
    + "<p>Neither check alone is enough. Golden checks miss every hallucinated reply because the tool calls are correct. The judge misses eligible refunds "
    "that skipped the policy check, because the reply still reads fine.</p>"
    + "<h3>Judge calibration on 40 labeled replies</h3>"
    + cal_tbl
    + "<p>The held-out kappa of 0.50 is the honest number for the offline keyword judge, and the gap from the calibration split is the reason to hold data out. "
    "The five disagreements show where a keyword judge breaks: it is negation-blind, it misses paraphrases, and it can score a reply 5 when the numbers are right but the meaning is wrong.</p>"
    + dis_tbl
    + "<p>No kappa is published here for a real model; that number depends on the model and was not measured for this demo.</p>",
    "Tickets, orders, refund policy and labeled replies are all synthetic. The planner is a deterministic stand-in for an LLM and the judge is the offline mock backend.",
    synthetic=True,
)
body += section(
    "run",
    "Run it",
    code(
        "git clone https://github.com/cdtalley/agent-eval-harness.git\n"
        "cd agent-eval-harness\n"
        "python -m venv .venv && source .venv/bin/activate\n"
        'pip install -e ".[dev]"\n\n'
        "make demo        # baseline, three regressions, calibration -> docs/\n"
        "make gate        # run the suite against docs/baseline.json (exit 0)\n"
        "agent-eval run --variant skip_policy_check --baseline docs/baseline.json   # exit 1"
    )
    + "<p>Put your own agent under test with <code>--agent module:factory</code>. Any object with <code>name</code> and <code>run(ticket, recorder)</code> works. "
    "A real judge model is optional (<code>--judge ollama</code> or <code>--judge openai</code>); if the backend is unreachable, every judged case fails, so a broken judge can never approve a change.</p>",
)

html_text = page(
    repo="agent-eval-harness",
    title="agent-eval-harness: regression gate for tool-using LLM agents",
    tagline="A prompt edit or a model swap can't quietly break a production agent, because CI fails first.",
    lede="Regression tests and tracing for tool-using LLM agents: golden trajectories, a calibrated LLM-as-judge, and a baseline-diffing CI gate. Results below are from the repo's own run on synthetic data.",
    sections=body,
    desc="Regression tests and tracing for tool-using LLM agents. Golden trajectories, a calibrated judge and a baseline-diffing CI gate. Synthetic-data demo by Drake Talley.",
    kicker="agent-eval-harness / live demo",
)
write_site(ROOT / "site", html_text)
print("wrote site/index.html", len(html_text), "bytes")
