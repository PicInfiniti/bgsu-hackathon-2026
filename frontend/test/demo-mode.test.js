import test from 'node:test';
import assert from 'node:assert/strict';
import { demoSignIn, resetMyDemo, DEMO_BANNER } from '../src/demo-mode.js';

const reply = (status, body) => async (url, init) => ({ ok: status < 300, status, json: async () => ({ ...body, url, method: init.method }) });

test('demo sign-in and "Reset my demo" call the server and pass on its message when refused', async () => {
  assert.deepEqual(await demoSignIn('coach', reply(200, { user: { role: 'coach' } })), { role: 'coach' });
  await assert.rejects(demoSignIn('coach', reply(503, { detail: 'The online demo is full right now. Please try again in a few minutes.' })), /full/);
  let called;
  assert.deepEqual(await resetMyDemo(async (url, init) => { called = [url, init.method]; return { ok: true, json: async () => ({ user: { role: 'player' } }) }; }), { role: 'player' });
  assert.deepEqual(called, ['/api/auth/demo/reset', 'POST']);
  await assert.rejects(resetMyDemo(reply(401, {})), /could not be reset/);
  assert.match(DEMO_BANNER, /made-up data/);
});

test('the online demo says its AI results are prepared, not live', async () => {
  const { DEMO_AI_LABEL } = await import('../src/demo-mode.js');
  assert.match(DEMO_BANNER, /prepared examples, not live AI/);
  assert.match(DEMO_AI_LABEL, /No live AI/);
});
