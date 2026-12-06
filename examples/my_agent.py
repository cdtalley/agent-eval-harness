"""How to put your own agent under the harness.

Any object with a ``name`` and a ``run(ticket, recorder) -> str`` method works. Wrap the
agent's work in a root span, route each tool call through ``recorder.tool_call`` (or open your
own ``execute_tool`` spans with the same attributes), and set ``agent.output`` on the root.

    agent-eval run --agent examples.my_agent:build --suite support

This example wraps the bundled support agent's tools in a different control flow: it always
looks the order up and checks policy before deciding anything, even for status questions,
so the bundled suite flags the extra policy calls on status questions and the refunds it
never issues.
"""

from __future__ import annotations

import re

from agent_eval_harness.demo_agent import TOOLS
from agent_eval_harness.tracing import AGENT_INPUT, AGENT_OUTPUT, OPERATION, TrajectoryRecorder


class EagerPolicyAgent:
    name = "eager-policy-agent"

    def run(self, ticket: str, recorder: TrajectoryRecorder) -> str:
        with recorder.span(
            f"invoke_agent {self.name}", **{OPERATION: "invoke_agent", AGENT_INPUT: ticket}
        ) as root:
            m = re.search(r"\b([A-Z]\d{4})\b", ticket)
            if m is None:
                reply = "Could you share your order number?"
            else:
                order = recorder.tool_call(
                    "lookup_order", {"order_id": m.group(1)}, TOOLS["lookup_order"]
                )
                if "error" in order:
                    reply = f"I couldn't find order {m.group(1)}."
                else:
                    policy = recorder.tool_call(
                        "check_refund_policy",
                        {
                            "category": order["category"],
                            "days_since_delivery": order["days_since_delivery"],
                        },
                        TOOLS["check_refund_policy"],
                    )
                    reply = f"Order {order['order_id']} is {order['status']}; refund eligible: " + (
                        "yes" if policy["eligible"] else "no"
                    )
            root.set_attribute(AGENT_OUTPUT, reply)
        return reply


def build() -> EagerPolicyAgent:
    return EagerPolicyAgent()
