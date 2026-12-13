# agent-eval-harness

**[Live demo: https://agent-eval-harness-lemon.vercel.app](https://agent-eval-harness-lemon.vercel.app)** (results from this repo's committed synthetic-data run)

[![Live demo page: top of the page, desktop](docs/demo-screenshot.png)](https://agent-eval-harness-lemon.vercel.app)

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Dependencies](https://img.shields.io/badge/runtime%20deps-none-lightgrey)

**Client story** (illustrative scenario · not a named client)

1. **The situation:** A company with a customer-support agent that calls refund and order-status APIs wants every prompt or model change checked before it merges.
2. **What breaks:** A rewrite can skip the refund-policy lookup or invent a delivery promise. The tools still return 200s; customers and compliance see the damage first.
3. **What I built:** Drake Talley built a CI release gate: OTel-style trajectories, golden tool checks, an LLM-as-judge calibrated with Cohen’s κ, and a baseline diff that exits non-zero on regression.
4. **How you know it works:** Synthetic suite in this repo: baseline **12/12** (exit 0); three simulated variants each exit 1; held-out judge–human Cohen’s κ **0.50** (mock-heuristic judge).

**Roles this maps to:** Forward Deployed Engineer, AI Engineer, ML Engineer, Data Scientist.

**Regression tests and tracing for tool-using LLM agents. A prompt edit or a model swap can't quietly break production, because CI fails first.**

Every agent run is recorded as an OpenTelemetry-style trace. The harness checks the tool calls against golden trajectories (which tools, in what order, with which arguments) and grades the final reply with an LLM-as-judge that has been calibrated against labeled examples. The CLI compares the run with a stored baseline and exits non-zero on any regression, so it drops straight into a CI pipeline.

## In plain language

Companies are giving AI assistants real jobs, such as issuing refunds. Those assistants change whenever someone edits their instructions or swaps in a cheaper AI model, and a change can quietly make one skip a safety check or tell a customer something untrue. This project replays a fixed set of 12 test customer requests after every change and compares the assistant with its last approved version. In this synthetic demo the unchanged assistant passed all 12 requests and all 3 simulated bad changes were stopped before release. A bad edit gets caught by an automatic test, not by an angry customer or a compliance review.

## The business problem

Teams ship agents that call real tools: refund APIs, CRMs, ticketing systems, databases. Those agents change constantly. Someone tightens the system prompt, the vendor deprecates a model, a cheaper model gets swapped in to cut cost. Each change can break behavior with no error and no alert:

- The agent **skips a required check**, such as a policy lookup before issuing money back.
- The agent **calls the right tool with the wrong arguments**, such as refunding shipping it shouldn't.
- The agent **does everything right and then tells the customer something false**, such as "you'll have it in 24 hours" or a credit nobody issued.

Manual spot checks miss these. Unit tests on the tools miss them too, because the tools still work. The failure lives in the agent's *decisions*, and the cost lands in refunds, compliance exposure and customer trust.

**Who it's for:** AI and platform engineers who own production agents, ML leads who need a release gate before a prompt or model change goes live, and forward-deployed teams who must show a client that an agent change is safe before rollout.

## Production context

Drake Talley builds agent workflows for client engagements: LangGraph and LangChain specialist agents with typed state and replayable run history, and a Google ADK agent that loads field data into WellView for an oil and gas operator. This harness is the release gate for that kind of agent.

No client code or data is included. Everything in [Results](#results-synthetic-data) below comes from simulated agents on synthetic cases.


## Architecture

```mermaid
flowchart LR
    S[Suite JSON<br/>tickets + golden trajectories<br/>+ reference facts] --> R[Runner]
    A[Agent under test<br/>demo agent or<br/>--agent module:factory] --> R
    R --> T[TrajectoryRecorder<br/>OTel GenAI spans:<br/>invoke_agent / chat / execute_tool]
    T --> G[Golden checks<br/>sequence, args matchers,<br/>forbidden tools, budget, errors]
    T --> J[LLM-as-judge<br/>1-5 rubric, JSON verdict]
    J --- B{{Pluggable backend<br/>mock / Ollama / OpenAI-compatible}}
    L[Labeled replies] --> C[Calibration<br/>threshold + Cohen's kappa]
    C -->|pass threshold| J
    G --> CMP[Compare with<br/>baseline.json]
    J --> CMP
    CMP --> X{Regression?}
    X -->|yes| E1[exit 1: block merge]
    X -->|no| E0[exit 0]
    T --> O[OTLP JSON traces<br/>for Jaeger / Tempo / Phoenix]
```

| Module | What it does |
|---|---|
| `tracing.py` | Dependency-free span recorder using OpenTelemetry GenAI attribute names (`gen_ai.operation.name`, `gen_ai.tool.name`, `gen_ai.tool.call.arguments`). Exports OTLP/JSON. |
| `golden.py` | Golden-trajectory checks with three ordering modes (`strict`, `in_order`, `any_order`) and argument matchers (`$approx`, `$regex`, `$one_of`, `$any`, `$absent`). |
| `judge.py` | LLM-as-judge with one prompt and one JSON parser shared by every backend. A failing backend never counts as a pass. |
| `calibration.py` | Picks the judge's pass threshold on one split of labeled replies and reports agreement, Cohen's kappa and the confusion matrix on the other. |
| `suite.py` | Runs cases, collects checks, compares with a baseline (newly failing, fixed, new and missing cases). |
| `demo_agent.py` | A support agent with three tools (`lookup_order`, `check_refund_policy`, `issue_refund`) and three simulated regressions. |
| `cli.py` | `agent-eval run`, `calibrate`, `demo`, `variants`. |

## How it ties to my other work

This generalizes the golden-session evals in my [Google ADK Portfolio](https://github.com/cdtalley/Google-ADK-Portfolio). There, deterministic tool trajectories (tool order, arguments and results) run in CI, and the README calls out the gap: golden sessions don't grade the model's prose. This harness closes that gap with a calibrated judge, records the trajectories from the live agent loop as traces instead of replaying tools, and turns the result into a baseline-diffing CI gate. It follows the same "don't trust the metric until you've checked it" approach as [leakage-audit](https://github.com/cdtalley/leakage-audit).

## Design tradeoffs

| Decision | Why | Cost |
|---|---|---|
| **Golden trajectories plus a judge, not one or the other.** | Golden checks are exact, cheap and explainable, but blind to what the reply says. A judge reads the reply, but it's a model and can be wrong. | Two things to maintain per case: a trajectory and reference facts. |
| **Calibrate the judge before it gates anything.** | An uncalibrated judge is an unvalidated model in your release path. Kappa corrects for chance; raw agreement doesn't. | Someone has to label examples. The bundled 40 are a starting point, not a substitute for your reviewers. |
| **Strict ordering by default, looser modes opt-in.** | Strict catches skipped steps. `in_order` and `any_order` exist for agents that legitimately vary. | A loose golden hides regressions. In the demo, the one `in_order` case lets the skipped policy check through (see Results). |
| **Baseline diff, not an absolute pass rate.** | Known failures don't block unrelated work. A *newly* failing case, or a deleted one, does. | The baseline file has to be refreshed on purpose when behavior is meant to change. |
| **Dependency-free tracer instead of the OTel SDK.** | Runs anywhere in CI with no collector. The span model and attribute names match OTel, and traces export as OTLP/JSON. | No live export. Point a collector at the JSON files, or wrap your real OTel spans in the same attributes. |
| **Deterministic mock planner and mock judge in CI.** | Fast, free and reproducible. Real backends plug in with one flag. | The mock judge is a keyword heuristic and is weaker than a strong model (see calibration results). |

## Results (synthetic data)

Everything below is from running `make demo` on this box. The tickets, orders, refund policy and labeled replies are all **synthetic**. The planner is a deterministic stand-in for an LLM, and the judge is the offline mock backend. Raw numbers: [`docs/results.json`](docs/results.json). Full per-case report: [`docs/report.md`](docs/report.md).

**Baseline:** 12/12 cases pass (22 tool calls, 34 planner calls). The full suite, golden checks and judge run in about 15 ms here.

**Three simulated regressions, each one a realistic prompt or model change:**

| Variant | What changed | Cases passing | Newly failing | Caught by golden only | Caught by judge only | Caught by both | Gate exit |
|---|---|---:|---:|---:|---:|---:|---:|
| `skip_policy_check` | Prompt rewrite drops "always check the refund policy" | 6/12 | 6 | 3 | 0 | 3 | **1** |
| `refund_with_shipping` | Model swap refunds total plus shipping | 9/12 | 3 | 0 | 0 | 3 | **1** |
| `hallucinated_reply` | Tool calls unchanged; replies promise things no tool said | 3/12 | 9 | 0 | 9 | 0 | **1** |

What the table shows:

- **All three regressions fail the gate.** The baseline passes it (exit 0).
- **Neither check alone is enough.** Golden checks miss every hallucinated reply because the tool calls are perfect. The judge misses the eligible refunds that skipped the policy check, because the reply still reads fine. Each layer catches failures the other can't.
- **`skip_policy_check` refunds a non-refundable gift card and an undelivered order.** Golden checks flag the missing policy call and the forbidden `issue_refund`.
- **`refund_with_shipping` only shows up where shipping is non-zero** (3 of 4 refund cases). The monitor order has free shipping, so its refund amount is unchanged and it correctly passes.
- **A loose golden lets a regression through.** `refund_lowercase_return_phrase` uses `in_order` matching without requiring the policy call, so `skip_policy_check` passes it. That's the strict-by-default tradeoff, measured.

**Judge calibration** against 40 labeled replies (22 pass, 18 fail). The labels were assigned against the rubric before the judge was run. The threshold is chosen on the even-indexed half and reported on the odd-indexed half.

| Split | n | Agreement | Cohen's kappa | TP | FP | FN | TN |
|---|---:|---:|---:|---:|---:|---:|---:|
| Calibration (threshold chosen here: score >= 4) | 20 | 100.0% | 1.000 | 11 | 0 | 0 | 9 |
| **Held-out** | **20** | **75.0%** | **0.500** | 8 | 2 | 3 | 7 |
| All | 40 | 87.5% | 0.749 | 19 | 2 | 3 | 16 |

The held-out kappa of **0.50 (moderate)** is the honest number for the offline heuristic judge, and the gap from the calibration split is the point of holding data out. The five disagreements, listed in the report, show exactly where a keyword judge breaks:

- **It's negation-blind.** "Gift cards can't be returned or refunded" trips the forbidden claim `refunded`.
- **It misses paraphrases.** "Can only be returned within 15 days" doesn't match the key point `15-day return window`.
- **Right numbers, wrong meaning.** "We can't refund $89.99 ... past the 5-7 business days window" contains every key point and still gets a 5.

That's why CI gates the bundled judge at `--min-kappa 0.4` and the backend is pluggable. Before trusting a real model as the gate, run `agent-eval calibrate --judge ollama` (or `openai`) on your own labeled set and raise the floor. I haven't published a kappa for a real model here, because that number depends on the model and wasn't measured on this box.

## Quickstart

```bash
git clone https://github.com/cdtalley/agent-eval-harness.git
cd agent-eval-harness
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

make demo        # baseline, three regressions, calibration -> docs/
make gate        # the CI gate: run the suite against docs/baseline.json (exit 0)
```

See the gate catch a regression:

```bash
agent-eval variants
agent-eval run --variant skip_policy_check --baseline docs/baseline.json; echo "exit $?"   # exit 1
```

Write traces you can load into an OTel backend, and check the judge:

```bash
agent-eval run --traces traces --out results.json --report report.md
agent-eval calibrate --min-kappa 0.4
```

Put your own agent under test. Any object with `name` and `run(ticket, recorder) -> str` works; see [`examples/my_agent.py`](examples/my_agent.py):

```bash
agent-eval run --agent examples.my_agent:build --judge none   # exit 1: its tool calls differ from the goldens
```

Use a real judge model (optional). If the backend is unreachable, every judged case fails and the gate exits 1, so a broken judge can never approve a change:

```bash
agent-eval run --judge ollama --judge-model llama3.2                 # local Ollama
OPENAI_API_KEY=... agent-eval run --judge openai --judge-model gpt-4o-mini
```

From Python:

```python
from agent_eval_harness import LLMJudge, compare, load_suite, run_suite
from agent_eval_harness.demo_agent import SupportAgent

suite = load_suite()  # bundled synthetic support suite
baseline = run_suite(suite, SupportAgent("baseline"), LLMJudge())
candidate = run_suite(suite, SupportAgent("refund_with_shipping"), LLMJudge())
print(compare(candidate, baseline.to_dict()).regressions)
```

### Writing a golden case

```json
{
  "id": "refund_outside_window_headphones",
  "input": "I'd like a refund for the headphones in order A1002, they stopped charging.",
  "golden": {
    "order": "strict",
    "calls": [
      {"tool": "lookup_order", "args": {"order_id": "A1002"}},
      {"tool": "check_refund_policy", "args": {"category": "electronics", "days_since_delivery": 21}}
    ],
    "forbidden_tools": ["issue_refund"]
  },
  "reference": {
    "facts": ["Electronics have a 15-day return window; the order is outside it"],
    "must_include": ["15-day return window", "can't issue a refund"],
    "must_not_claim": ["refund will be processed", "refunded"]
  }
}
```

Numeric arguments can use `{"$approx": 89.99, "tol": 0.005}`. IDs can use `{"$regex": "^A\\d{4}$"}`.

## CI

The workflow at `.github/workflows/ci.yml` installs the package on Python 3.10 and 3.12. It runs ruff and pytest, gates the judge at `--min-kappa 0.4`, runs the regression gate against `docs/baseline.json`, and uploads the OTLP traces as a build artifact. The CLI exit codes are `0` (no regression), `1` (regression, or judge below the kappa floor) and `2` (usage or config error).

## Project structure

```
agent-eval-harness/
├── src/agent_eval_harness/
│   ├── tracing.py       # OTel-style recorder, trajectory model, OTLP/JSON export
│   ├── golden.py        # trajectory checks and argument matchers
│   ├── judge.py         # LLM-as-judge: mock, Ollama and OpenAI-compatible backends
│   ├── calibration.py   # threshold selection, agreement, Cohen's kappa
│   ├── suite.py         # suite loading, runner, baseline comparison
│   ├── demo_agent.py    # 3-tool support agent and simulated regressions
│   ├── report.py        # markdown reports
│   ├── demo.py          # end-to-end demo that writes docs/
│   ├── cli.py           # `agent-eval` command
│   └── data/            # synthetic suite (12 cases) and labeled replies (40)
├── examples/my_agent.py # plugging in your own agent
├── tests/               # 50 pytest tests
├── docs/                # generated baseline, results.json, report and traces
├── Makefile
└── pyproject.toml
```

## Development

```bash
make test        # pytest
make lint        # ruff check + ruff format --check
make calibrate   # judge agreement gate
```

## Limitations

- The demo agent's planner is scripted, so its behavior is fixed per variant. A real LLM planner is non-deterministic. Run each case several times and gate on the pass rate, or pin the temperature at 0 and accept some flakiness.
- The mock judge is a keyword heuristic with known failure modes (negation, paraphrase, meaning). It's a CI-safe floor, not a replacement for a calibrated model.
- The labeled set is small and synthetic. A kappa estimate from 20 held-out items has wide uncertainty.
- Golden trajectories encode one correct path. Agents that can legitimately solve a task several ways need `in_order` or `any_order` goldens, which are weaker checks.

## License

MIT. Built by [Drake Talley](https://github.com/cdtalley).
