"""Build the static demo page for agent-eval-harness into site/.

Reads committed docs/*.json and the bundled synthetic suite. Standard library
only for Vercel. The interactive release story runs the demo agent, golden
checks and mock judge in the browser on synthetic data.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from site_lib import (  # noqa: E402
    chart_card,
    code,
    esc,
    flow,
    hbar,
    page,
    section,
    stats,
    table,
    write_site,
)

ROOT = Path(__file__).resolve().parent.parent
R = json.loads((ROOT / "docs/results.json").read_text())
BASE = json.loads((ROOT / "docs/baseline.json").read_text())
SAMPLE = json.loads((ROOT / "docs/sample_fail.json").read_text())
SUITE = json.loads((ROOT / "src/agent_eval_harness/data/support_suite.json").read_text())
V = R["variants"]
B = R["baseline"]
C = R["calibration"]
n = R["n_cases"]
assert R["data"] == "synthetic"
assert SAMPLE["passed"] is False
assert abs(C["held_out_split"]["kappa"] - 0.5) < 1e-9
assert len(SUITE["cases"]) == n

CASE_IDS = [c["case_id"] for c in BASE["cases"]]
assert len(CASE_IDS) == n
ORDER = ["baseline", "skip_policy_check", "refund_with_shipping", "hallucinated_reply"]

STORY = json.loads((ROOT / "docs/story_failures.json").read_text())
assert STORY["data"] == "synthetic"
assert STORY["variant"] == "skip_policy_check"
story_failures = STORY["failures"]
assert len(story_failures) == len(V["skip_policy_check"]["regressions"])

demo_data = {
    "threshold": C["threshold"],
    "cases": [
        {
            "id": c["id"],
            "input": c["input"],
            "golden": c["golden"],
            "reference": c.get("reference") or {},
        }
        for c in SUITE["cases"]
    ],
    "committed": {
        "baseline": {"passed": B["passed"]},
        "kappa": round(C["held_out_split"]["kappa"], 2),
        "variants": {
            k: {
                "passed": V[k]["passed"],
                "regressions": V[k]["regressions"],
                "gate_exit_code": V[k]["gate_exit_code"],
            }
            for k in ORDER[1:]
        },
    },
    "story": {
        "variant": STORY["variant"],
        "variant_description": STORY["variant_description"],
        "failures": story_failures,
    },
}

client_story = f"""
<div class="client-story" aria-label="Illustrative client story">
  <div class="cs-head">
    <h2>Client story</h2>
    <span class="pill">Illustrative scenario · not a named client</span>
  </div>
  <div class="cs-grid">
    <div class="cs-cell"><div class="t">1 · The situation</div>
    <p>A company with a customer-support agent that calls refund and order-status APIs wants every prompt or model change checked before it merges.</p></div>
    <div class="cs-cell"><div class="t">2 · What breaks</div>
    <p>A rewrite can skip the refund-policy lookup or invent a delivery promise. The tools still return 200s; customers and compliance see the damage first.</p></div>
    <div class="cs-cell"><div class="t">3 · What I built</div>
    <p>Drake Talley built a CI release gate: OTel-style trajectories, golden tool checks, an LLM-as-judge calibrated with Cohen’s κ, and a baseline diff that exits non-zero on regression.</p></div>
    <div class="cs-cell"><div class="t">4 · How you know it works</div>
    <p>Synthetic suite in this repo: baseline <strong>{B["passed"]}/{n}</strong> (exit 0); three simulated variants each exit 1; held-out judge–human Cohen’s κ <strong>{C["held_out_split"]["kappa"]:.2f}</strong> (mock-heuristic judge).</p></div>
  </div>
  <p class="roles"><strong>Roles this maps to:</strong> Forward Deployed Engineer, AI Engineer, ML Engineer, Data Scientist.</p>
</div>
"""

story = f"""
<div class="story" id="demo" aria-label="Interactive release story">
  <div class="story-top">
    <h2>Suite runner <span class="pill">Simulated · synthetic data</span></h2>
  </div>
  <div class="story-steps" role="list" aria-label="Evaluation stages">
    <div class="step" data-story-step="1" role="listitem">1 · Problem: untested change</div>
    <div class="step" data-story-step="2" role="listitem">2 · System: golden + judge gate</div>
    <div class="step" data-story-step="3" role="listitem">3 · Result: exit 1 blocks merge</div>
  </div>
  <div class="story-controls btn-row">
    <button type="button" class="btn p" id="run-demo">Run the demo</button>
    <button type="button" class="btn" id="story-reset">Reset</button>
  </div>
  <p id="story-status" role="status" aria-live="polite"></p>
  <div id="story-gate" class="story-gate idle" aria-live="polite"></div>
  <div id="story-metrics"></div>
  <div id="story-stage"></div>
  <div class="prod-line">
    <strong>Production mapping</strong>
    <p>Same pattern on a support agent with refund tools: a prompt that drops <code>check_refund_policy</code> fails golden sequence / forbidden-tool checks (and often the judge) before the change merges.</p>
  </div>
  <div id="story-fails" hidden></div>
</div>
"""

hero_extra = client_story + story

hero_stats = stats(
    [
        (
            f'{B["passed"]}/{n}',
            "baseline pass rate",
            "Cases where golden checks and judge both pass on the approved agent; gate exit 0.",
        ),
        (
            "3 of 3",
            "variant gate exits",
            "skip_policy_check, refund_with_shipping and hallucinated_reply each exit 1 vs baseline.",
        ),
        (
            f'{C["held_out_split"]["kappa"]:.2f}',
            "held-out Cohen’s κ",
            "Judge–human agreement on the odd-index split after choosing threshold ≥ 4 on the even-index split.",
        ),
        (
            f'{B["wall_ms"]:.0f} ms',
            "suite wall time",
            "Wall-clock for 12 cases + golden checks + mock-heuristic judge on this machine.",
        ),
    ],
    synthetic=False,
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

bars = [("baseline", B["passed"], "#6cc59a")] + [
    (k, V[k]["passed"], "#e0707a") for k in ORDER[1:]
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
    for k in ORDER[1:]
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
dis_tbl = table(
    ["Reply", "Human label", "Judge score", "Text"],
    [[d["id"], d["human"], d["judge_score"], d["response"]] for d in C["disagreements"]],
    numeric=(2,),
)

PLAIN = (
    "<p>Companies are giving AI assistants real jobs, such as issuing refunds. Those assistants change whenever someone "
    "edits their instructions or swaps in a cheaper AI model, and a change can quietly make one skip a safety check or "
    "tell a customer something untrue. This project replays a fixed set of 12 test customer requests after every change "
    "and compares the assistant with its last approved version. In this synthetic demo the unchanged assistant passed "
    "all 12 requests and all 3 simulated bad changes were stopped before release. A bad edit gets caught by an "
    "automatic test, not by an angry customer or a compliance review.</p>"
)

body = ""
body += section("plain", "In plain language", PLAIN)
body += section(
    "what",
    "How the gate works",
    "<p>Teams ship agents that call real tools: refund APIs, CRMs, ticketing. A prompt edit, a vendor model deprecation or a cheaper model swap can break "
    "the agent's decisions without raising an error: it skips a policy check, refunds the wrong amount, or tells the customer something no tool returned.</p>"
    "<p>This harness records every run as an OpenTelemetry-style trace, checks the tool calls against golden trajectories (which tools, in what order, "
    "with which arguments), and grades the reply with an LLM-as-judge that has been calibrated against labeled examples. It compares the run with a stored "
    "baseline and exits non-zero on any regression, so it can sit in CI as a release gate.</p>",
)
body += section("arch", "Architecture", arch, "One run produces traces, golden-check results and judge scores. The gate compares them with the baseline.")
body += section(
    "results",
    "Results (docs/results.json)",
    hero_stats
    + chart_card(
        "Pass count by agent variant (n=12)",
        bar_svg,
        "The baseline passes all 12. Each simulated prompt or model change fails the gate. Numbers from docs/results.json.",
    )
    + "<h3>Regression attribution (golden vs judge)</h3>"
    + variants_tbl
    + "<p>Neither check alone is enough. Golden checks miss every hallucinated reply because the tool calls are correct. The judge misses eligible refunds "
    "that skipped the policy check, because the reply still reads fine.</p>"
    + "<h3>Judge calibration (n=40 labeled replies)</h3>"
    + cal_tbl
    + "<p>The held-out kappa of 0.50 is the honest number for the offline keyword judge. "
    "Agreement with humans on held-out labels is how you decide whether the automatic grade is trustworthy enough to block a release.</p>"
    + dis_tbl
    + "<p>No kappa is published here for a real model; that number depends on the model and was not measured for this demo.</p>",
    "Tickets, orders, refund policy and labeled replies are all synthetic. The planner is a deterministic stand-in for an LLM and the judge is the offline mock backend.",
    synthetic=True,
)
body += section(
    "run",
    "CLI",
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
body += section(
    "build",
    "What I'd build for your team",
    "<ul class=\"build-list\">"
    "<li><strong>A CI gate on every prompt or model change</strong>"
    "<span>Wire this harness into your pipeline so a PR that drops a required policy check, refunds the wrong amount, "
    "or invents a delivery promise fails the build before merge. The gate diffs against a stored baseline, so known "
    "failures do not block unrelated work.</span></li>"
    "<li><strong>Golden trajectories for money-moving and policy tools</strong>"
    "<span>Encode the required tool order and arguments for refund, CRM or ticketing paths. Strict matching catches "
    "skipped checks; looser modes stay available when your agent has legitimate alternate paths.</span></li>"
    "<li><strong>A calibrated judge for the customer-facing reply</strong>"
    "<span>Grade replies against labeled examples and hold out a split for Cohen's kappa before the judge can block "
    "releases. The offline mock in this demo reports held-out kappa 0.50; swap in Ollama or an OpenAI-compatible "
    "backend with the same prompt and JSON contract.</span></li>"
    "<li><strong>OTLP traces you can open in Jaeger, Tempo or Phoenix</strong>"
    "<span>Every demo run already records invoke_agent / chat / execute_tool spans with GenAI attribute names, so "
    "debugging a failed case is inspecting the trajectory, not replaying a chat log by hand.</span></li>"
    "</ul>"
    "<p class=\"sub\" style=\"margin:12px 0 0\">Drake Talley uses this pattern on client agent work (LangGraph / "
    "LangChain specialist agents and a Google ADK field-data agent). No client code or data appears on this page.</p>"
    + '<div class="btns" style="margin-top:18px">'
    + '<a class="btn p" href="https://github.com/cdtalley/agent-eval-harness">View source on GitHub</a>'
    + '<a class="btn" href="https://www.draketalley.ai">More work: draketalley.ai</a>'
    + "</div>",
)

engine_js = (ROOT / "scripts/demo_engine.js").read_text(encoding="utf-8")
ui_js = (ROOT / "scripts/demo_ui.js").read_text(encoding="utf-8")
demo_json = json.dumps(demo_data, separators=(",", ":"))

html_text = page(
    repo="agent-eval-harness",
    title="Release gate for LLM agents with a human-calibrated judge",
    tagline="Release gate for LLM agents with a human-calibrated judge",
    lede="Baseline vs candidate on a fixed suite: golden trajectories, Cohen’s κ on held-out labels, exit 1 on regression. Synthetic support tickets; mock planner and mock-heuristic judge in-browser.",
    sections=body,
    desc="Regression gate for tool-using LLM agents: golden trajectories, calibrated LLM-as-judge (Cohen’s κ), baseline diff CI exit. Synthetic-suite demo by Drake Talley.",
    kicker="agent-eval-harness",
    hero_extra=hero_extra,
    hero_ctas=(
        '<button type="button" class="btn p" id="run-demo-hero">Run the demo</button>'
        '<a class="btn" href="https://github.com/cdtalley/agent-eval-harness">GitHub</a>'
        '<a class="btn" href="https://www.draketalley.ai">draketalley.ai</a>'
    ),
    body_end=(
        f'<script type="application/json" id="demo-data">{demo_json}</script>\n'
        f"<script>\n{engine_js}\n</script>\n"
        f"<script>\n{ui_js}\n</script>\n"
    ),
)
write_site(ROOT / "site", html_text)
print("wrote site/index.html", len(html_text), "bytes")
