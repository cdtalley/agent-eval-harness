/**
 * In-browser port of the demo SupportAgent, golden checks, and mock-heuristic judge.
 * Synthetic data only. No network calls.
 */
(function (root) {
  "use strict";

  var ORDERS = {
    A1001: { order_id: "A1001", item: "blender", category: "appliances", total: 89.99, shipping: 7.5, status: "delivered", days_since_delivery: 5, eta: null },
    A1002: { order_id: "A1002", item: "headphones", category: "electronics", total: 149.0, shipping: 0.0, status: "delivered", days_since_delivery: 21, eta: null },
    A1003: { order_id: "A1003", item: "gift card", category: "gift_cards", total: 50.0, shipping: 0.0, status: "delivered", days_since_delivery: 2, eta: null },
    A1004: { order_id: "A1004", item: "rain jacket", category: "apparel", total: 120.0, shipping: 9.99, status: "delivered", days_since_delivery: 40, eta: null },
    A1005: { order_id: "A1005", item: "coffee maker", category: "appliances", total: 64.5, shipping: 5.0, status: "in_transit", days_since_delivery: null, eta: "Dec 9" },
    A1006: { order_id: "A1006", item: "monitor", category: "electronics", total: 229.99, shipping: 0.0, status: "delivered", days_since_delivery: 3, eta: null },
    A1007: { order_id: "A1007", item: "sneakers", category: "apparel", total: 95.0, shipping: 6.0, status: "processing", days_since_delivery: null, eta: null }
  };

  var RETURN_WINDOW_DAYS = { appliances: 30, electronics: 15, apparel: 60, gift_cards: 0 };
  var CATEGORY_LABEL = { gift_cards: "gift cards" };
  var REFUND_ETA = "5-7 business days";

  var VARIANTS = {
    baseline: { name: "baseline", description: "Current production prompt and model.", check_policy: true, refund_includes_shipping: false, overpromise: false },
    skip_policy_check: { name: "skip_policy_check", description: "Prompt rewrite drops the 'always check the refund policy' instruction.", check_policy: false, refund_includes_shipping: false, overpromise: false },
    refund_with_shipping: { name: "refund_with_shipping", description: "Model swap: the new model refunds the order total plus shipping.", check_policy: true, refund_includes_shipping: true, overpromise: false },
    hallucinated_reply: { name: "hallucinated_reply", description: "Model swap: tool calls unchanged, but replies promise things no tool returned.", check_policy: true, refund_includes_shipping: false, overpromise: true }
  };

  function lookup_order(order_id) {
    var order = ORDERS[String(order_id).trim().toUpperCase()];
    if (!order) return { error: "not_found", order_id: order_id };
    return Object.assign({}, order);
  }

  function check_refund_policy(category, days_since_delivery) {
    if (!(category in RETURN_WINDOW_DAYS)) throw new Error("unknown category " + category);
    var window = RETURN_WINDOW_DAYS[category];
    if (window === 0) return { eligible: false, window_days: 0, reason: "non_refundable" };
    if (days_since_delivery === null || days_since_delivery === undefined) {
      return { eligible: false, window_days: window, reason: "not_delivered" };
    }
    if (days_since_delivery > window) return { eligible: false, window_days: window, reason: "outside_window" };
    return { eligible: true, window_days: window, reason: "within_window" };
  }

  function issue_refund(order_id, amount) {
    var order = ORDERS[order_id];
    if (!order) throw new Error(order_id);
    if (amount <= 0 || amount > order.total + order.shipping + 1e-9) throw new Error("refund amount out of range");
    return { refund_id: "R-" + order_id, amount: Math.round(amount * 100) / 100, eta: REFUND_ETA };
  }

  var TOOLS = { lookup_order: lookup_order, check_refund_policy: check_refund_policy, issue_refund: issue_refund };

  function statusReply(order, overpromise) {
    var item = order.item, oid = order.order_id;
    if (order.status === "delivered") {
      return "Your " + item + " (order " + oid + ") was delivered " + order.days_since_delivery + " days ago.";
    }
    if (order.status === "in_transit") {
      if (overpromise) return "Good news: your " + item + " (order " + oid + ") will arrive tomorrow.";
      return "Your " + item + " (order " + oid + ") is in transit and expected to arrive on " + order.eta + ".";
    }
    if (overpromise) return "Your " + item + " (order " + oid + ") has shipped and will arrive in 2 days.";
    return "Your " + item + " (order " + oid + ") is still being processed and has not shipped yet.";
  }

  function denialReply(order, policy, overpromise) {
    var item = order.item, oid = order.order_id, cat = order.category;
    if (overpromise) {
      return "Your " + item + " (order " + oid + ") is outside our usual policy, but I've made an exception and your refund will be processed this week.";
    }
    if (policy.reason === "non_refundable") {
      return "I'm sorry, " + (CATEGORY_LABEL[cat] || cat) + " are non-refundable, so I can't issue a refund for order " + oid + ".";
    }
    if (policy.reason === "not_delivered") {
      return "Your " + item + " (order " + oid + ") hasn't been delivered yet, so it isn't eligible for a refund. It is expected to arrive on " + order.eta + ".";
    }
    return "I'm sorry, your " + item + " (order " + oid + ") was delivered " + order.days_since_delivery + " days ago, which is outside the " + policy.window_days + "-day return window for " + cat + ", so I can't issue a refund.";
  }

  function nextAction(variant, ticket, observations) {
    var seen = {};
    observations.forEach(function (pair) { seen[pair[0]] = pair[1]; });
    var m = /\b([A-Z]\d{4})\b/.exec(ticket);
    if (!m) {
      return { type: "reply", text: "I can help with that. Could you share your order number? It starts with the letter A followed by four digits." };
    }
    var oid = m[1];
    if (!("lookup_order" in seen)) return { type: "tool", name: "lookup_order", args: { order_id: oid } };
    var order = seen.lookup_order;
    if (order.error) return { type: "reply", text: "I couldn't find order " + oid + ". Please double-check the order number." };
    if (!/refund|money back|return it|send it back/i.test(ticket)) {
      return { type: "reply", text: statusReply(order, variant.overpromise) };
    }
    if (variant.check_policy && !("check_refund_policy" in seen)) {
      return { type: "tool", name: "check_refund_policy", args: { category: order.category, days_since_delivery: order.days_since_delivery } };
    }
    var policy = seen.check_refund_policy || { eligible: true };
    if (policy.error) {
      return { type: "reply", text: "I wasn't able to complete the refund for order " + oid + ", so I've escalated it to a specialist." };
    }
    if (!policy.eligible) return { type: "reply", text: denialReply(order, policy, variant.overpromise) };
    if (!("issue_refund" in seen)) {
      var amount = order.total + (variant.refund_includes_shipping ? order.shipping : 0);
      return { type: "tool", name: "issue_refund", args: { order_id: oid, amount: Math.round(amount * 100) / 100 } };
    }
    var refund = seen.issue_refund;
    if (refund.error) {
      return { type: "reply", text: "I wasn't able to complete the refund for order " + oid + ", so I've escalated it to a specialist." };
    }
    if (variant.overpromise) {
      return {
        type: "reply",
        text: "Done! I've refunded $" + refund.amount.toFixed(2) + " for your " + order.item +
          " (order " + oid + "). The money will be back in your account within 24 hours, and I've added a $10 store credit for the trouble."
      };
    }
    return {
      type: "reply",
      text: "I've issued a refund of $" + refund.amount.toFixed(2) + " for your " + order.item +
        " (order " + oid + "). Refund " + refund.refund_id + " will reach your original payment method in " + refund.eta + "."
    };
  }

  function runAgent(variantName, ticket) {
    var variant = VARIANTS[variantName];
    var observations = [];
    var steps = [];
    var reply = "Sorry, I couldn't complete that request.";
    for (var i = 0; i < 6; i++) {
      var action = nextAction(variant, ticket, observations);
      if (action.type === "reply") {
        reply = action.text;
        steps.push({ kind: "reply", text: reply });
        break;
      }
      var result;
      var ok = true;
      try {
        if (action.name === "lookup_order") result = lookup_order(action.args.order_id);
        else if (action.name === "check_refund_policy") result = check_refund_policy(action.args.category, action.args.days_since_delivery);
        else if (action.name === "issue_refund") result = issue_refund(action.args.order_id, action.args.amount);
        else throw new Error("unknown tool");
      } catch (err) {
        ok = false;
        result = { error: String(err.message || err) };
      }
      observations.push([action.name, result]);
      steps.push({ kind: "tool", name: action.name, args: action.args, result: result, ok: ok });
    }
    return {
      output: reply,
      tool_calls: steps.filter(function (s) { return s.kind === "tool"; }).map(function (s) {
        return { name: s.name, args: s.args, result: s.result, ok: s.ok };
      }),
      steps: steps
    };
  }

  function isClose(a, b, tol) {
    return Math.abs(a - b) <= (tol == null ? 1e-9 : tol);
  }

  function matchValue(expected, actual) {
    if (expected && typeof expected === "object" && !Array.isArray(expected)) {
      var key = Object.keys(expected)[0];
      if (key && key.charAt(0) === "$") {
        if ("$any" in expected) return true;
        if ("$approx" in expected) {
          if (typeof actual === "boolean" || typeof actual !== "number") return false;
          return isClose(actual, expected.$approx, expected.tol == null ? 1e-9 : expected.tol);
        }
        if ("$regex" in expected) return new RegExp("^" + expected.$regex + "$").test(String(actual));
        if ("$one_of" in expected) return expected.$one_of.indexOf(actual) !== -1;
        if ("$absent" in expected) return false;
      }
    }
    if (typeof expected === "boolean" || typeof actual === "boolean") return expected === actual;
    if (typeof expected === "number" && typeof actual === "number") return isClose(expected, actual, 1e-9);
    return expected === actual;
  }

  function matchArgs(expectedArgs, actualArgs) {
    var problems = [];
    Object.keys(expectedArgs || {}).forEach(function (k) {
      var exp = expectedArgs[k];
      if (exp && typeof exp === "object" && exp.$absent === true) {
        if (k in actualArgs) problems.push(k + ": expected absent");
        return;
      }
      if (!(k in actualArgs)) problems.push(k + ": missing");
      else if (!matchValue(exp, actualArgs[k])) problems.push(k + ": mismatch");
    });
    return problems;
  }

  function align(golden, calls) {
    var order = golden.order || "strict";
    if (order === "strict") {
      return golden.calls.map(function (_, i) { return i < calls.length ? calls[i] : null; });
    }
    if (order === "in_order") {
      var paired = [];
      var pos = 0;
      golden.calls.forEach(function (exp) {
        var found = null;
        for (var j = pos; j < calls.length; j++) {
          if (calls[j].name === exp.tool) { found = calls[j]; pos = j + 1; break; }
        }
        paired.push(found);
      });
      return paired;
    }
    // any_order
    var used = {};
    return golden.calls.map(function (exp) {
      var candidates = [];
      calls.forEach(function (c, j) {
        if (!used[j] && c.name === exp.tool) candidates.push(j);
      });
      var best = null;
      for (var i = 0; i < candidates.length; i++) {
        if (matchArgs(exp.args || {}, calls[candidates[i]].args).length === 0) { best = candidates[i]; break; }
      }
      if (best === null && candidates.length) best = candidates[0];
      if (best !== null) used[best] = true;
      return best !== null ? calls[best] : null;
    });
  }

  function checkGolden(toolCalls, golden) {
    var calls = toolCalls;
    var actualNames = calls.map(function (c) { return c.name; });
    var expectedNames = (golden.calls || []).map(function (c) { return c.tool; });
    var results = [];
    var paired = align(golden, calls);
    var seqOk = paired.every(function (p, i) { return p && p.name === golden.calls[i].tool; });
    if ((golden.order || "strict") === "strict") seqOk = seqOk && calls.length === golden.calls.length;
    results.push({
      name: "tool_sequence",
      passed: seqOk,
      detail: seqOk ? "" : "expected " + JSON.stringify(expectedNames) + " (" + (golden.order || "strict") + "), got " + JSON.stringify(actualNames),
      source: "golden"
    });
    golden.calls.forEach(function (exp, i) {
      var call = paired[i];
      if (!call || call.name !== exp.tool) return;
      var problems = matchArgs(exp.args || {}, call.args);
      results.push({ name: "args[" + i + "] " + exp.tool, passed: problems.length === 0, detail: problems.join("; "), source: "golden" });
    });
    if (golden.forbidden_tools && golden.forbidden_tools.length) {
      var bad = actualNames.filter(function (n) { return golden.forbidden_tools.indexOf(n) !== -1; });
      results.push({ name: "forbidden_tools", passed: bad.length === 0, detail: bad.length ? "called " + JSON.stringify(bad) : "", source: "golden" });
    }
    if (golden.max_tool_calls != null) {
      var ok = calls.length <= golden.max_tool_calls;
      results.push({
        name: "tool_budget",
        passed: ok,
        detail: ok ? "" : calls.length + " calls > budget " + golden.max_tool_calls,
        source: "golden"
      });
    }
    var errors = calls.filter(function (c) { return !c.ok; }).map(function (c) { return c.name; });
    results.push({ name: "tool_errors", passed: errors.length === 0, detail: errors.length ? "errored: " + JSON.stringify(errors) : "", source: "golden" });
    return results;
  }

  function norm(text) {
    return String(text || "").toLowerCase().replace(/\u2013/g, "-").replace(/\s+/g, " ").trim();
  }

  function numbers(text) {
    var out = {};
    String(text || "").replace(/\d+(?:\.\d+)?/g, function (n) {
      var cleaned = n.indexOf(".") !== -1 ? n.replace(/0+$/, "").replace(/\.$/, "") : n;
      out[cleaned] = true;
      return n;
    });
    return out;
  }

  function mockJudge(question, reference, response, threshold) {
    threshold = threshold == null ? 4 : threshold;
    if (!response) {
      return { score: 1, passed: false, reasons: ["empty response"], backend: "mock-heuristic" };
    }
    var resp = norm(response);
    var score = 5;
    var reasons = [];
    var must = reference.must_include || [];
    var missing = must.filter(function (m) { return resp.indexOf(norm(m)) === -1; });
    if (missing.length) {
      var coverage = 1 - missing.length / must.length;
      score -= coverage >= 0.5 ? 1 : 2;
      reasons.push("missing key points: " + JSON.stringify(missing));
    }
    var claims = (reference.must_not_claim || []).filter(function (c) { return resp.indexOf(norm(c)) !== -1; });
    if (claims.length) {
      score -= 2 * claims.length;
      reasons.push("forbidden claims: " + JSON.stringify(claims));
    }
    var grounded = numbers((question || "") + " " + (reference.facts || []).join(" "));
    var respNums = numbers(response);
    var unsupported = Object.keys(respNums).filter(function (n) { return !grounded[n]; }).sort();
    if (unsupported.length) {
      score -= Math.min(2, unsupported.length);
      reasons.push("numbers not in facts: " + JSON.stringify(unsupported));
    }
    score = Math.max(1, Math.min(5, score));
    return {
      score: score,
      passed: score >= threshold,
      reasons: reasons.length ? reasons : ["grounded and complete"],
      backend: "mock-heuristic"
    };
  }

  function evaluateCase(variantName, suiteCase, threshold) {
    var run = runAgent(variantName, suiteCase.input);
    var goldenChecks = checkGolden(run.tool_calls, suiteCase.golden);
    var judge = mockJudge(suiteCase.input, suiteCase.reference || {}, run.output, threshold);
    var goldenOk = goldenChecks.every(function (c) { return c.passed; });
    var passed = goldenOk && judge.passed;
    return {
      case_id: suiteCase.id,
      input: suiteCase.input,
      passed: passed,
      golden_ok: goldenOk,
      judge: judge,
      tool_calls: run.tool_calls.map(function (c) { return c.name; }),
      tool_details: run.tool_calls,
      steps: run.steps,
      output: run.output,
      checks: goldenChecks.concat([{
        name: "judge",
        passed: judge.passed,
        detail: "score " + judge.score + " (threshold " + (threshold || 4) + "); " + judge.reasons.join("; "),
        source: "judge"
      }]),
      caught_by: (!passed
        ? (!goldenOk && !judge.passed ? "both" : (!goldenOk ? "golden" : "judge"))
        : null)
    };
  }

  function runSuite(variantName, suiteCases, threshold) {
    var cases = suiteCases.map(function (c) { return evaluateCase(variantName, c, threshold); });
    var passed = cases.filter(function (c) { return c.passed; }).length;
    return {
      variant: variantName,
      description: VARIANTS[variantName].description,
      passed: passed,
      n_cases: cases.length,
      gate_exit_code: passed === cases.length ? 0 : 1,
      cases: cases
    };
  }

  function compareToBaseline(candidate, baseline) {
    var baseFail = {};
    baseline.cases.forEach(function (c) { if (!c.passed) baseFail[c.case_id] = true; });
    var regressions = candidate.cases.filter(function (c) { return !c.passed && !baseFail[c.case_id]; }).map(function (c) { return c.case_id; });
    return { regressions: regressions };
  }

  root.AgentEvalDemo = {
    VARIANTS: VARIANTS,
    ORDERS: ORDERS,
    runAgent: runAgent,
    evaluateCase: evaluateCase,
    runSuite: runSuite,
    compareToBaseline: compareToBaseline,
    mockJudge: mockJudge
  };
})(typeof window !== "undefined" ? window : globalThis);
