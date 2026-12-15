// Makes the screenshots in docs/screenshots/ from the online-demo build: made-up data, no university logo.
// Skipped in normal test runs. Start a demo server (DEMO_MODE=1 after `manage.py reset_demo`, page built with
// VITE_DEMO_MODE=1 as in the Dockerfile), then run: SCREENSHOTS=1 E2E_BASE_URL=http://127.0.0.1:8010 npx playwright test e2e/screenshots.spec.js
import { fileURLToPath } from 'node:url';
import { test, expect } from '@playwright/test';
import { api } from './helpers.js';

// The online demo signs in with "View as coach" / "View as player" (no passwords).
async function signIn(page, role) {
  await page.goto('/login');
  await page.click(`[data-demo="${role}"]`);
  await page.waitForURL(/\/workspace/);
  for (const id of role === 'player' ? ['player'] : ['coach', 'film', 'playboard']) await api(page, '/api/auth/tour', { id, state: 'dismissed' });
  await page.reload();
  await page.locator(role === 'player' ? 'nav [data-page]' : 'nav [data-view]').first().waitFor({ state: 'attached' });
}

const OUT = fileURLToPath(new URL('../../docs/screenshots/', import.meta.url));
test.skip(!process.env.SCREENSHOTS, 'Set SCREENSHOTS=1 to make the screenshots');
test.setTimeout(180_000);

const desktop = { viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 };
const phone = { viewport: { width: 390, height: 844 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true };
const shot = (page, name) => page.screenshot({ path: `${OUT}${name}.png` });

async function view(page, name) {
  await page.click(`nav [data-view="${name}"]`);
  await page.waitForTimeout(900);
  await page.evaluate(() => window.scrollTo(0, 0));
}

test('desktop: coach', async ({ browser }) => {
  const page = await (await browser.newContext(desktop)).newPage();
  await page.goto('/login'); await page.locator('[data-demo="coach"]').waitFor(); await shot(page, 'desktop-01-sign-in');
  await signIn(page, 'coach'); await page.waitForTimeout(3600); await shot(page, 'desktop-02-coach-home');
  await view(page, 'meetings');
  await page.click('#new-meeting');
  await page.fill('#title', 'Receivers check-in');
  await page.fill('#note', 'Jordan needs to watch the red zone film before Friday. Taylor should stretch after every lift. Great catches from Jordan in practice today.');
  await page.click('#extract');
  await expect(page.locator('.draft-item').first()).toBeVisible({ timeout: 20_000 });
  await page.waitForTimeout(3600);   // let the short notices fade
  await shot(page, 'desktop-03-review-drafts');
  for (const [v, n] of [['tasks', '04-homework-board'], ['players', '05-players'], ['schedule', '06-schedule'], ['film', '07-film-room'], ['strategy', '08-strategy-board'], ['chat', '09-chat']]) {
    await view(page, v); await shot(page, `desktop-${n}`);
  }
  await page.click('#profile-button'); await page.click('[data-pp="settings"]'); await page.waitForTimeout(800);
  await page.locator('[data-settings-form="privacy"]').scrollIntoViewIfNeeded(); await page.waitForTimeout(300);
  await shot(page, 'desktop-10-privacy-settings');
});

test('phone: player and coach', async ({ browser }) => {
  const player = await (await browser.newContext(phone)).newPage();
  await signIn(player, 'player'); await player.waitForTimeout(900); await shot(player, 'phone-01-player-home');
  for (const [p, n] of [['homework', '02-player-homework'], ['calendar', '03-player-calendar'], ['chat', '04-player-chat']]) {
    await player.click(`nav [data-page="${p}"]`); await player.waitForTimeout(800); await player.evaluate(() => window.scrollTo(0, 0)); await shot(player, `phone-${n}`);
  }
  const coach = await (await browser.newContext(phone)).newPage();
  await signIn(coach, 'coach'); await coach.waitForTimeout(900); await shot(coach, 'phone-05-coach-home');
});
