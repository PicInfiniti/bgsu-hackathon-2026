// Phone width (390 px): no page scrolls sideways, for the coach and the player.
import { test, expect } from '@playwright/test';
import { signIn, COACH, PLAYER } from './helpers.js';

test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });

const overflow = (page) => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

test('coach pages fit a 390 px phone', async ({ page }) => {
  await signIn(page, COACH);
  await page.locator('nav [data-view]').first().waitFor({ state: 'attached' });
  const views = await page.locator('nav [data-view]').evaluateAll(b => [...new Set(b.map(x => x.dataset.view))]);
  expect(views.length).toBeGreaterThan(5);
  for (const v of views) {
    await page.click(`nav [data-view="${v}"]`);
    await page.waitForTimeout(600);
    expect(await overflow(page), `coach ${v}`).toBeLessThanOrEqual(0);
  }
});

test('player pages fit a 390 px phone', async ({ page }) => {
  await signIn(page, PLAYER, 'player');
  const pages = await page.locator('nav [data-page]').evaluateAll(b => [...new Set(b.map(x => x.dataset.page))]);
  expect(pages.length).toBeGreaterThan(5);
  for (const p of pages) {
    await page.click(`nav [data-page="${p}"]`);
    await page.waitForTimeout(500);
    expect(await overflow(page), `player ${p}`).toBeLessThanOrEqual(0);
  }
});
