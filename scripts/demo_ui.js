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
        metric("—", "Cases passing", "How many of the 12 fixed test tickets this version handled correctly.") +
        metric("—", "Newly failing", "Tickets that passed on v1 but fail on v2 — a regression.") +
        metric("—", "Gate exit", "0 means CI would merge. 1 means the release is blocked.") +
        metric(esc(String(kappa)), "Judge–human kappa", "How often the automatic grade agrees with human labels on held-out replies — so you can trust the grade.");
      return;
    }
    var exit = suiteResult.gate_exit_code;
    var regs = suiteResult.regressions ? suiteResult.regressions.length : 0;
    els.metrics.innerHTML =
      metric(suiteResult.passed + "/" + suiteResult.n_cases, "Cases passing", "How many of the 12 fixed test tickets this version handled correctly.") +
      metric(String(mode === "v1" ? 0 : regs), "Newly failing", "Tickets that passed on v1 but fail on v2 — a regression.") +
      metric(exit === 0 ? "exit 0" : "exit 1", "Gate exit", exit === 0 ? "0 means CI would merge this version." : "1 means the release is blocked.") +
      metric(esc(String(kappa)), "Judge–human kappa", "How often the automatic grade agrees with human labels on held-out replies — so you can trust the grade.");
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
      '<div class="fail-q"><div class="lbl">Customer question</div><p>' + esc(f.question) + "</p></div>" +
      '<div class="fail-grid">' +
      '<div><div class="lbl">Expected (v1)</div><div class="tools mono">' + esc((f.v1_tools || []).join(" → ")) + '</div><pre class="reply">' + esc(f.expected) + "</pre></div>" +
      '<div><div class="lbl">v2 wrong answer</div><div class="tools mono">' + esc((f.v2_tools || []).join(" → ")) + '</div><pre class="reply wrong">' + esc(f.v2) + "</pre></div>" +
      "</div>" +
      '<div class="fail-reason"><div class="lbl">Why it failed</div><p>' + esc(plainReason(f)) + "</p></div>" +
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
      "<h3>Why these tickets failed</h3>" +
      '<p class="sub">Same question. Expected is v1. Wrong answer is v2. On the first card the reply still looks fine — only the tool path proves the regression.</p>' +
      '<div class="fail-list">' + featured.map(failCard).join("") + "</div>" +
      (rest.length
        ? '<details class="more-fails"><summary>Show ' + rest.length + ' more failing tickets</summary><div class="fail-list">' +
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
    renderGate("idle", "Scoring v1…", "Approved baseline agent on 12 fixed tickets.");

    runSuiteFast(
      V1,
      function (results, i, n) {
        renderMetrics({
          passed: results.filter(function (c) { return c.passed; }).length,
          n_cases: n,
          gate_exit_code: null,
          regressions: []
        }, "v1");
        renderStage("v1 · " + i + "/" + n, "Scoring the approved agent…", results.concat(
          DATA.cases.slice(i).map(function (c) { return { case_id: c.id, passed: null }; })
        ));
      },
      function (suite) {
        state.v1 = suite;
        renderGate("ok", "Release allowed", "v1 passed all 12 tickets. Gate exit 0 — CI would merge.");
        renderMetrics(suite, "v1");
        renderStage("v1 results: 12/12 pass", "Approved baseline. Every synthetic ticket got the right tools and a grounded reply.", suite.cases);
        els.status.textContent = "v1 passed. Shipping v2: prompt drops the refund-policy check…";

        wait(BEAT_MS).then(function () {
          setProgress(2);
          renderGate("idle", "Scoring v2…", "Same 12 tickets. Prompt rewrite drops “always check the refund policy.”");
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
              renderStage("v2 · " + i + "/" + n, "Same tickets. New prompt…", results.concat(
                DATA.cases.slice(i).map(function (c) { return { case_id: c.id, passed: null }; })
              ));
            },
            function (suite2) {
              state.v2 = suite2;
              var nFail = suite2.regressions.length;
              renderGate("bad", "Release blocked", "v2 failed " + nFail + " tickets that v1 passed. Gate exit 1 — merge stopped.");
              renderMetrics(suite2, "v2");
              renderStage(
                "v2: " + suite2.passed + "/" + suite2.n_cases + " pass · " + nFail + " regressions",
                "Several replies still look helpful. The harness compared tool paths and the judge to v1 — and blocked the release.",
                suite2.cases
              );
              els.status.textContent = "Gate blocked the release. Opening the failing tickets…";

              wait(BEAT_MS).then(function () {
                setProgress(3);
                renderFails();
                state.running = false;
                state.played = true;
                setProgress(3);
                els.status.textContent = "Done in under 20 seconds. This is the evidence CI would attach to a blocked release.";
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
    renderGate("idle", "Ready", "Press Run the demo. You will see v1 pass, v2 fail, and the gate turn red.");
    renderMetrics(null);
    els.stage.innerHTML =
      "<h3>What you will see</h3>" +
      '<p class="sub">v1 passes all 12 tickets. v2 drops the refund-policy check — 6 tickets fail, including cases where the reply still looks fine. The gate blocks the release.</p>';
    els.fails.hidden = true;
    els.fails.innerHTML = "";
    els.status.textContent = "Simulated · synthetic data · no API key";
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
