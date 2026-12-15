// Speaker grouping in the Voice tab, end to end in a real browser: a synthetic meeting (no real voices) is played
// into the page through the browser's fake microphone; the page records it, the worker runs the real models, and
// transcript lines get voice groups that the coach then names. Only the browser's speech-to-text is replaced (it
// needs Google's or Microsoft's service): a stand-in emits one line per turn at the meeting's real times.
// Needs: scripts/get_speaker_models.py, then npm run build, and SPEAKER_WAV=<meeting.wav> with <meeting.rttm> beside it.
// Without SPEAKER_WAV it is skipped. Never point it at a recording of real people unless they agreed.
import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { readFileSync, existsSync } from 'node:fs';
import { signIn, openView, COACH } from './helpers.js';

const WAV = process.env.SPEAKER_WAV;
const turns = WAV && existsSync(WAV.replace(/\.wav$/, '.rttm'))
  ? readFileSync(WAV.replace(/\.wav$/, '.rttm'), 'utf8').trim().split('\n').map(l => l.split(/\s+/)).map(p => ({ start: +p[3], end: +p[3] + +p[4], who: p[7] }))
  : [];
const duration = turns.length ? Math.max(...turns.map(t => t.end)) : 0;

test.skip(!WAV || !turns.length, 'Set SPEAKER_WAV to a synthetic meeting .wav with its .rttm beside it.');
test.use({
  permissions: ['microphone'],
  launchOptions: { args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', `--use-file-for-fake-audio-capture=${WAV}%noloop`] },
});

test('voice groups are computed on this device, named by the coach, and saved without voice data', async ({ page }) => {
  test.setTimeout((duration + 120) * 1000);
  const manifest = await page.request.get('/speaker-models/manifest.json');
  test.skip(!manifest.ok(), 'Speaker models are not set up (scripts/get_speaker_models.py).');
  // Stand-in speech-to-text: one interim result at each turn's start and the final text at its end.
  await page.addInitScript((script) => {
    class FakeRecognition {
      start() {
        if (this.timers) return;   // restarts after silence are not needed
        const results = [];
        const emit = (text, isFinal) => {
          const r = [{ transcript: text }]; r.isFinal = isFinal;
          const list = isFinal ? [...results, r] : [...results, r];
          if (isFinal) results.push(r);
          this.onresult?.({ resultIndex: results.length - (isFinal ? 1 : 0), results: list });
        };
        this.timers = script.flatMap((t, i) => [setTimeout(() => emit(`line ${i + 1}`, false), t.start * 1000), setTimeout(() => emit(`line ${i + 1}`, true), t.end * 1000 + 300)]);
      }
      stop() { this.timers?.forEach(clearTimeout); setTimeout(() => this.onend?.(), 50); }
    }
    window.SpeechRecognition = FakeRecognition; window.webkitSpeechRecognition = FakeRecognition;
  }, turns.map(({ start, end }) => ({ start, end })));
  const offSite = [];
  const origin = new URL(test.info().project.use.baseURL || 'http://127.0.0.1:8020').origin;
  page.on('request', r => { if (!r.url().startsWith(origin) && !r.url().startsWith('data:') && !r.url().startsWith('blob:')) offSite.push(r.url()); });

  await signIn(page, COACH);
  await openView(page, 'desk');
  // First time: Voice starts at once; the coach stops, turns grouping on, and from then on Voice waits for consent.
  await page.locator('[data-input="voice"]').first().click();
  const box = page.locator('[data-group-opt]');
  await expect(box).toBeVisible();
  await page.locator('[data-mic]').click();
  await box.locator('[data-group-on]').check();
  await page.reload(); await openView(page, 'desk');
  await page.locator('[data-input="voice"]').first().click();
  await expect(page.locator('[data-mic]')).toHaveAttribute('aria-pressed', 'false');   // waits for consent
  await expect(box.locator('[data-group-consent]')).toBeFocused();
  await box.locator('[data-group-consent]').check();
  await page.locator('[data-mic]').click();
  await expect(page.locator('[data-mic]')).toHaveAttribute('aria-pressed', 'true');
  await page.waitForTimeout((duration + 1.5) * 1000);
  await page.locator('[data-mic]').click();

  const names = page.locator('[data-group-names]');
  await expect(names).toBeVisible({ timeout: 90_000 });
  const got = await page.locator('[data-line-who]').evaluateAll(sel => sel.map(s => s.selectedOptions[0]?.textContent));
  const truth = turns.map(t => t.who);
  expect(got.length).toBe(truth.length);
  // Score lines: map each group to the person it mostly holds.
  const groups = [...new Set(got)], byGroup = new Map(groups.map(g => [g, new Map()]));
  got.forEach((g, i) => byGroup.get(g).set(truth[i], (byGroup.get(g).get(truth[i]) || 0) + 1));
  const right = [...byGroup.values()].reduce((a, m) => a + Math.max(...m.values()), 0);
  console.log(`speaker grouping: ${groups.length} groups for ${new Set(truth).size} people; ${right}/${truth.length} lines in the right group`);
  expect(groups.length).toBe(new Set(truth).size);
  expect(right / truth.length).toBeGreaterThanOrEqual(0.8);   // a regression guard; measured results are in docs/testing.md
  await expect(page.locator('[data-check] .tag-src').first()).toHaveText('grouped on this device');
  const { violations } = await new AxeBuilder({ page }).include('[data-check]').include('[data-group-opt]').withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  expect(violations.filter(v => ['serious', 'critical'].includes(v.impact)).map(v => `${v.id}: ${v.nodes.map(n => n.target.join(' ')).join(' | ')}`)).toEqual([]);

  // The coach names Speaker 1 "Coach"; its lines change, and a hand-picked line stays the coach's own tag.
  await names.locator('[data-name-group="0"]').selectOption({ label: 'Coach' });
  await expect(page.locator('[data-check] .tag-src').first()).toHaveText('grouped on this device · named by coach');
  await page.locator('[data-lines-use]').click();
  await page.fill('#ne-title', `Grouped meeting ${Date.now()}`);
  const saved = page.waitForResponse(r => r.url().includes('/api/notes') && r.request().method() !== 'GET');
  await page.click('[data-save]');
  const note = await (await saved).json();
  const segs = note.segments || note.note?.segments || [];
  expect(segs.length).toBe(truth.length);
  expect(new Set(segs.map(s => s.source))).toEqual(new Set(['coach_named_group', 'device_group'].filter(s => segs.some(x => x.source === s))));
  expect(segs.every(s => Object.keys(s).every(k => ['speaker_label', 'player_id', 'start_ms', 'end_ms', 'text', 'source'].includes(k)))).toBe(true);
  expect(offSite).toEqual([]);   // nothing went to another site (the real dictation is the browser's own service)
});
