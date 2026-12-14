// Coach: write a meeting note, find homework, review, approve and save. Then the player sees it in their portal.
// This server has no Aivana key and Private mode is on, so drafts are found by code (no AI call is made).
import { test, expect } from '@playwright/test';
import { signIn, openView, COACH, PLAYER } from './helpers.js';

test('coach finds homework in a meeting note, reviews it and saves it; the player sees it', async ({ browser }) => {
  const coach = await (await browser.newContext()).newPage();
  await signIn(coach, COACH);
  await openView(coach, 'meetings');
  await coach.click('#new-meeting');
  const stamp = Date.now().toString(36);   // unique, so the test can run again on the same database
  await coach.fill('#title', `Receivers check-in ${stamp}`);
  await coach.fill('#note', `Jordan needs to watch the red zone film ${stamp} before Friday. Taylor should stretch after every lift.`);
  await coach.click('#extract');
  await expect(coach.locator('input[name=attendee][value=p02]')).toBeChecked();   // players named in the note are added
  await expect(coach.locator('.draft-item')).toHaveCount(2, { timeout: 20_000 });
  await expect(coach.locator('#meetings')).toContainText('Private mode is on');      // says why no AI was used
  await expect(coach.locator('select[data-index="0"][data-field="player_id"]')).not.toHaveValue('');
  await coach.check('#approved');
  await coach.click('#save');
  await expect(coach.locator('.draft-item')).toHaveCount(0, { timeout: 10_000 });

  const player = await (await browser.newContext()).newPage();
  await signIn(player, PLAYER, 'player');
  await player.click('nav [data-page="homework"]');
  await expect(player.locator('main')).toContainText(`red zone film ${stamp}`);
  await expect(player.locator('main')).not.toContainText('stretch after every lift');  // Taylor's homework is not shown to Jordan
});
