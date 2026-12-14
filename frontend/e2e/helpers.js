// Shared steps for the browser tests. Only the synthetic demo accounts are used.
import { expect } from '@playwright/test';

export const PASSWORD = process.env.E2E_PASSWORD;
export const COACH = 'coach.demo@bgsu.edu';
export const PLAYER = 'jordan.demo@bgsu.edu';   // Jordan Ellis (p02)

export async function signIn(page, email, role = 'coach') {
  if (!PASSWORD) throw new Error('Set E2E_PASSWORD to the synthetic demo password (see docs/testing.md).');
  await page.goto('/login');
  if (role === 'player') await page.click('[data-role=player]');
  await page.fill('#login-email', email);
  await page.fill('#login-password', PASSWORD);
  await page.click('button:has-text("Sign in")');
  await page.waitForURL(/\/workspace/);
  // The guided tours are tested on their own; here they are marked as seen so they never cover the page.
  for (const id of role === 'player' ? ['player'] : ['coach', 'film', 'playboard']) await api(page, '/api/auth/tour', { id, state: 'dismissed' });
  await page.reload();
  await page.locator(role === 'player' ? 'nav [data-page]' : 'nav [data-view]').first().waitFor({ state: 'attached' });
}

export async function openView(page, view) {
  await page.click(`nav [data-view="${view}"]`);
  await expect(page.locator(`#${view}`)).toBeVisible();
}

export async function openPlayerPage(page, name) {
  await page.click(`nav [data-page="${name}"]`);
}

/** Calls the API from the signed-in page, with the CSRF token, like the app does. */
export function api(page, url, body, method = 'POST') {
  return page.evaluate(async ([u, b, m]) => {
    const token = document.cookie.match(/csrftoken=([^;]+)/)?.[1];
    const r = await fetch(u, { method: m, headers: { 'Content-Type': 'application/json', 'X-CSRFToken': token }, body: b === undefined ? undefined : JSON.stringify(b) });
    let data = null; try { data = await r.json(); } catch { /* empty body */ }
    return { status: r.status, data };
  }, [url, body, method]);
}
