import assert from 'node:assert/strict';
import test from 'node:test';

// player-app.js imports .scss, which node can't load: test its pure helpers by reading them out.
const src = await import('node:fs').then(fs => fs.readFileSync(new URL('../src/player-app.js', import.meta.url), 'utf8'));
const body = src.replace(/^import .*$/gm, '').replace(/^export /gm, '');
const { homeworkStatus, groupByDay, PLAYER_PAGES } = new Function(`${body}; return { homeworkStatus, groupByDay, PLAYER_PAGES };`)();

test('homework status is worked out from dates', () => {
  assert.equal(homeworkStatus({ completed: true, due_date: '2026-01-01' }, '2026-11-24'), 'done');
  assert.equal(homeworkStatus({ due_date: '2026-11-20' }, '2026-11-24'), 'late');
  assert.equal(homeworkStatus({ due_date: '2026-11-26' }, '2026-11-24'), 'soon');
  assert.equal(homeworkStatus({ due_date: '2026-12-20' }, '2026-11-24'), 'open');
  assert.equal(homeworkStatus({ due_date: null }, '2026-11-24'), 'open');
});

test('calendar groups events by day in order, and the player menu has no coach tools', () => {
  const days = groupByDay([{ start_at: '2026-11-26T15:00', title: 'B' }, { start_at: '2026-11-25T09:00', title: 'A' }, { start_at: '2026-11-26T08:00', title: 'C' }]);
  assert.deepEqual(days.map(([d, list]) => [d, list.map(e => e.title)]), [['2026-11-25', ['A']], ['2026-11-26', ['C', 'B']]]);
  const pages = PLAYER_PAGES.map(([id]) => id);
  assert.deepEqual(pages, ['home', 'homework', 'calendar', 'notes', 'film', 'strategy', 'chat', 'health', 'settings']);
  for (const coachOnly of ['players', 'assistant', 'team', 'meetings']) assert.ok(!pages.includes(coachOnly));
});
