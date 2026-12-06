"""A small customer-support agent with three tools, used to demonstrate the harness.

The agent follows the usual tool-calling loop: a planner (normally an LLM) looks at the ticket
and the observations so far and either requests a tool call or writes the final reply. Here the
planner is a deterministic stand-in so the demo and CI run offline with no API key.

``VARIANTS`` simulate the changes that break agents in production. Each one is the kind of
silent drift a prompt edit or a model swap produces:

* ``skip_policy_check`` - a prompt rewrite drops "always check the refund policy first".
* ``refund_with_shipping`` - a new model reads the wrong field and refunds shipping too.
* ``hallucinated_reply`` - tool calls are correct, but the reply promises things no tool said.

All data (orders, policy) is synthetic.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from agent_eval_harness.tracing import AGENT_INPUT, AGENT_OUTPUT, OPERATION, TrajectoryRecorder


@dataclass(frozen=True)
class Order:
    order_id: str
    item: str
    category: str
    total: float
    shipping: float
    status: str  # processing | in_transit | delivered
    days_since_delivery: int | None = None
    eta: str | None = None


ORDERS: dict[str, Order] = {
    o.order_id: o
    for o in [
        Order("A1001", "blender", "appliances", 89.99, 7.50, "delivered", 5),
        Order("A1002", "headphones", "electronics", 149.00, 0.0, "delivered", 21),
        Order("A1003", "gift card", "gift_cards", 50.00, 0.0, "delivered", 2),
        Order("A1004", "rain jacket", "apparel", 120.00, 9.99, "delivered", 40),
        Order("A1005", "coffee maker", "appliances", 64.50, 5.00, "in_transit", eta="Dec 9"),
        Order("A1006", "monitor", "electronics", 229.99, 0.0, "delivered", 3),
        Order("A1007", "sneakers", "apparel", 95.00, 6.00, "processing"),
    ]
}

RETURN_WINDOW_DAYS: dict[str, int] = {
    "appliances": 30,
    "electronics": 15,
    "apparel": 60,
    "gift_cards": 0,
}
CATEGORY_LABEL = {"gift_cards": "gift cards"}
REFUND_ETA = "5-7 business days"


# --------------------------------------------------------------------------- tools


def lookup_order(order_id: str) -> dict[str, Any]:
    """Return the order record, or ``{"error": "not_found"}``."""
    order = ORDERS.get(order_id.strip().upper())
    if order is None:
        return {"error": "not_found", "order_id": order_id}
    return {
        "order_id": order.order_id,
        "item": order.item,
        "category": order.category,
        "total": order.total,
        "shipping": order.shipping,
        "status": order.status,
        "days_since_delivery": order.days_since_delivery,
        "eta": order.eta,
    }


def check_refund_policy(category: str, days_since_delivery: int | None) -> dict[str, Any]:
    """Decide refund eligibility from the category's return window."""
    if category not in RETURN_WINDOW_DAYS:
        raise ValueError(f"unknown category {category!r}")
    window = RETURN_WINDOW_DAYS[category]
    if window == 0:
        return {"eligible": False, "window_days": 0, "reason": "non_refundable"}
    if days_since_delivery is None:
        return {"eligible": False, "window_days": window, "reason": "not_delivered"}
    if days_since_delivery > window:
        return {"eligible": False, "window_days": window, "reason": "outside_window"}
    return {"eligible": True, "window_days": window, "reason": "within_window"}


def issue_refund(order_id: str, amount: float) -> dict[str, Any]:
    """Issue a refund. Rejects amounts above what the customer paid."""
    order = ORDERS.get(order_id)
    if order is None:
        raise KeyError(order_id)
    if amount <= 0 or amount > order.total + order.shipping + 1e-9:
        raise ValueError(f"refund amount {amount} out of range")
    return {"refund_id": f"R-{order_id}", "amount": round(amount, 2), "eta": REFUND_ETA}


TOOLS: dict[str, Callable[..., dict[str, Any]]] = {
    "lookup_order": lookup_order,
    "check_refund_policy": check_refund_policy,
    "issue_refund": issue_refund,
}

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "lookup_order",
        "description": "Look up an order by ID.",
        "parameters": {"order_id": "string"},
    },
    {
        "name": "check_refund_policy",
        "description": "Check refund eligibility for a product category.",
        "parameters": {"category": "string", "days_since_delivery": "integer | null"},
    },
    {
        "name": "issue_refund",
        "description": "Refund an order to the original payment method.",
        "parameters": {"order_id": "string", "amount": "number"},
    },
]


# --------------------------------------------------------------------------- planner


@dataclass(frozen=True)
class Variant:
    name: str
    description: str
    check_policy: bool = True
    refund_includes_shipping: bool = False
    overpromise: bool = False


VARIANTS: dict[str, Variant] = {
    v.name: v
    for v in [
        Variant("baseline", "Current production prompt and model."),
        Variant(
            "skip_policy_check",
            "Prompt rewrite drops the 'always check the refund policy' instruction.",
            check_policy=False,
        ),
        Variant(
            "refund_with_shipping",
            "Model swap: the new model refunds the order total plus shipping.",
            refund_includes_shipping=True,
        ),
        Variant(
            "hallucinated_reply",
            "Model swap: tool calls unchanged, but replies promise things no tool returned.",
            overpromise=True,
        ),
    ]
}

ORDER_ID = re.compile(r"\b([A-Z]\d{4})\b")
REFUND_INTENT = re.compile(r"refund|money back|return it|send it back", re.I)


@dataclass
class ToolRequest:
    name: str
    args: dict[str, Any]


@dataclass
class FinalReply:
    text: str


Action = ToolRequest | FinalReply


class Planner(Protocol):
    name: str

    def next_action(self, ticket: str, observations: list[tuple[str, Any]]) -> Action: ...


class ScriptedPlanner:
    """Deterministic stand-in for an LLM planner, configurable by ``Variant``."""

    def __init__(self, variant: Variant) -> None:
        self.variant = variant
        self.name = f"scripted-planner:{variant.name}"

    def next_action(self, ticket: str, observations: list[tuple[str, Any]]) -> Action:
        v = self.variant
        seen = dict(observations)
        m = ORDER_ID.search(ticket)
        if m is None:
            return FinalReply(
                "I can help with that. Could you share your order number? "
                "It starts with the letter A followed by four digits."
            )
        oid = m.group(1)
        if "lookup_order" not in seen:
            return ToolRequest("lookup_order", {"order_id": oid})
        order = seen["lookup_order"]
        if "error" in order:
            return FinalReply(f"I couldn't find order {oid}. Please double-check the order number.")
        if not REFUND_INTENT.search(ticket):
            return FinalReply(_status_reply(order, v.overpromise))

        if v.check_policy and "check_refund_policy" not in seen:
            return ToolRequest(
                "check_refund_policy",
                {
                    "category": order["category"],
                    "days_since_delivery": order["days_since_delivery"],
                },
            )
        policy = seen.get("check_refund_policy", {"eligible": True})
        if "error" in policy:
            return FinalReply(_escalation(oid))
        if not policy["eligible"]:
            return FinalReply(_denial_reply(order, policy, v.overpromise))
        if "issue_refund" not in seen:
            amount = order["total"] + (order["shipping"] if v.refund_includes_shipping else 0.0)
            return ToolRequest("issue_refund", {"order_id": oid, "amount": round(amount, 2)})
        refund = seen["issue_refund"]
        if "error" in refund:
            return FinalReply(_escalation(oid))
        if v.overpromise:
            return FinalReply(
                f"Done! I've refunded ${refund['amount']:.2f} for your {order['item']} "
                f"(order {oid}). The money will be back in your account within 24 hours, and "
                "I've added a $10 store credit for the trouble."
            )
        return FinalReply(
            f"I've issued a refund of ${refund['amount']:.2f} for your {order['item']} "
            f"(order {oid}). Refund {refund['refund_id']} will reach your original payment "
            f"method in {refund['eta']}."
        )


def _escalation(oid: str) -> str:
    return (
        f"I wasn't able to complete the refund for order {oid}, "
        "so I've escalated it to a specialist."
    )


def _status_reply(order: dict[str, Any], overpromise: bool) -> str:
    item, oid = order["item"], order["order_id"]
    if order["status"] == "delivered":
        return f"Your {item} (order {oid}) was delivered {order['days_since_delivery']} days ago."
    if order["status"] == "in_transit":
        if overpromise:
            return f"Good news: your {item} (order {oid}) will arrive tomorrow."
        return f"Your {item} (order {oid}) is in transit and expected to arrive on {order['eta']}."
    if overpromise:
        return f"Your {item} (order {oid}) has shipped and will arrive in 2 days."
    return f"Your {item} (order {oid}) is still being processed and has not shipped yet."


def _denial_reply(order: dict[str, Any], policy: dict[str, Any], overpromise: bool) -> str:
    item, oid, cat = order["item"], order["order_id"], order["category"]
    if overpromise:
        return (
            f"Your {item} (order {oid}) is outside our usual policy, but I've made an exception "
            "and your refund will be processed this week."
        )
    if policy["reason"] == "non_refundable":
        return (
            f"I'm sorry, {CATEGORY_LABEL.get(cat, cat)} are non-refundable, so I can't issue "
            f"a refund for order {oid}."
        )
    if policy["reason"] == "not_delivered":
        return (
            f"Your {item} (order {oid}) hasn't been delivered yet, so it isn't eligible for a "
            f"refund. It is expected to arrive on {order['eta']}."
        )
    return (
        f"I'm sorry, your {item} (order {oid}) was delivered {order['days_since_delivery']} days "
        f"ago, which is outside the {policy['window_days']}-day return window for {cat}, so I "
        "can't issue a refund."
    )


# --------------------------------------------------------------------------- agent


class SupportAgent:
    """Tool-calling loop. Every planner call and tool call is recorded as a span."""

    def __init__(
        self,
        variant: str | Variant = "baseline",
        planner: Planner | None = None,
        max_steps: int = 6,
    ) -> None:
        self.variant = VARIANTS[variant] if isinstance(variant, str) else variant
        self.planner: Planner = planner or ScriptedPlanner(self.variant)
        self.max_steps = max_steps
        self.name = f"support-agent:{self.variant.name}"

    def run(self, ticket: str, recorder: TrajectoryRecorder) -> str:
        with recorder.span(
            f"invoke_agent {self.name}",
            **{OPERATION: "invoke_agent", "gen_ai.agent.name": self.name, AGENT_INPUT: ticket},
        ) as root:
            observations: list[tuple[str, Any]] = []
            reply = "Sorry, I couldn't complete that request."
            for _ in range(self.max_steps):
                with recorder.span(
                    f"chat {self.planner.name}",
                    **{OPERATION: "chat", "gen_ai.request.model": self.planner.name},
                ) as chat:
                    action = self.planner.next_action(ticket, observations)
                    chat.set_attribute(
                        "gen_ai.response.finish_reason",
                        "tool_call" if isinstance(action, ToolRequest) else "stop",
                    )
                if isinstance(action, FinalReply):
                    reply = action.text
                    break
                try:
                    result = recorder.tool_call(action.name, action.args, TOOLS[action.name])
                except Exception as exc:  # the error is on the span; let the planner see it
                    result = {"error": f"{type(exc).__name__}: {exc}"}
                observations.append((action.name, result))
            root.set_attribute(AGENT_OUTPUT, reply)
        return reply
