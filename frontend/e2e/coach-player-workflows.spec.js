// Coach and player workflows in the browser, on the synthetic demo team (see docs/features.md for the list).
import { test, expect } from '@playwright/test';
import { signIn, openView, api, COACH, PLAYER } from './helpers.js';

const stamp = Date.now().toString(36);

async function asCoach(browser) { const p = await (await browser.newContext()).newPage(); await signIn(p, COACH); return p; }
async function asPlayer(browser) { const p = await (await browser.newContext()).newPage(); await signIn(p, PLAYER, 'player'); return p; }

test('roster: the coach adds a player and finds them in the roster', async ({ browser }) => {
  const coach = await asCoach(browser);
  await openView(coach, 'players');
  await coach.click('#add-player');
  const form = coach.locator('form:has([name=first_name])');
  await form.locator('[name=first_name]').fill('Kendall');
  await form.locator('[name=last_name]').fill('Brightwater');
  await form.locator('[name=number]').fill('47');
  await form.locator('[name=position]').selectOption('LB');
  await form.locator('[type=submit]').click();
  await coach.fill('#player-search', 'Brightwater');
  await expect(coach.locator('#players')).toContainText('Kendall Brightwater');
});

test('schedule: an event the coach adds shows in the player calendar', async ({ browser }) => {
  const coach = await asCoach(browser);
  const day = new Date(Date.now() + 2 * 86400e3).toISOString().slice(0, 10);
  const r = await api(coach, '/api/events', { title: `Film review ${stamp}`, type: 'film', start_at: `${day}T15:30`, duration_min: 60, location: 'Team room' });
  expect(r.status, JSON.stringify(r.data)).toBe(201);
  await openView(coach, 'schedule');
  await coach.fill('[data-search]', stamp);
  await expect(coach.locator('#schedule')).toContainText(`Film review ${stamp}`);
  const player = await asPlayer(browser);
  await player.click('nav [data-page="calendar"]');
  await expect(player.locator('main')).toContainText(`Film review ${stamp}`);
});

test('chat: the coach messages a player, who sees it', async ({ browser }) => {
  const coach = await asCoach(browser);
  await openView(coach, 'chat');
  await coach.click('[data-open]:has-text("Jordan Ellis")');
  await coach.fill('#chat-text', `Watch the slant cut-up ${stamp}`);
  await coach.keyboard.press('Enter');
  await expect(coach.locator('#chat')).toContainText(`Watch the slant cut-up ${stamp}`);
  const player = await asPlayer(browser);
  await player.click('nav [data-page="chat"]');
  await player.click('[data-open]:has-text("Coach")');
  await expect(player.locator('main')).toContainText(`Watch the slant cut-up ${stamp}`);
});

test('homework board: the coach marks homework done', async ({ browser }) => {
  const coach = await asCoach(browser);
  await openView(coach, 'tasks');
  const open = coach.locator('#tasks button:has-text("Mark done"):visible');
  await expect(open.first()).toBeVisible();
  const before = await open.count();
  await open.first().click();
  await expect(open).toHaveCount(before - 1);
});

test('film and strategy sharing: a player sees only what the coach shares', async ({ browser }) => {
  const coach = await asCoach(browser);
  const film = await api(coach, '/api/films', { title: `Red zone cut-up ${stamp}`, source_type: 'link', url: 'https://www.youtube.com/watch?v=aqz-KE-bpKQ', kind: 'practice', film_date: '2026-12-01' });
  expect(film.status, JSON.stringify(film.data)).toBe(201);
  const player = await asPlayer(browser);
  await player.click('nav [data-page="film"]');
  await expect(player.locator('main')).not.toContainText(`Red zone cut-up ${stamp}`);
  await openView(coach, 'team');
  await coach.selectOption(`[data-share="film"][data-item="${film.data.id}"]`, 'team');
  await expect.poll(async () => (await api(player, '/api/me/films', undefined, 'GET')).data.map(f => f.title)).toContain(`Red zone cut-up ${stamp}`);
  await player.reload(); await player.click('nav [data-page="film"]');
  await expect(player.locator('main')).toContainText(`Red zone cut-up ${stamp}`);
});

test('notes: the coach saves a note and finds it with search', async ({ browser }) => {
  const coach = await asCoach(browser);
  await openView(coach, 'desk');
  await coach.fill('#ne-title', `Install notes ${stamp}`);
  await coach.fill('#ne-body', 'Trips right, slant-flat to the boundary.');
  await coach.click('[data-save]');
  await coach.fill('#notes-search', stamp);
  await expect(coach.locator('#desk')).toContainText(`Install notes ${stamp}`);
});

test('Ask Aivana answers from saved records (code answer while Private mode is on)', async ({ browser }) => {
  const coach = await asCoach(browser);
  await coach.click('[data-open-ask]');
  await coach.fill('#ask-input', 'Summarize Jordan Ellis');
  await coach.press('#ask-input', 'Enter');
  await expect(coach.locator('.ask-messages')).toContainText('Jordan', { timeout: 20_000 });
});

test('settings: Private mode and keeping health sentences local are on by default; draft retention saves', async ({ browser }) => {
  const coach = await asCoach(browser);
  await coach.click('#profile-button');
  await coach.click('[data-pp="settings"]');
  const box = coach.locator('input[name=private_mode]');
  await expect(box).toBeChecked();
  expect((await api(coach, '/api/settings', undefined, 'GET')).data.privacy.private_mode).toBe(true);
  // health and insurance sentences stay local by default; draft retention is off until the coach sets days
  await expect(coach.locator('input[name=hold_back_health]')).toBeChecked();
  await coach.fill('input[name=keep_drafts_days]', '30');
  await coach.locator('[data-settings-form="privacy"] button[type=submit]').click();
  await expect.poll(async () => (await api(coach, '/api/settings', undefined, 'GET')).data.privacy.keep_drafts_days).toBe(30);
  expect((await api(coach, '/api/settings', undefined, 'GET')).data.privacy.hold_back_health).toBe(true);
});

test('invites: a new player joins with the code the coach made', async ({ browser }) => {
  const coach = await asCoach(browser);
  await openView(coach, 'team');
  const linked = new Set((await api(coach, '/api/team/accounts', undefined, 'GET')).data.map(a => a.player_id));
  const free = (await api(coach, '/api/players', undefined, 'GET')).data.find(p => !linked.has(p.id) && p.active !== false);
  await coach.selectOption('[data-invite-player]', free.id);   // a roster player who has no account yet
  await coach.click('[data-new-invite]');
  const openFor = async () => (await api(coach, '/api/team/invites', undefined, 'GET')).data.find(i => i.player_id === free.id && i.state === 'open');
  await expect.poll(openFor).toBeTruthy();
  const { code } = await openFor();
  await expect(coach.locator('#team .team-list').first()).toContainText(code);   // the new code is shown to the coach
  const page = await (await browser.newContext()).newPage();
  await page.goto('/login');
  await page.click('[data-role=player]');
  await page.fill('#login-code', code);
  await page.fill('#login-email', `player.${stamp}@example.com`);
  await page.fill('#login-password', 'a-long-test-password');
  await page.click('button:has-text("Sign in"), button:has-text("Join")');
  await expect(page.locator('nav [data-page="homework"]')).toBeAttached();   // signed in to the player portal
  expect((await api(page, '/api/me', undefined, 'GET')).data.player.id).toBe(free.id);
});
