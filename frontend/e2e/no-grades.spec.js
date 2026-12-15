// Players are never graded: the film room shows play checks without percentages or targets,
// and skill checks are written observations with no 1-5 scores.
import { test, expect } from '@playwright/test';
import { signIn, COACH, api } from './helpers.js';

test('film play checks and skill checks show observations, never grades or scores', async ({ page }) => {
  await signIn(page, COACH);
  const made = await api(page, '/api/films', { title: 'Practice tape', source_type: 'link', url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ', kind: 'practice', film_date: '2026-12-10' }); expect(made.status, JSON.stringify(made.data)).toBe(201); const film = made.data;
  const cut = await api(page, `/api/films/${film.id}/clips`, { start_s: 1, end_s: 6, label: 'Slant', player_ids: ['p02'] }); expect(cut.status, JSON.stringify(cut.data)).toBeLessThan(300); const clip = cut.data;
  await api(page, `/api/clips/${clip.id}/grades/p02`, { result: 'lost', reason: 'late read' }, 'PUT');
  expect((await api(page, '/api/players/p02/skill-checks', { skill: 'Route precision', score: 3, why: 'x' })).status).toBe(422);
  expect((await api(page, '/api/players/p02/skill-checks', { skill: 'Route precision', why: 'Rounded the break on 2 of 4 slants' })).status).toBeLessThan(300);
  const summary = (await api(page, `/api/films/${film.id}/grade-summary`, undefined, 'GET')).data;
  expect(summary.p02.plays).toBe(1);
  expect(JSON.stringify(summary)).not.toMatch(/percent|target/i);

  await page.click('nav [data-view="players"]');
  await page.locator('button.row-details[data-player="p02"]').click();
  await page.locator('[data-pp-tab="development"][role="tab"]').click();
  const skills = page.locator('#player-skills');
  await expect(skills).toContainText('Rounded the break on 2 of 4 slants', { timeout: 10_000 });
  await expect(skills).not.toContainText('/5');
  await expect(skills.locator('input[name="score"]')).toHaveCount(0);

  await page.click('nav [data-view="film"]');
  await page.locator(`[data-open-film="${film.id}"]`).click();
  await page.locator('[data-side="summary"]').click();
  const side = page.locator('[data-side-body]');
  await expect(side).toContainText('Go over together');
  await expect(side).toContainText('late read');
  const table = side.locator('table.grade-table');
  await expect(table).not.toContainText('%');
  await expect(table).not.toContainText(/target/i);
  await expect(table.locator('th')).toHaveText(['Player', 'Plays checked', 'Go over together']);
});
