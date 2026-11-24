import test from 'node:test';
import assert from 'node:assert/strict';
import { trackSummary } from '../src/voice-separation.js';

test('ICA tracks are only labelled by the coach; unlabelled tracks are left out of the note', () => {
  assert.equal(trackSummary([{ index: 1, label: null }, { index: 2, label: null }]), '');
  assert.equal(trackSummary([{ index: 1, label: 'Coach' }, { index: 2, label: null }, { index: 3, label: 'Jordan Ellis' }]),
    '[Separated voices] Track 1: Coach · Track 3: Jordan Ellis');
});
