# @rad-ox/drift-bridge

Zero-dependency MIT JavaScript and TypeScript test bridge for [DRIFT](https://github.com/rad-ox/drift) 0.3 behaviour contracts.

- **Zero runtime dependencies**: Node.js built-ins only (Node.js 18+; 24 LTS recommended).
- **Native ESM + TypeScript**: ships `drift.mjs` and bundled declarations `drift.d.mts` via `package.json` `exports`.
- **Test-runner agnostic**: works with `node --test`, Vitest, and Jest.
- **Deterministic proof artifacts**: reads compiled contract views from `DRIFT_RESOLVED` and writes per-process `.jsonl` proof shards, `.meta.json` discovery sidecars, and bounded `drift.observation/1` projection records to `DRIFT_EVENTS`.

## Installation

Install as a dev dependency from npm:

```bash
npm install -D @rad-ox/drift-bridge
```

For air-gapped or offline repositories, you can also vendor the deterministic tarball shipped in each [DRIFT GitHub Release](https://github.com/rad-ox/drift/releases):

```bash
npm install -D ./vendor/drift-bridge-<version>.tgz
```

## Usage

### Node.js built-in test runner (`node --test`)

```js
import { test } from 'node:test';
import { runDriftCase } from '@rad-ox/drift-bridge';

test('returns existing item', async () => {
  await runDriftCase(
    { contract: 'item-get', test: 'items.test.mjs#returns_existing_item', cases: ['found'], level: 'http', strictWhen: true },
    async (d) => {
      const res = await send(d.when('found', 'request'));
      await d.check('found', { status: res.status, name: res.body.name });
    },
  );
});
```

On Node.js 20.16+ / 22.6+, you can pass the `node:test` context `t` instead of an explicit `test` identifier.

### Vitest or Jest (JavaScript / TypeScript)

Pass an explicit `test` identifier instead of the `node:test` context `t`:

```ts
import { expect, it } from 'vitest';
import { runDriftCase, type DriftContext } from '@rad-ox/drift-bridge';

it('returns existing item', async () => {
  await runDriftCase(
    { contract: 'item-get', test: 'items.test.ts#returns_existing_item', cases: ['found'], level: 'http' },
    async (d: DriftContext) => {
      const res = await send(d.when('found', 'request'));
      expect(res.status).toBe(200);
      await d.check('found', { status: res.status, name: res.body.name });
    },
  );
});
```

## Running the Proof Gate

Export resolved contract views, run your test suite, and verify the proof gate:

```bash
drift show .drift/contracts --as json --out .drift/resolved
DRIFT_RESOLVED=.drift/resolved DRIFT_EVENTS=.drift/events node --test
drift gate .drift/contracts --events .drift/events
```

Or run in one command via `drift run`:

```bash
drift run --events .drift/events --gate -- node --test
```

You can also cross-verify emitted proof events without the native CLI using the standalone MIT verifier (`pip install drift-verify`):

```bash
drift-verify .drift/contracts --config .drift/config.toml --events .drift/events
```

## Documentation

- [DRIFT Repository](https://github.com/rad-ox/drift)
- [Polyglot Bridges & Observation Protocol](https://github.com/rad-ox/drift/blob/main/docs/bridges.md)
- [DRIFT Practical Guide](https://github.com/rad-ox/drift/blob/main/docs/GUIDE.md)
- [Installation Guide](https://github.com/rad-ox/drift/blob/main/docs/INSTALL.md)
- [Issue Tracker](https://github.com/rad-ox/drift/issues)

## License

Licensed under the [MIT License](https://github.com/rad-ox/drift/blob/main/LICENSE).
