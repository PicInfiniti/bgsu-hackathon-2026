import assert from 'node:assert/strict';
import test from 'node:test';
import { signInRequest } from '../src/login-page.js';
import { audienceLabel } from '../src/team-page.js';

test('sign in sends the chosen role; a first-time player with a code joins instead', () => {
  assert.deepEqual(signInRequest({ role: 'coach', email: ' coach@bgsu.edu ', password: 'pw', code: 'FALCON-AAAA' }),
    { path: '/api/auth/login', body: { email: 'coach@bgsu.edu', password: 'pw', role: 'coach' } });
  assert.deepEqual(signInRequest({ role: 'player', email: 'p@bgsu.edu', password: 'pw', code: '' }).path, '/api/auth/login');
  assert.deepEqual(signInRequest({ role: 'player', email: 'p@bgsu.edu', password: 'pw', code: ' falcon-7q2k ' }),
    { path: '/api/auth/join', body: { email: 'p@bgsu.edu', password: 'pw', code: 'FALCON-7Q2K' } });
  assert.equal(signInRequest({ role: 'anything', email: 'x', password: 'y' }).body.role, 'coach');
});

test('share audiences read plainly for the coach', () => {
  assert.equal(audienceLabel(null), 'Not shared');
  assert.equal(audienceLabel('team'), 'Whole team');
  assert.equal(audienceLabel(['p02'], { p02: 'Jordan Ellis' }), 'Jordan Ellis');
  assert.equal(audienceLabel(['p02', 'p06']), '2 players');
});
