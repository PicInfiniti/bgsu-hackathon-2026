import assert from 'node:assert/strict';
import test from 'node:test';
import { usageCard } from '../src/settings-page.js';

const base = { today: { tokens: 1280, calls: 1 }, month: { tokens: 9000, calls: 4, estimated_calls: 1 }, by_feature: [{ feature: 'Ask <Aivana>', calls: 4, tokens: 9000 }],
  budget: null, remaining: null, percent_used: null, warning: false, resets_on: '2026-12-01', source: 'From Aivana.', balance_note: 'Billing page.', private_mode: true };

test('AI usage card: totals, features escaped, estimate note, private mode note', () => {
  const html = usageCard(base);
  assert.ok(html.includes('1,280') && html.includes('9,000') && html.includes('Ask &lt;Aivana&gt;'));
  assert.ok(html.includes('No monthly budget set') && html.includes('estimated') && html.includes('use 0 tokens'));
});

test('AI usage card warns at 80% of the budget', () => {
  const html = usageCard({ ...base, budget: 10000, remaining: 1000, percent_used: 90, warning: true, private_mode: false });
  assert.ok(html.includes('1,000</strong> of 10,000 tokens left') && html.includes('Over 80%') && html.includes('class="usage-left warn"'));
  assert.ok(!usageCard({ ...base, budget: 100000, remaining: 91000, percent_used: 9, warning: false }).includes('Over 80%'));
});
