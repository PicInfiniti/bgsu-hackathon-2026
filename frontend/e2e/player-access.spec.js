// Player portal: private notes, and what a player account can never open (checked in the page and on the server).
import { test, expect } from '@playwright/test';
import { signIn, api, PLAYER } from './helpers.js';

test('player: writes a private note, sees it, and deletes it', async ({ page }) => {
  await signIn(page, PLAYER, 'player');
  await page.click('nav [data-page="notes"]');
  const text = `Ask coach about the trail technique ${Date.now()}`;
  await page.fill('#pa-note', text);
  await page.click('[data-note-form] button[type=submit]');
  await expect(page.locator('.pa-notes')).toContainText(text);
  page.once('dialog', d => d.accept());
  await page.locator('.pa-notes li', { hasText: text }).locator('[data-delete-note]').click();
  await expect(page.locator('.pa-notes')).not.toContainText(text);
});

test('player: every coach area is refused by the server, and only their own data comes back', async ({ page }) => {
  await signIn(page, PLAYER, 'player');
  for (const url of ['/api/players', '/api/meetings', '/api/notes', '/api/films', '/api/events', '/api/settings', '/api/team/accounts', '/api/strategy/boards']) {
    const r = await api(page, url, undefined, 'GET');
    expect([401, 403, 404], url).toContain(r.status);
  }
  // The admin site sends a player to its own sign-in page (players can never use it).
  expect(await page.evaluate(() => fetch('/admin/').then(r => new URL(r.url).pathname))).toBe('/admin/login/');
  expect((await api(page, '/api/extract', { title: 'x', date: '2026-12-01', meeting_type: 'individual', attendees: ['p02'], note: 'x', mode: 'demo' })).status).toBe(403);
  const me = await api(page, '/api/me', undefined, 'GET');
  expect(me.data.player.id).toBe('p02');
  const homework = (await api(page, '/api/me/homework', undefined, 'GET')).data;
  expect(homework.every(h => typeof h.text === 'string')).toBe(true);
  await expect(page.locator('nav [data-view="players"]')).toHaveCount(0);   // no coach navigation in the player portal
});
