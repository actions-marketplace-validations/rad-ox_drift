# HTTP Lab: Declared Promises vs. Observed Fields (`hello-js`)

This minimal Node.js example binds [`server.mjs`](server.mjs) and [`server.test.mjs`](server.test.mjs) to the approved contract [`.drift/contracts/item-get.toml`](.drift/contracts/item-get.toml).

## What the Contract Promises vs. What the Test Measures

The contract declares three cases (`found`, `not-found`, `bad-id`) with `writes = []` and checks:

- `found`: `then.status = 200`, `then.name = "lamp"`
- `not-found`: `then.status = 404`, `then.error = "item not found"`
- `bad-id`: `then.status = 400`, `then.error = "id must be a positive integer"`

Without extra assertions, three server regressions could slip past `verified` while leaving the contract satisfied:

1. **Wrong `id` in response body** (`GET /items/1` returns `{"id":"2","name":"lamp"}`) — caught by `assert.equal(found.body.id, '1')`.
2. **Destructive read** (`GET /items/1` returns `200` once and deletes the item so a second `GET` returns `404`) — caught by the second `GET /items/1` readback assertion (`status === 200` and identical body). Note that a repeat read is only a **partial** check for `writes = []`: identical HTTP responses do not exclude unseen persistent side effects.
3. **Zero accepted by parser** (`GET /items/0` returns `404` instead of `400`) — caught by `GET /items/0` expecting HTTP `400`.

These three checks run in `server.test.mjs` without altering the sealed contract digests (`dr2b:` / `dr2a:`). Promoting `id` or `/items/0` into binding contract predicates is an explicit owner decision (`drift approve`).

## Inspecting Observed Fields and `writes = []` State Gaps

Run the test and inspect what was actually observed alongside the contract's `then.*` predicates:

```bash
# Run with native CLI (exports views, runs node --test, and explains observed fields + writes=[] gap)
drift run -- node --test server.test.mjs
drift gate .drift/contracts --events .drift-work/events --explain
drift review .drift/contracts --events .drift-work/events --as md

# Or inspect the same proof events offline with the MIT verifier
python3 ../../scripts/drift_verify.py .drift/contracts \
  --config .drift/config.toml --events .drift-work/events --json
```

When a case declares `writes = []` without an explicit `frame.writes` before/after measurement, `drift gate --explain`, `drift review --events`, and `drift_verify.py --json` flag the persistent-state gap explicitly instead of implying full mutation proof.
