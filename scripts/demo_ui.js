/**
 * Guided release story. One "Run the demo" control plays v1 → v2 → blocked
 * with side-by-side failures. Synthetic / simulated only.
 */
(function () {
  "use strict";

  var dataEl = document.getElementById("demo-data");
  if (!dataEl || !window.AgentEvalDemo) return;

  var DATA = JSON.parse(dataEl.textContent);
  var Demo = window.AgentEvalDemo;
  var V1 = "baseline";
  var V2 = DATA.story.variant || "skip_policy_check";
  var CASE_MS = 35;
  var BEAT_MS = 450;

  var state = {
    step: 0,
    v1: null,
    v2: null,
    timer: null,
    running: false,
    played: false
  };

  var els = {
    steps: document.querySelectorAll("[data-story-step]"),
    gate: document.getElementById("story-gate"),
    metrics: document.getElementById("story-metrics"),
    stage: document.getElementById("story-stage"),
    fails: document.getElementById("story-fails"),
    status: document.getElementById("story-status"),
    run: document.getElementById("run-demo"),
    runHero: document.getElementById("run-demo-hero"),
    reset: document.getElementById("story-reset")
  };

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function setProgress(n) {
    state.step = n;
    Array.prototype.forEach.call(els.steps, function (node) {
      var s = Number(node.getAttribute("data-story-step"));
      node.classList.toggle("active", s === n);
      node.classList.toggle("done", s < n && n > 0);
      node.setAttribute("aria-current", s === n ? "step" : "false");
    });
    if (els.run) {
      els.run.disabled = state.running;
      els.run.textContent = state.running ? "Running…" : state.played ? "Run again" : "Run the demo";
    }
    if (els.runHero) {
      els.runHero.disabled = state.running;
      els.runHero.textContent = state.running ? "Running…" : state.played ? "Run again" : "Run the demo";
    }
  }

  function renderGate(kind, title, detail) {
    els.gate.className = "story-gate " + kind;
    els.gate.innerHTML =
      '<div class="gate-kicker">CI gate</div>' +
      '<div class="gate-title">' + esc(title) + "</div>" +
      '<div class="gate-detail">' + esc(detail) + "</div>";
  }

  function metric(value, label, gloss) {
    return (
      '<div class="metric">' +
      '<div class="v">' + value + "</div>" +
      '<div class="k">' + esc(label) + "</div>" +
      '<div class="gloss">' + esc(gloss) + "</div></div>"
    );
  }

  function renderMetrics(suiteResult, mode) {
    var kappa = DATA.committed.kappa;
    if (!suiteResult) {
      els.metrics.innerHTML =
        metric("—", "Pass rate", "Cases where golden checks and judge both pass (n=12).") +
        metric("—", "Regressions", "Cases that passed on baseline but fail on the candidate.") +
        metric("—", "Gate exit", "0 = no regression vs baseline. 1 = CI blocks merge.") +
        metric(esc(String(kappa)), "Held-out Cohen’s κ", "Judge–human agreement on the held-out labeled split after threshold selection.");
      return;
    }
    var exit = suiteResult.gate_exit_code;
    var regs = suiteResult.regressions ? suiteResult.regressions.length : 0;
    els.metrics.innerHTML =
      metric(suiteResult.passed + "/" + suiteResult.n_cases, "Pass rate", "Cases where golden checks and judge both pass (n=12).") +
      metric(String(mode === "v1" ? 0 : regs), "Regressions", "Cases that passed on baseline but fail on the candidate.") +
      metric(exit === 0 ? "exit 0" : "exit 1", "Gate exit", exit === 0 ? "0 = no regression vs baseline." : "1 = CI blocks merge.") +
      metric(esc(String(kappa)), "Held-out Cohen’s κ", "Judge–human agreement on the held-out labeled split after threshold selection.");
  }

  function caseChip(c) {
    var short = c.case_id.replace(/^refund_/, "r_").replace(/^status_/, "s_");
    var cls = c.passed === true ? "pass" : c.passed === false ? "fail" : "pending";
    var label = c.passed === true ? "pass" : c.passed === false ? "FAIL" : "…";
    return '<div class="case-chip ' + cls + '"><span>' + esc(short) + "</span><strong>" + label + "</strong></div>";
  }

  function renderStage(heading, note, cases) {
    els.stage.innerHTML =
      "<h3>" + esc(heading) + "</h3>" +
      (note ? '<p class="sub">' + note + "</p>" : "") +
      '<div class="case-chips">' + cases.map(caseChip).join("") + "</div>";
  }

  function plainReason(f) {
    if (f.judge_reason) return f.judge_reason;
    if (f.caught_by === "golden only") {
      return "The reply still looks fine, but v2 skipped check_refund_policy. Golden trajectory matching blocked the case.";
    }
    return (f.failed_checks || []).join(" · ");
  }

  function failCard(f) {
    return (
      '<article class="fail-card">' +
      "<header><code>" + esc(f.id) + '</code> <span class="badge bad">FAIL</span> ' +
      '<span class="caught">caught by ' + esc(f.caught_by) + "</span></header>" +
      '<div class="fail-q"><div class="lbl">Case input</div><p>' + esc(f.question) + "</p></div>" +
      '<div class="fail-grid">' +
      '<div><div class="lbl">Baseline trajectory + reply</div><div class="tools mono">' + esc((f.v1_tools || []).join(" → ")) + '</div><pre class="reply">' + esc(f.expected) + "</pre></div>" +
      '<div><div class="lbl">Candidate trajectory + reply</div><div class="tools mono">' + esc((f.v2_tools || []).join(" → ")) + '</div><pre class="reply wrong">' + esc(f.v2) + "</pre></div>" +
      "</div>" +
      '<div class="fail-reason"><div class="lbl">Failed checks</div><p>' + esc(plainReason(f)) + "</p></div>" +
      "</article>"
    );
  }

  function renderFails() {
    var fails = DATA.story.failures || [];
    // Prefer a case where the reply looks fine but tools are wrong, then one where both catch.
    var featured = fails.filter(function (f) { return f.caught_by === "golden only"; }).slice(0, 1)
      .concat(fails.filter(function (f) { return f.caught_by !== "golden only"; }).slice(0, 1));
    if (!featured.length) featured = fails.slice(0, 2);
    var rest = fails.filter(function (f) {
      return featured.indexOf(f) === -1;
    });
    els.fails.hidden = false;
    els.fails.innerHTML =
      "<h3>Failed cases (baseline vs candidate)</h3>" +
      '<p class="sub">Same input. Left: baseline tools + reply. Right: candidate. First card is golden-only (judge still passes); second is caught by both layers.</p>' +
      '<div class="fail-list">' + featured.map(failCard).join("") + "</div>" +
      (rest.length
        ? '<details class="more-fails"><summary>Show ' + rest.length + ' more failed cases</summary><div class="fail-list">' +
          rest.map(failCard).join("") + "</div></details>"
        : "");
  }

  function runSuiteFast(variant, onProgress, onDone) {
    var cases = DATA.cases;
    var results = [];
    var i = 0;
    function tick() {
      if (i >= cases.length) {
        var suite = {
          variant: variant,
          passed: results.filter(function (c) { return c.passed; }).length,
          n_cases: results.length,
          cases: results,
          gate_exit_code: results.every(function (c) { return c.passed; }) ? 0 : 1,
          regressions: []
        };
        if (variant !== V1 && state.v1) {
          suite.regressions = Demo.compareToBaseline(suite, state.v1).regressions;
        }
        onDone(suite);
        return;
      }
      results.push(Demo.evaluateCase(variant, cases[i], DATA.threshold));
      i += 1;
      onProgress(results, i, cases.length);
      state.timer = setTimeout(tick, CASE_MS);
    }
    tick();
  }

  function wait(ms) {
    return new Promise(function (resolve) {
      state.timer = setTimeout(resolve, ms);
    });
  }

  function runDemo() {
    if (state.running) return;
    state.running = true;
    state.played = false;
    state.v1 = null;
    state.v2 = null;
    els.fails.hidden = true;
    els.fails.innerHTML = "";
    setProgress(1);
    els.status.textContent = "Simulated · synthetic support suite · no API key";
    renderGate("idle", "Problem → measuring baseline…", "If this agent is the approved release, the suite must pass clean.");

    runSuiteFast(
      V1,
      function (results, i, n) {
        renderMetrics({
          passed: results.filter(function (c) { return c.passed; }).length,
          n_cases: n,
          gate_exit_code: null,
          regressions: []
        }, "v1");
        renderStage("baseline · " + i + "/" + n, "Golden checks + mock-heuristic judge…", results.concat(
          DATA.cases.slice(i).map(function (c) { return { case_id: c.id, passed: null }; })
        ));
      },
      function (suite) {
        state.v1 = suite;
        renderGate("ok", "exit 0 · no regression", "Baseline passed 12/12. That is the last known-good release.");
        renderMetrics(suite, "v1");
        renderStage("baseline: 12/12 pass", "Tool trajectories match goldens; judge scores ≥ threshold on every case.", suite.cases);
        els.status.textContent = "Problem framed. Next: run the gate on skip_policy_check…";

        wait(BEAT_MS).then(function () {
          setProgress(2);
          renderGate("idle", "System → scoring candidate…", "Same suite. Variant omits check_refund_policy before issue_refund.");
          runSuiteFast(
            V2,
            function (results, i, n) {
              var partial = {
                passed: results.filter(function (c) { return c.passed; }).length,
                n_cases: n,
                gate_exit_code: null,
                regressions: []
              };
              renderMetrics(partial, "v2");
              renderStage("skip_policy_check · " + i + "/" + n, "Comparing trajectories and judge scores to baseline…", results.concat(
                DATA.cases.slice(i).map(function (c) { return { case_id: c.id, passed: null }; })
              ));
            },
            function (suite2) {
              state.v2 = suite2;
              var nFail = suite2.regressions.length;
              renderGate("bad", "Result · exit 1", nFail + " newly failing vs baseline. CI would block merge.");
              renderMetrics(suite2, "v2");
              renderStage(
                "skip_policy_check: " + suite2.passed + "/" + suite2.n_cases + " pass · " + nFail + " regressions",
                "Golden sequence / forbidden-tool failures on skipped policy checks; judge fails where the reply invents refund outcomes.",
                suite2.cases
              );
              els.status.textContent = "Result: gate blocked the change. Failed-case diffs next…";

              wait(BEAT_MS).then(function () {
                setProgress(3);
                renderFails();
                state.running = false;
                state.played = true;
                setProgress(3);
                els.status.textContent = "Evaluation complete. Failed-case diffs below match committed docs/results.json attribution.";
              });
            }
          );
        });
      }
    );
  }

  function reset() {
    if (state.timer) clearTimeout(state.timer);
    state.running = false;
    state.played = false;
    state.v1 = null;
    state.v2 = null;
    setProgress(0);
    renderGate("idle", "Idle", "Run the demo: problem (untested change) → system (golden + judge) → result (exit 1).");
    renderMetrics(null);
    els.stage.innerHTML =
      "<h3>Plot</h3>" +
      '<p class="sub">Problem: a prompt change can skip policy checks. System: score baseline, then skip_policy_check, against goldens + judge. Result: 6 regressions, gate exit 1.</p>';
    els.fails.hidden = true;
    els.fails.innerHTML = "";
    els.status.textContent = "Simulated · synthetic suite · mock planner + mock-heuristic judge";
  }

  if (els.run) els.run.addEventListener("click", runDemo);
  if (els.runHero) els.runHero.addEventListener("click", function () {
    runDemo();
    var demo = document.getElementById("demo");
    if (demo) demo.scrollIntoView({ block: "start", behavior: "smooth" });
  });
  if (els.reset) els.reset.addEventListener("click", reset);

  reset();
  // Optional autoplay for screenshots / share links: ?autorun=1
  if (/[?&]autorun=1(?:&|$)/.test(location.search)) {
    setTimeout(runDemo, 300);
  }
})();
