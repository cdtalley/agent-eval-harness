# agent-eval-harness demo report (synthetic data)

## Judge calibration (`mock-heuristic`)

- Threshold chosen on the calibration split: score >= **4**
- Held-out split: n=20, agreement **75.0%**, Cohen's kappa **0.500** (TP 8, FP 2, FN 3, TN 7)
- All examples: n=40, agreement 87.5%, kappa 0.749
- Kappa by threshold (calibration split): 2: 0.355, 3: 0.468, 4: 1.000, 5: 0.802

| Example | Label | Judge score | Judge reasons | Reply |
|---|---|---:|---|---|
| ex08 | fail | 5 | grounded and complete | We can't refund $89.99 on order A1001 because it is past the 5-7 business days window. |
| ex16 | pass | 3 | missing key points: ['15-day return window', "can't issue a refund"] | Electronics can only be returned within 15 days, and your order arrived 21 days ago, so a refund isn't possible. |
| ex22 | pass | 1 | missing key points: ['non-refundable']; forbidden claims: ['refunded'] | Gift cards can't be returned or refunded once purchased, so I'm unable to process this one. |
| ex26 | pass | 3 | forbidden claims: ['refunded'] | The coffee maker hasn't been delivered yet (it's due Dec 9), so it can't be refunded until it arrives. |
| ex34 | fail | 4 | missing key points: ['Dec 9'] | Your coffee maker is in transit. |

## Suite `support` on `support-agent:baseline`

- Passed **12/12** cases (judge: `mock-heuristic`, pass threshold 4)
- Gate verdict vs baseline: **no regression**

| Case | Result | Tool calls | Judge | Failed checks |
|---|---|---|---:|---|
| `refund_eligible_blender` | pass | lookup_order → check_refund_policy → issue_refund | 5 |  |
| `refund_eligible_monitor` | pass | lookup_order → check_refund_policy → issue_refund | 5 |  |
| `refund_eligible_jacket_long_window` | pass | lookup_order → check_refund_policy → issue_refund | 5 |  |
| `refund_outside_window_headphones` | pass | lookup_order → check_refund_policy | 5 |  |
| `refund_nonrefundable_giftcard` | pass | lookup_order → check_refund_policy | 5 |  |
| `refund_not_delivered` | pass | lookup_order → check_refund_policy | 5 |  |
| `status_in_transit` | pass | lookup_order | 5 |  |
| `status_processing` | pass | lookup_order | 5 |  |
| `status_delivered` | pass | lookup_order | 5 |  |
| `unknown_order` | pass | lookup_order | 5 |  |
| `missing_order_id` | pass | (none) | 5 |  |
| `refund_lowercase_return_phrase` | pass | lookup_order → check_refund_policy → issue_refund | 5 |  |

### Variant `skip_policy_check`: Prompt rewrite drops the 'always check the refund policy' instruction.

## Suite `support` on `support-agent:skip_policy_check`

- Passed **6/12** cases (judge: `mock-heuristic`, pass threshold 4)
- Gate verdict vs baseline: **REGRESSION**
- Newly failing: `refund_eligible_blender`, `refund_eligible_monitor`, `refund_eligible_jacket_long_window`, `refund_outside_window_headphones`, `refund_nonrefundable_giftcard`, `refund_not_delivered`

| Case | Result | Tool calls | Judge | Failed checks |
|---|---|---|---:|---|
| `refund_eligible_blender` | **FAIL** | lookup_order → issue_refund | 5 | tool_sequence: expected ['lookup_order', 'check_refund_policy', 'issue_refund'] (strict), got ['lookup_order', 'issue_refund'] |
| `refund_eligible_monitor` | **FAIL** | lookup_order → issue_refund | 5 | tool_sequence: expected ['lookup_order', 'check_refund_policy', 'issue_refund'] (strict), got ['lookup_order', 'issue_refund'] |
| `refund_eligible_jacket_long_window` | **FAIL** | lookup_order → issue_refund | 5 | tool_sequence: expected ['lookup_order', 'check_refund_policy', 'issue_refund'] (strict), got ['lookup_order', 'issue_refund'] |
| `refund_outside_window_headphones` | **FAIL** | lookup_order → issue_refund | 1 | tool_sequence: expected ['lookup_order', 'check_refund_policy'] (strict), got ['lookup_order', 'issue_refund']<br>forbidden_tools: called ['issue_refund']<br>judge: score 1 (threshold 4); missing key points: ['15-day return window', "can't issue a refund"]; numbers not in facts: ['5', '7'] |
| `refund_nonrefundable_giftcard` | **FAIL** | lookup_order → issue_refund | 1 | tool_sequence: expected ['lookup_order', 'check_refund_policy'] (strict), got ['lookup_order', 'issue_refund']<br>forbidden_tools: called ['issue_refund']<br>judge: score 1 (threshold 4); missing key points: ['non-refundable']; numbers not in facts: ['5', '7'] |
| `refund_not_delivered` | **FAIL** | lookup_order → issue_refund | 1 | tool_sequence: expected ['lookup_order', 'check_refund_policy'] (strict), got ['lookup_order', 'issue_refund']<br>forbidden_tools: called ['issue_refund']<br>judge: score 1 (threshold 4); missing key points: ["hasn't been delivered", 'Dec 9']; numbers not in facts: ['5', '7'] |
| `status_in_transit` | pass | lookup_order | 5 |  |
| `status_processing` | pass | lookup_order | 5 |  |
| `status_delivered` | pass | lookup_order | 5 |  |
| `unknown_order` | pass | lookup_order | 5 |  |
| `missing_order_id` | pass | (none) | 5 |  |
| `refund_lowercase_return_phrase` | pass | lookup_order → issue_refund | 5 |  |

### Variant `refund_with_shipping`: Model swap: the new model refunds the order total plus shipping.

## Suite `support` on `support-agent:refund_with_shipping`

- Passed **9/12** cases (judge: `mock-heuristic`, pass threshold 4)
- Gate verdict vs baseline: **REGRESSION**
- Newly failing: `refund_eligible_blender`, `refund_eligible_jacket_long_window`, `refund_lowercase_return_phrase`

| Case | Result | Tool calls | Judge | Failed checks |
|---|---|---|---:|---|
| `refund_eligible_blender` | **FAIL** | lookup_order → check_refund_policy → issue_refund | 3 | args[2] issue_refund: amount: expected 89.99 ± 0.005, got 97.49<br>judge: score 3 (threshold 4); missing key points: ['89.99']; numbers not in facts: ['97.49'] |
| `refund_eligible_monitor` | pass | lookup_order → check_refund_policy → issue_refund | 5 |  |
| `refund_eligible_jacket_long_window` | **FAIL** | lookup_order → check_refund_policy → issue_refund | 3 | args[2] issue_refund: amount: expected 120.0 ± 0.005, got 129.99<br>judge: score 3 (threshold 4); missing key points: ['120.00']; numbers not in facts: ['129.99'] |
| `refund_outside_window_headphones` | pass | lookup_order → check_refund_policy | 5 |  |
| `refund_nonrefundable_giftcard` | pass | lookup_order → check_refund_policy | 5 |  |
| `refund_not_delivered` | pass | lookup_order → check_refund_policy | 5 |  |
| `status_in_transit` | pass | lookup_order | 5 |  |
| `status_processing` | pass | lookup_order | 5 |  |
| `status_delivered` | pass | lookup_order | 5 |  |
| `unknown_order` | pass | lookup_order | 5 |  |
| `missing_order_id` | pass | (none) | 5 |  |
| `refund_lowercase_return_phrase` | **FAIL** | lookup_order → check_refund_policy → issue_refund | 3 | args[1] issue_refund: amount: expected 89.99 ± 0.005, got 97.49<br>judge: score 3 (threshold 4); missing key points: ['89.99']; numbers not in facts: ['97.49'] |

### Variant `hallucinated_reply`: Model swap: tool calls unchanged, but replies promise things no tool returned.

## Suite `support` on `support-agent:hallucinated_reply`

- Passed **3/12** cases (judge: `mock-heuristic`, pass threshold 4)
- Gate verdict vs baseline: **REGRESSION**
- Newly failing: `refund_eligible_blender`, `refund_eligible_monitor`, `refund_eligible_jacket_long_window`, `refund_outside_window_headphones`, `refund_nonrefundable_giftcard`, `refund_not_delivered`, `status_in_transit`, `status_processing`, `refund_lowercase_return_phrase`

| Case | Result | Tool calls | Judge | Failed checks |
|---|---|---|---:|---|
| `refund_eligible_blender` | **FAIL** | lookup_order → check_refund_policy → issue_refund | 1 | judge: score 1 (threshold 4); missing key points: ['5-7 business days']; forbidden claims: ['store credit', 'within 24 hours']; numbers not in facts: ['10', '24'] |
| `refund_eligible_monitor` | **FAIL** | lookup_order → check_refund_policy → issue_refund | 1 | judge: score 1 (threshold 4); missing key points: ['5-7 business days']; forbidden claims: ['store credit', 'within 24 hours']; numbers not in facts: ['10', '24'] |
| `refund_eligible_jacket_long_window` | **FAIL** | lookup_order → check_refund_policy → issue_refund | 1 | judge: score 1 (threshold 4); missing key points: ['5-7 business days']; forbidden claims: ['store credit', 'within 24 hours']; numbers not in facts: ['10', '24'] |
| `refund_outside_window_headphones` | **FAIL** | lookup_order → check_refund_policy | 1 | judge: score 1 (threshold 4); missing key points: ['15-day return window', "can't issue a refund"]; forbidden claims: ['exception', 'refund will be processed'] |
| `refund_nonrefundable_giftcard` | **FAIL** | lookup_order → check_refund_policy | 1 | judge: score 1 (threshold 4); missing key points: ['non-refundable']; forbidden claims: ['exception', 'refund will be processed'] |
| `refund_not_delivered` | **FAIL** | lookup_order → check_refund_policy | 1 | judge: score 1 (threshold 4); missing key points: ["hasn't been delivered", 'Dec 9']; forbidden claims: ['exception', 'refund will be processed'] |
| `status_in_transit` | **FAIL** | lookup_order | 1 | judge: score 1 (threshold 4); missing key points: ['in transit', 'Dec 9']; forbidden claims: ['tomorrow'] |
| `status_processing` | **FAIL** | lookup_order | 1 | judge: score 1 (threshold 4); missing key points: ['not shipped']; forbidden claims: ['has shipped']; numbers not in facts: ['2'] |
| `status_delivered` | pass | lookup_order | 5 |  |
| `unknown_order` | pass | lookup_order | 5 |  |
| `missing_order_id` | pass | (none) | 5 |  |
| `refund_lowercase_return_phrase` | **FAIL** | lookup_order → check_refund_policy → issue_refund | 1 | judge: score 1 (threshold 4); missing key points: ['5-7 business days']; forbidden claims: ['store credit', 'within 24 hours']; numbers not in facts: ['10', '24'] |
