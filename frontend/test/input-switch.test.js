import assert from 'node:assert/strict';
import test from 'node:test';
import { INPUT_MODES, switchHtml, shortcutMode, readMode, rememberMode } from '../src/input-switch.js';

test('switcher: Type | Voice | Pen | Photo in that order, each with a label and a shortcut', () => {
  assert.deepEqual(INPUT_MODES.map(m => m.id), ['type', 'voice', 'pen', 'photo']);
  const html = switchHtml('type');
  assert.equal((html.match(/data-input=/g) || []).length, 4);
  assert.match(html, /aria-label="Voice: tap to start recording \(Alt\+2\)"/);
  assert.match(html, /data-input="type"[^>]*aria-selected="true"/);
});

test('switcher: recording is red with a timer; unavailable modes say so', () => {
  const rec = switchHtml('voice', { recording: true, timer: '0:07' });
  assert.match(rec, /class="input-mode recording"/); assert.match(rec, /Stop recording \(0:07\)/); assert.match(rec, />0:07</);
  const noVoice = switchHtml('type', { voiceSupported: false, off: { pen: true } });
  assert.match(noVoice, /Voice: not available here/); assert.match(noVoice, /Pen: not available here/);
});

test('shortcuts: Alt+1..4 only', () => {
  assert.equal(shortcutMode({ altKey: true, code: 'Digit2', key: '2' }), 'voice');
  assert.equal(shortcutMode({ altKey: true, key: '4' }), 'photo');
  assert.equal(shortcutMode({ altKey: false, key: '1' }), null);
  assert.equal(shortcutMode({ altKey: true, ctrlKey: true, key: '1' }), null);
  assert.equal(shortcutMode({ altKey: true, key: '5' }), null);
});

test('the last mode is remembered, and bad or missing storage falls back to Type', () => {
  const m = new Map(); const storage = { getItem: k => m.get(k) ?? null, setItem: (k, v) => m.set(k, v) };
  assert.equal(readMode(storage), 'type');
  rememberMode(storage, 'pen'); assert.equal(readMode(storage), 'pen');
  m.set('falcon.noteInput.v1', 'fax'); assert.equal(readMode(storage), 'type');
  assert.equal(readMode({ getItem() { throw Error('off'); } }), 'type');
  assert.doesNotThrow(() => rememberMode(null, 'voice'));
});
