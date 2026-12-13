import assert from 'node:assert/strict';
import test from 'node:test';
import { aiError, aiOffBanner, budgetNotice, messageFor, PLAYER_TEXT, OUT_OF_TOKENS } from '../src/ai-status.js';

test('an API answer with ai_off becomes an error that keeps the kind', () => {
  const e = aiError({ detail: OUT_OF_TOKENS, ai_off: 'out_of_tokens', retry_after: null });
  assert.equal(e.aiOff, 'out_of_tokens'); assert.equal(e.message, OUT_OF_TOKENS);
  assert.equal(aiError({ detail: 'Choose a player.' }).aiOff, undefined);
});

test('out of tokens: coach sees the Billing page and AI usage; players see one plain line', () => {
  const coach = aiOffBanner({ ai_off: 'out_of_tokens' }, 'coach');
  assert.match(coach, /Aivana is out of tokens for now\. Your notes are safe\. You can keep working without AI\./);
  assert.match(coach, /Billing page/); assert.match(coach, /Settings → AI usage/); assert.match(coach, /data-ai-retry/);
  const player = aiOffBanner({ ai_off: 'out_of_tokens' }, 'player');
  assert.match(player, /AI help isn&#39;t available right now\. Your notes are safe\./); assert.equal(messageFor({ ai_off: 'key' }, 'player'), PLAYER_TEXT); assert.doesNotMatch(player, /Billing|AI usage/);
  assert.match(aiOffBanner({ ai_off: 'out_of_tokens', reason: 'budget' }, 'coach'), /AI budget in Settings is used up/);
});

test('busy shows the wait; key and unavailable have their own words', () => {
  assert.match(messageFor({ aiOff: 'busy', retryAfter: 30 }), /Try again in 30 seconds/);
  assert.match(aiOffBanner({ ai_off: 'key' }), /key needs attention/);
  assert.match(aiOffBanner({ ai_off: 'unavailable' }), /isn&#39;t answering/);
});

test('budget notices at 80% and 95% only', () => {
  assert.equal(budgetNotice({ notice: null, percent_used: 50 }), null);
  assert.equal(budgetNotice({ notice: 80, percent_used: 82.4 }).text, 'AI budget 82% used.');
  assert.equal(budgetNotice({ notice: 95, percent_used: 96 }).level, 95);
  assert.equal(budgetNotice({ notice: 100, percent_used: 100 }), null); // 100% is "out of tokens", shown as AI off
});
