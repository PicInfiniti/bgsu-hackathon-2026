import assert from 'node:assert/strict';
import test from 'node:test';
import { filterChats, shortTime, totalUnread } from '../src/chat-ui.js';

const chats = [
  { title: 'Wide Receivers', unread: 2, members: [{ name: 'Jordan Ellis' }, { name: 'Taylor Hayes' }] },
  { title: 'Demo Coach', unread: 0, members: [{ name: 'Demo Coach' }] },
];

test('chat search matches titles and member names', () => {
  assert.deepEqual(filterChats(chats, 'taylor').map(c => c.title), ['Wide Receivers']);
  assert.deepEqual(filterChats(chats, ' COACH ').map(c => c.title), ['Demo Coach']);
  assert.equal(filterChats(chats, '').length, 2);
  assert.equal(totalUnread(chats), 2);
});

test('times read like a messaging app', () => {
  const now = new Date('2026-11-25T15:00:00');
  assert.match(shortTime('2026-11-25T14:05:00', now), /2:05/);
  assert.equal(shortTime('2026-11-23T10:00:00', now), 'Mon');
  assert.equal(shortTime('2026-10-02T10:00:00', now), 'Oct 2');
  assert.equal(shortTime(null, now), '');
});

test('call tiles use 1, 2 or 3 columns', async () => {
  const { gridColumns } = await import('../src/calls.js');
  assert.deepEqual([1, 2, 3, 4, 5, 6].map(gridColumns), [1, 2, 2, 2, 3, 3]);
});

test('people picker: search by name or role; one person is a 1-on-1, several a group, and in a group it adds', async () => {
  const { filterPeople, pickerAction, PICKER_LABEL } = await import('../src/chat-ui.js');
  const people = [
    { id: 1, name: 'Demo Coach', role: 'coach', detail: 'Coach', has_account: true },
    { id: 2, name: 'Jordan Ellis', role: 'player', detail: 'Player · #2 WR', has_account: true },
    { id: null, player_id: 'p09', name: 'Sam Rivera', role: 'player', detail: 'Player · #9 QB', has_account: false, can_invite: true },
  ];
  assert.deepEqual(filterPeople(people, 'coach').map(p => p.name), ['Demo Coach']);
  assert.deepEqual(filterPeople(people, ' wr ').map(p => p.name), ['Jordan Ellis']);
  assert.deepEqual(filterPeople(people, 'sam').map(p => p.player_id), ['p09']);
  assert.equal(filterPeople(people, '').length, 3);
  assert.equal(pickerAction('new', 0), null);
  assert.equal(pickerAction('new', 1), 'direct');
  assert.equal(pickerAction('new', 3), 'group');
  assert.equal(pickerAction('add', 1), 'add');
  assert.equal(PICKER_LABEL.group, 'Create group');
});
