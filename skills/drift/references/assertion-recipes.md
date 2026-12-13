# Assertion recipes

Observe values produced by the system under test. Avoid `sorted_ok = 1`,
`offset_ok = 1`, or `budget_ok = 1`: they hide what was measured and how it
failed. Use `bool` only when the observed domain value itself is binary.

| Need | Contract recipe | Counterexample to exercise |
|---|---|---|
| Fields agree | `then.child_dx = { peer = { eq = "then.parent_dx" } }`. Project both fields, even if the peer has no separate `then` clause. | Change one offset, not both. |
| Ordering matters, exact values do not | `then.draw_order = { len = { min = 2 }, series = { monotonic = "non_decreasing" } }`. Use `strictly_increasing` only when ties are invalid. | Reverse two unequal keys; also check a valid tie. |
| Numeric noise is acceptable | `then.scale = { eq = 0.5, tol = { abs = 1e-6 } }`. Pick the tolerance from measurement error or a domain limit, not a failing test. Use absolute tolerance near zero and relative tolerance for scale-dependent error. | Check just inside and outside the tolerance. |
| Enumerated outputs | Declare a string `enum` in the profile and use `then.color_space = { in = ["srgb", "display-p3"] }` to check the allowed set at runtime. | Supply a measured value outside the set. |
| Resource budget | `then.alloc_bytes = { eq = 0 }` for a no-allocation pass, or `{ max = 4096 }` for a bounded one. Capture the counter delta around the operation; keep setup and warm-up outside it. | Allocate one byte over the budget. |

Use schema `ptr` values to address real fields in nested observations. For
example, `alloc_bytes = { type = "int", ptr = "/metrics/alloc_bytes" }`
observes the byte count without flattening the payload in test code.

At a seam, run the real consumer against valid producer extrema and check
the consumer's actual output. Separately replay a corrupted producer
response and verify that the consumer detects or rejects it. A passing
boundary probe is not a mutant kill. Never feed an oracle its own
synthesized output as the observation.

Reuse a domain profile and add typed predicates or projections to it
when the vocabulary belongs there. Adding a predicate does not invalidate
`dr2b:` for contracts that don't use it: the behavior closure hashes the
schema and projections reached by the contract, including peer references.
Changing an inherited case or invariant is different; it can change what
existing contracts require. Use a new profile for a different domain, not
for one more measured field.
