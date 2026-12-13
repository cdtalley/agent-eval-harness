"""Build the static demo page for agent-eval-harness into site/.

Reads the committed output of `make demo` (docs/results.json, docs/baseline.json,
docs/sample_fail.json). Standard library only, so it runs in a plain Vercel build
container with no install step.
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
V = R["variants"]
B = R["baseline"]
C = R["calibration"]
n = R["n_cases"]
assert R["data"] == "synthetic"
assert SAMPLE["passed"] is False
assert abs(C["held_out_split"]["kappa"] - 0.5) < 1e-9

CASE_IDS = [c["case_id"] for c in BASE["cases"]]
assert len(CASE_IDS) == n

ORDER = ["baseline", "skip_policy_check", "refund_with_shipping", "hallucinated_reply"]

# Client-side picker payload: every number comes from committed JSON.
picker = {
    "cases": CASE_IDS,
    "variants": {
        "baseline": {
            "description": "Current production prompt and model.",
            "passed": B["passed"],
            "n_cases": n,
            "regressions": [],
            "caught_by_golden_only": [],
            "caught_by_judge_only": [],
            "caught_by_both": [],
            "gate_exit_code": 0,
        },
        **{
            k: {
                "description": V[k]["description"],
                "passed": V[k]["passed"],
                "n_cases": V[k]["n_cases"],
                "regressions": V[k]["regressions"],
                "caught_by_golden_only": V[k]["caught_by_golden_only"],
                "caught_by_judge_only": V[k]["caught_by_judge_only"],
                "caught_by_both": V[k]["caught_by_both"],
                "gate_exit_code": V[k]["gate_exit_code"],
            }
            for k in ORDER[1:]
        },
    },
}

hero_stats = stats(
    [
        (f'{B["passed"]}/{n}', "baseline cases pass; the gate exits 0"),
        ("3 of 3", "simulated regressions fail the gate (exit 1)"),
        (f'{C["held_out_split"]["kappa"]:.2f}', "held-out kappa for the offline keyword judge (moderate)"),
        (f'{B["wall_ms"]:.0f} ms', "to run the whole suite, golden checks and judge, offline"),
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

bars = [("baseline", B["passed"], "#6d9bff")] + [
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

dis_rows = [
    [d["id"], d["human"], d["judge_score"], d["response"]] for d in C["disagreements"]
]
dis_tbl = table(["Reply", "Human label", "Judge score", "Text"], dis_rows, numeric=(2,))

# Expandable sample failing case from docs/sample_fail.json (fields taken from docs/report.md).
golden_lis = "".join(
    f"<li><code>{esc(g['name'])}</code>: {esc(g['detail'])}</li>" for g in SAMPLE["golden_checks"]
)
sample_trace = f"""
<details class="trace" id="sample-trace">
<summary>
<span>Sample failing case: <code>{esc(SAMPLE['case_id'])}</code>
<span class="badge bad">FAIL</span>
under <code>{esc(SAMPLE['variant'])}</code></span>
</summary>
<div class="trace-body">
<p class="sub" style="margin:12px 0 0">{esc(SAMPLE['why'])}</p>
<dl>
<dt>Variant</dt><dd><code>{esc(SAMPLE['variant'])}</code> — {esc(SAMPLE['variant_description'])}</dd>
<dt>Tool calls</dt><dd><code>{esc(' → '.join(SAMPLE['tool_calls']))}</code></dd>
<dt>Golden checks</dt><dd><ul>{golden_lis}</ul></dd>
<dt>Judge verdict</dt><dd>
<span class="badge bad">score {SAMPLE['judge']['score']} / threshold {SAMPLE['judge']['threshold']}</span>
<div style="margin-top:8px">{esc(SAMPLE['judge']['detail'])}</div>
</dd>
</dl>
<p class="sub" style="margin:12px 0 0">Source: committed <code>docs/report.md</code> / <code>docs/sample_fail.json</code>. No live API call.</p>
</div>
</details>
"""

picker_buttons = "".join(
    f'<button type="button" role="tab" data-variant="{esc(k)}" aria-pressed="{"true" if k == "baseline" else "false"}">{esc(k)}</button>'
    for k in ORDER
)
variant_picker = f"""
<div class="card" id="variant-picker">
<h3>Variant picker</h3>
<p class="sub" style="margin:0 0 8px">Swap the pass/fail rows from committed <code>docs/results.json</code>. No server and no API key.</p>
<div class="vpick" role="tablist" aria-label="Regression variant">{picker_buttons}</div>
<div class="gate" id="gate-status" aria-live="polite"></div>
<p class="sub" id="variant-desc" style="margin:0 0 8px"></p>
<div class="tbl-wrap">
<div class="tbl-hint" aria-hidden="true">Swipe sideways to see all columns</div>
<div class="tbl"><table>
<thead><tr>
<th>Case</th><th>Result</th><th>Caught by</th>
</tr></thead>
<tbody id="variant-rows"></tbody>
</table></div>
<div class="tbl-fade" aria-hidden="true"></div>
</div>
</div>
"""

picker_json = json.dumps(picker, separators=(",", ":"))
picker_js = r"""
<script>
(function () {
  var dataEl = document.getElementById("variant-data");
  if (!dataEl) return;
  var data = JSON.parse(dataEl.textContent);
  var rowsEl = document.getElementById("variant-rows");
  var gateEl = document.getElementById("gate-status");
  var descEl = document.getElementById("variant-desc");
  var buttons = document.querySelectorAll("#variant-picker .vpick button");

  function caughtBy(v, caseId) {
    if (v.caught_by_both.indexOf(caseId) !== -1) return "golden + judge";
    if (v.caught_by_golden_only.indexOf(caseId) !== -1) return "golden only";
    if (v.caught_by_judge_only.indexOf(caseId) !== -1) return "judge only";
    return "—";
  }

  function render(name) {
    var v = data.variants[name];
    if (!v) return;
    buttons.forEach(function (b) {
      b.setAttribute("aria-pressed", b.getAttribute("data-variant") === name ? "true" : "false");
    });
    descEl.textContent = v.description;
    var gatePass = v.gate_exit_code === 0;
    gateEl.innerHTML =
      "<span>Passing: <strong>" + v.passed + "/" + v.n_cases + "</strong></span>" +
      "<span>Newly failing: <strong>" + v.regressions.length + "</strong></span>" +
      "<span>CI gate: <span class=\"badge " + (gatePass ? "ok" : "bad") + "\">exit " +
      v.gate_exit_code + (gatePass ? " (pass)" : " (fail)") + "</span></span>";
    var html = "";
    data.cases.forEach(function (id) {
      var fail = v.regressions.indexOf(id) !== -1;
      html += "<tr class=\"" + (fail ? "fail" : "pass") + "\">" +
        "<td><code>" + id + "</code></td>" +
        "<td><span class=\"badge " + (fail ? "bad" : "ok") + "\">" + (fail ? "FAIL" : "pass") + "</span></td>" +
        "<td>" + caughtBy(v, id) + "</td></tr>";
    });
    rowsEl.innerHTML = html;
  }

  buttons.forEach(function (b) {
    b.addEventListener("click", function () {
      render(b.getAttribute("data-variant"));
    });
  });
  render("baseline");
})();
</script>
"""

body = ""
body += section("plain", "In plain language", "<p>Companies are giving AI assistants real jobs, such as issuing refunds. Those assistants change whenever someone edits their instructions or swaps in a cheaper AI model, and a change can quietly make one skip a safety check or tell a customer something untrue. This project replays a fixed set of 12 test customer requests after every change and compares the assistant with its last approved version. In this synthetic demo the unchanged assistant passed all 12 requests and all 3 simulated bad changes were stopped before release. A bad edit gets caught by an automatic test, not by an angry customer or a compliance review.</p>")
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
    + chart_card(
        "Cases passing by variant (out of 12)",
        bar_svg,
        "The baseline passes all 12. Each simulated prompt or model change fails the gate.",
    )
    + "<h3>Which check caught what</h3>"
    + variants_tbl
    + "<p>Neither check alone is enough. Golden checks miss every hallucinated reply because the tool calls are correct. The judge misses eligible refunds "
    "that skipped the policy check, because the reply still reads fine.</p>"
    + variant_picker
    + "<h3>Inspect one failing case</h3>"
    + sample_trace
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
    body_end=(
        f'<script type="application/json" id="variant-data">{picker_json}</script>\n'
        + picker_js
    ),
)
write_site(ROOT / "site", html_text)
print("wrote site/index.html", len(html_text), "bytes")
