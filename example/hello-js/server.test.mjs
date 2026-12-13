import assert from 'node:assert/strict';
import fs from 'node:fs';
import { test } from 'node:test';
import { createItemServer } from './server.mjs';

const localBridge = new URL('./bridges/drift.mjs', import.meta.url);
const sharedBridge = new URL('../../bridges/drift.mjs', import.meta.url);
const { runDriftCase } = await import(fs.existsSync(localBridge) ? localBridge : sharedBridge);

async function sendRequest(base, rawRequest) {
  const [, reqPath] = rawRequest.split(' ');
  const res = await fetch(`${base}${reqPath}`);
  const body = await res.json();
  return { status: res.status, body };
}

test('GET /items/{id} satisfies item-get contract', async (t) => {
  const server = createItemServer();
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    await runDriftCase(
      { contract: 'item-get', t, cases: ['found', 'not-found', 'bad-id'], level: 'http' },
      async (d) => {
        const found = await sendRequest(base, d.when('found', 'request'));
        // 1. Body id check (detects wrong id returned for /items/1)
        assert.equal(found.body.id, '1');
        // 2. Second GET readback (partial check for writes = [] — catches destructive reads,
        //    though identical responses cannot rule out unseen side effects)
        const foundRepeat = await sendRequest(base, d.when('found', 'request'));
        assert.equal(foundRepeat.status, 200);
        assert.deepEqual(foundRepeat.body, found.body);
        // 3. Boundary check on /items/0 (catches parser accepting 0 as a positive integer)
        const zero = await sendRequest(base, 'GET /items/0');
        assert.equal(zero.status, 400);
        await d.check('found', { status: found.status, name: found.body.name });

        const missing = await sendRequest(base, d.when('not-found', 'request'));
        await d.check('not-found', { status: missing.status, error: missing.body.error });

        const invalid = await sendRequest(base, d.when('bad-id', 'request'));
        await d.check('bad-id', { status: invalid.status, error: invalid.body.error });
      },
    );
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
});
