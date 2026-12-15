// Accessibility scan with axe-core (WCAG 2 A and AA rules) of the sign-in page, every coach view and every player page.
// The test fails on "serious" or "critical" problems. Moderate and minor ones are listed in the test output.
// YouTube and Vimeo players are left out: their insides are third-party pages this app cannot change.
import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { signIn, COACH, PLAYER } from './helpers.js';

async function scan(page, where) {
  const { violations } = await new AxeBuilder({ page }).exclude('iframe[src*="youtube"]').exclude('iframe[src*="vimeo"]').withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  const lines = violations.map(v => `${where} · ${v.impact} · ${v.id}: ${v.help} (${v.nodes.length}) → ${v.nodes.slice(0, 3).map(n => n.target.join(' ')).join(' | ')}`);
  if (process.env.A11Y_REPORT) console.log(lines.join('\n'));
  return lines.filter(l => / · (serious|critical) · /.test(l));
}

test('sign-in page has no serious accessibility problems', async ({ page }) => {
  await page.goto('/login');
  await page.locator('#login-email').waitFor();
  expect(await scan(page, 'sign-in')).toEqual([]);
});

test('coach views have no serious accessibility problems', async ({ page }) => {
  await signIn(page, COACH);
  const views = await page.locator('nav [data-view]').evaluateAll(b => [...new Set(b.map(x => x.dataset.view))]);
  const problems = [];
  for (const v of views) {
    await page.click(`nav [data-view="${v}"]`);
    await page.waitForTimeout(600);
    problems.push(...await scan(page, `coach ${v}`));
  }
  expect(problems).toEqual([]);
});

test('player pages have no serious accessibility problems', async ({ page }) => {
  await signIn(page, PLAYER, 'player');
  const pages = await page.locator('nav [data-page]').evaluateAll(b => [...new Set(b.map(x => x.dataset.page))]);
  const problems = [];
  for (const p of pages) {
    await page.click(`nav [data-page="${p}"]`);
    await page.waitForTimeout(500);
    problems.push(...await scan(page, `player ${p}`));
  }
  expect(problems).toEqual([]);
});
