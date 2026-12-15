// Team chat (coach and player versions). The server decides who may see what: this page only
// shows what /api/chat returns. Live updates come over a WebSocket; if it drops, we poll.
import { createCalls } from './calls.js';
import { DEMO } from './demo-mode.js';

const esc = (s = '') => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/** "14:05" today, "Mon" this week, otherwise "Nov 21". */
export function shortTime(iso, now = new Date()) {
  if (!iso) return '';
  const d = new Date(iso);
  if (d.toDateString() === now.toDateString()) return d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
  if ((now - d) / 86400000 < 6) return d.toLocaleDateString('en-US', { weekday: 'short' });
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

/** Conversations whose title or member names match the search. */
export function filterChats(chats, query) {
  const q = (query || '').trim().toLowerCase();
  if (!q) return chats;
  return chats.filter(c => c.title.toLowerCase().includes(q) || c.members.some(m => m.name.toLowerCase().includes(q)));
}

/** People in the picker whose name or role line matches the search (e.g. "coach", "WR", "Jordan"). */
export function filterPeople(people, query) {
  const q = (query || '').trim().toLowerCase();
  if (!q) return people;
  return people.filter(p => `${p.name} ${p.detail || p.role}`.toLowerCase().includes(q));
}

/** What the picker's button does: one person → a 1-on-1, several → a group; in a group → add them. */
export function pickerAction(mode, count) {
  if (!count) return null;
  if (mode === 'add') return 'add';
  return count === 1 ? 'direct' : 'group';
}
export const PICKER_LABEL = { direct: 'Start chat', group: 'Create group', add: 'Add to group' };

export const totalUnread = (chats) => chats.reduce((n, c) => n + (c.unread || 0), 0);
const initials = (name = '?') => name.split(/\s+/).filter(Boolean).map(w => w[0]).slice(0, 2).join('').toUpperCase();

export function mountChat(el, { me, api, notify, onUnread = () => {}, openAttachment = () => {} }) {
  let chats = [], people = [], current = null, messages = [], query = '', ws = null, poll = null, visible = false, mode = null;
  let picked = new Set(), peopleQuery = '';
  el.classList.add('chat');
  el.innerHTML = `<aside class="chat-side">
      <div class="chat-side-head"><input type="search" placeholder="Search chats" aria-label="Search chats" data-chat-search>
        <button type="button" class="chat-new" data-new="new">＋ New chat / Add people</button></div>
      <div class="chat-picker" data-picker hidden></div>
      <ul class="chat-list" data-list aria-label="Conversations"></ul>
      <p class="chat-privacy">🔒 Only members can read a chat. Messages are encrypted and never sent to AI.</p></aside>
    <section class="chat-thread" data-thread aria-live="polite"><div class="chat-empty">Choose a conversation, or start a new one.</div></section>`;
  const $ = (s) => el.querySelector(s);

  function renderList() {
    const rows = filterChats(chats, query);
    $('[data-list]').innerHTML = rows.map(c => `<li><button type="button" class="chat-row ${current?.id === c.id ? 'active' : ''}" data-open="${c.id}">
        <span class="chat-avatar ${c.kind}">${c.kind === 'group' ? '👥' : esc(initials(c.title))}</span>
        <span class="chat-row-main"><strong>${esc(c.title)}</strong><small>${c.last ? `${c.last.mine ? 'You: ' : ''}${esc(c.last.text)}` : 'No messages yet'}</small></span>
        <span class="chat-row-side"><small>${esc(shortTime(c.last?.at))}</small>${c.unread ? `<b class="chat-badge">${c.unread}</b>` : ''}</span></button></li>`).join('')
      || `<li class="chat-none">${chats.length ? 'No chats match your search.' : 'No chats yet. Start one with "New chat".'}</li>`;
    onUnread(totalUnread(chats));
  }

  function bubble(m) {
    if (m.system) return `<li class="msg-system" data-msg="${m.id}"><span>${/missed|declined|cancelled/i.test(m.text || '') ? '📵' : '📞'} ${esc(m.text)} · ${esc(shortTime(m.at))}</span></li>`;
    const card = m.attachment ? `<button type="button" class="chat-card" data-attachment='${esc(JSON.stringify(m.attachment))}'><span>${m.attachment.kind === 'film' ? '🎬 Film' : '🏈 Strategy board'}</span><strong>${esc(m.attachment.title)}</strong></button>` : '';
    return `<li class="msg ${m.mine ? 'mine' : ''} ${m.deleted ? 'deleted' : ''}" data-msg="${m.id}">
      ${current.kind === 'group' && !m.mine ? `<span class="msg-author">${esc(m.author.name)}</span>` : ''}
      <div class="msg-body">${m.deleted ? '<em>Message deleted</em>' : `${m.text ? `<p>${esc(m.text).replace(/\n/g, '<br>')}</p>` : ''}${card}`}</div>
      <span class="msg-meta">${esc(shortTime(m.at))}${m.deleted ? '' : m.mine ? ` · <button type="button" class="msg-act" data-delete="${m.id}">Delete</button>` : ` · <button type="button" class="msg-act" data-report="${m.id}">Report</button>`}</span></li>`;
  }

  function renderThread() {
    if (!current) { $('[data-thread]').innerHTML = '<div class="chat-empty">Choose a conversation, or start a new one.</div>'; el.classList.remove('thread-open'); return; }
    const other = current.members.find(m => m.id !== me.id);
    const blocked = other && people.find(p => p.id === other.id)?.blocked;
    $('[data-thread]').innerHTML = `<header class="chat-head"><button type="button" class="chat-back" data-back aria-label="Back to chats">←</button>
        <div><h3>${esc(current.title)}</h3><small>${current.kind === 'group' ? `${current.members.length} members · ${esc(current.members.map(m => m.id === me.id ? 'You' : m.name).join(', '))}` : esc(other?.role === 'coach' ? 'Coach' : 'Player')}</small></div>
        ${DEMO ? '' : `<button type="button" class="chat-call" data-call-start="voice" aria-label="Voice call (experimental)" title="Voice call (experimental: works best on the same network)">📞</button>
        <button type="button" class="chat-call" data-call-start="video" aria-label="Video call (experimental)" title="Video call (experimental: works best on the same network)">🎥</button>`}
        <details class="chat-menu"><summary aria-label="Chat options">⋯</summary><div>
          ${current.kind === 'group' && current.owner ? '<button type="button" data-rename>Rename group</button>' : ''}
          ${current.can_add ? '<button type="button" data-add>Add people</button>' : ''}
          ${current.can_remove ? current.members.filter(m => m.id !== me.id).map(m => `<button type="button" data-remove="${m.id}">Remove ${esc(m.name)}</button>`).join('') : ''}
          ${current.kind === 'group' ? '<button type="button" data-leave>Leave group</button>' : `<button type="button" data-block="${other?.id}" data-blocked="${blocked ? 1 : 0}">${blocked ? 'Unblock' : 'Block'} ${esc(other?.name || '')}</button>`}
        </div></details></header>
      ${current.call && !current.call.participants.includes(me.id) && calls.active !== current.id ? `<div class="chat-call-bar"><span>${current.call.kind === 'video' ? '🎥' : '📞'} Call in progress</span><button type="button" data-call-join>Join</button></div>` : ''}
      <ol class="chat-messages" data-messages>${messages.map(bubble).join('') || '<li class="chat-none">No messages yet. Say hello 👋</li>'}</ol>
      <form class="chat-compose" data-compose><div class="chat-share" data-share hidden></div>
        <button type="button" class="chat-attach" data-attach aria-label="Share film or a strategy board">＋</button>
        <label class="sr-only" for="chat-text">Message</label><textarea id="chat-text" rows="1" maxlength="2000" placeholder="Message ${esc(current.title)}"></textarea>
        <button type="submit" class="chat-send">Send</button></form>`;
    el.classList.add('thread-open');
    const list = $('[data-messages]'); list.scrollTop = list.scrollHeight;
  }

  async function loadChats() {
    try { chats = await api('/chat/chats'); } catch { return; }
    if (current) { const fresh = chats.find(c => c.id === current.id); if (fresh) current = { ...current, ...fresh }; else { current = null; messages = []; renderThread(); } }
    renderList();
  }
  async function loadMessages(full = false) {
    if (!current) return;
    const after = full || !messages.length ? 0 : messages[messages.length - 1].id;
    try {
      const fresh = await api(`/chat/chats/${current.id}/messages${after ? `?after=${after}` : ''}`);
      if (full) messages = fresh;
      else { const known = new Set(messages.map(m => m.id)); messages = [...messages, ...fresh.filter(m => !known.has(m.id))]; }
    } catch (error) { notify(error.message, true); current = null; }
    renderThread(); loadChats();
  }
  async function open(id) {
    current = chats.find(c => c.id === id) || await api(`/chat/chats/${id}`);
    messages = []; await loadMessages(true); renderList();
    $('#chat-text')?.focus();
  }

  // One picker for "New chat" and "Add people": search the team, see name and role, tick one person for a 1-on-1
  // or several for a group. Roster players without an account show Invite (coaches) using the team's invite codes.
  function picker(kind) {
    mode = kind; picked = new Set(); peopleQuery = '';
    const box = $('[data-picker]');
    box.hidden = false;
    box.innerHTML = `<div class="chat-picker-head"><strong>${kind === 'add' ? `Add people to ${esc(current.title)}` : 'New chat'}</strong><button type="button" class="msg-act" data-close-picker>Cancel</button></div>
      <p class="chat-picker-help">${kind === 'add' ? 'Only people on your team. They see new messages from now on.' : 'Pick one person for a 1-on-1, or several for a group. Only people on your team.'}</p>
      <input type="search" data-people-search placeholder="Search by name or role" aria-label="Search your team by name or role" autocomplete="off">
      <input data-group-name maxlength="60" placeholder="Group name, e.g. Wide Receivers" hidden>
      <ul data-people aria-label="People on your team"></ul>
      <div class="chat-picker-foot"><span data-picked-count></span><button type="button" class="chat-send" data-picker-go disabled>Start chat</button></div>`;
    renderPeople();
    box.querySelector('[data-people-search]').focus();
  }
  function personRow(p) {
    const inGroup = mode === 'add' && p.id && current?.members.some(m => m.id === p.id);
    const avatar = `<span class="chat-avatar ${p.has_account ? '' : 'pending'}">${esc(initials(p.name))}</span>`;
    if (!p.has_account) {
      const action = p.invite_code ? `<span class="chat-invite-code" title="Give this code to ${esc(p.name)}">Code ${esc(p.invite_code)}</span>`
        : p.can_invite ? `<button type="button" class="chat-invite" data-invite="${esc(p.player_id)}">Invite</button>` : '';
      return `<li class="chat-person-row no-account">${avatar}<span class="chat-person-text">${esc(p.name)}<small>${esc(p.detail || 'Player')} · no account yet</small></span>${action}</li>`;
    }
    const off = p.blocked || inGroup;
    return `<li class="chat-person-row"><label><input type="checkbox" value="${p.id}" data-member ${picked.has(p.id) ? 'checked' : ''} ${off ? 'disabled' : ''}>${avatar}
      <span class="chat-person-text">${esc(p.name)}<small>${esc(p.detail || (p.role === 'coach' ? 'Coach' : 'Player'))}${p.blocked ? ' · blocked' : ''}${inGroup ? ' · in this group' : ''}</small></span></label></li>`;
  }
  function renderPeople() {
    const box = $('[data-picker]'); if (box.hidden) return;
    const rows = filterPeople(people, peopleQuery);
    box.querySelector('[data-people]').innerHTML = rows.map(personRow).join('')
      || `<li class="chat-none">${people.length ? 'No one on your team matches.' : 'No one else is on your team yet.'}</li>`;
    updatePickerFoot();
  }
  function updatePickerFoot() {
    const box = $('[data-picker]'), action = pickerAction(mode, picked.size);
    box.querySelector('[data-picked-count]').textContent = picked.size ? `${picked.size} selected` : '';
    box.querySelector('[data-group-name]').hidden = action !== 'group';
    const go = box.querySelector('[data-picker-go]');
    go.disabled = !action; go.textContent = PICKER_LABEL[action] || (mode === 'add' ? 'Add to group' : 'Start chat');
  }
  async function pickerGo() {
    const ids = [...picked], action = pickerAction(mode, ids.length);
    try {
      if (action === 'direct') { const c = await api('/chat/direct', { user_id: ids[0] }); closePicker(); await loadChats(); open(c.id); }
      else if (action === 'group') {
        const name = $('[data-group-name]').value.trim() || people.filter(p => picked.has(p.id)).map(p => p.name.split(' ')[0]).concat('me').join(', ').slice(0, 60);
        const c = await api('/chat/groups', { name, member_ids: ids }); closePicker(); await loadChats(); open(c.id);
      } else if (action === 'add') {
        await api(`/chat/chats/${current.id}/members`, { member_ids: ids });
        notify(`Added ${ids.length === 1 ? people.find(p => p.id === ids[0])?.name || '1 person' : `${ids.length} people`}. They'll see new messages from now on.`);
        closePicker(); await loadChats(); renderThread();
      }
    } catch (error) { notify(error.message, true); }
  }
  async function invite(playerId) {
    try {
      const made = await api('/team/invites', { player_id: playerId });
      people = people.map(p => (p.player_id === playerId && !p.has_account ? { ...p, invite_code: made.code } : p));
      renderPeople();
      const who = people.find(p => p.player_id === playerId)?.name || 'the player';
      navigator.clipboard?.writeText(made.code).catch(() => {});
      notify(`Invite code ${made.code} for ${who}. Give it to them to sign up; then they can chat.`);
    } catch (error) { notify(error.message, true); }
  }
  const closePicker = () => { $('[data-picker]').hidden = true; mode = null; };

  async function shareMenu() {
    const box = $('[data-share]');
    if (!box.hidden) { box.hidden = true; return; }
    const items = await api('/chat/shareable').catch(() => []);
    box.innerHTML = items.length ? items.map(i => `<button type="button" data-pick='${esc(JSON.stringify({ kind: i.kind, id: i.id }))}'>${i.kind === 'film' ? '🎬' : '🏈'} ${esc(i.title)}</button>`).join('') : '<p>Nothing you can share yet.</p>';
    box.hidden = false;
  }

  async function send(text, attachment) {
    if (!current || (!text.trim() && !attachment)) return;
    try { await api(`/chat/chats/${current.id}/messages`, { text, ...(attachment ? { attachment } : {}) }); $('#chat-text').value = ''; await loadMessages(); }
    catch (error) { notify(error.message, true); }
  }

  el.addEventListener('click', async e => {
    const t = e.target;
    const row = t.closest('[data-open]'); if (row) { closePicker(); open(Number(row.dataset.open)); return; }
    const nw = t.closest('[data-new]'); if (nw) { people = await api('/chat/people').catch(() => []); picker('new'); return; }
    if (t.closest('[data-close-picker]')) { closePicker(); return; }
    if (t.closest('[data-picker-go]')) { pickerGo(); return; }
    const inv = t.closest('[data-invite]'); if (inv) { invite(inv.dataset.invite); return; }
    const callBtn = t.closest('[data-call-start]'); if (callBtn && current) { calls.start(current.id, callBtn.dataset.callStart, current.title); return; }
    if (t.closest('[data-call-join]') && current?.call) { calls.join(current.id, current.call.kind, current.title); return; }
    if (t.closest('[data-back]')) { current = null; renderThread(); renderList(); return; }
    if (t.closest('[data-attach]')) { shareMenu(); return; }
    const pick = t.closest('[data-pick]'); if (pick) { $('[data-share]').hidden = true; send($('#chat-text').value, JSON.parse(pick.dataset.pick)); return; }
    const card = t.closest('[data-attachment]'); if (card) { openAttachment(JSON.parse(card.dataset.attachment)); return; }
    const del = t.closest('[data-delete]');
    if (del && confirm('Delete this message for everyone?')) { try { await api(`/chat/messages/${del.dataset.delete}`, undefined, 'DELETE'); await loadMessages(true); } catch (error) { notify(error.message, true); } return; }
    const rep = t.closest('[data-report]');
    if (rep) { const reason = prompt('Report this message to the coaches. What is wrong? (optional)'); if (reason === null) return; try { await api(`/chat/messages/${rep.dataset.report}/report`, { reason }); notify('Reported. A coach will look at it.'); } catch (error) { notify(error.message, true); } return; }
    try {
      if (t.closest('[data-rename]')) { const name = prompt('New group name', current.title); if (name) { await api(`/chat/chats/${current.id}`, { name }, 'PATCH'); await loadChats(); renderThread(); } }
      if (t.closest('[data-add]')) { t.closest('details')?.removeAttribute('open'); people = await api('/chat/people'); picker('add'); return; }
      const rm = t.closest('[data-remove]'); if (rm && confirm('Remove this person from the group?')) { await api(`/chat/chats/${current.id}/members/${rm.dataset.remove}`, undefined, 'DELETE'); await loadChats(); renderThread(); }
      if (t.closest('[data-leave]') && confirm('Leave this group? You will stop seeing its messages.')) { await api(`/chat/chats/${current.id}/members/${me.id}`, undefined, 'DELETE'); current = null; await loadChats(); renderThread(); }
      const bl = t.closest('[data-block]');
      if (bl) { const on = bl.dataset.blocked !== '1'; if (!on || confirm('Block this person? Neither of you can send 1-on-1 messages until you unblock.')) { await api(`/chat/block/${bl.dataset.block}`, { blocked: on }); people = await api('/chat/people'); notify(on ? 'Blocked.' : 'Unblocked.'); renderThread(); } }
    } catch (error) { notify(error.message, true); }
  });
  el.addEventListener('input', e => {
    if (e.target.closest('[data-chat-search]')) { query = e.target.value; renderList(); }
    if (e.target.closest('[data-people-search]')) { peopleQuery = e.target.value; renderPeople(); }
  });
  el.addEventListener('change', e => {
    const box = e.target.closest('[data-member]'); if (!box) return;
    const id = Number(box.value); if (box.checked) picked.add(id); else picked.delete(id);
    updatePickerFoot();
  });
  el.addEventListener('submit', e => { if (e.target.closest('[data-compose]')) { e.preventDefault(); send($('#chat-text').value); } });
  el.addEventListener('keydown', e => { if (e.target.id === 'chat-text' && e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(e.target.value); } });

  // Live updates: the socket says "chat N changed"; we fetch the new messages over HTTP.
  function connect() {
    try { ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/chat/ws`); } catch { ws = null; return; }
    ws.onmessage = (ev) => { let data; try { data = JSON.parse(ev.data); } catch { return; } if (String(data.type).startsWith('call.')) { calls.handle(data); return; } if (data.chat_id === current?.id && visible) loadMessages(); else loadChats(); };
    ws.onclose = () => { ws = null; setTimeout(connect, 5000); };
  }
  const nameOf = (id) => current?.members.find(m => m.id === id)?.name || people.find(p => p.id === id)?.name || chats.flatMap(c => c.members).find(m => m.id === id)?.name || 'Someone';
  const calls = createCalls({ me, api, notify, nameOf, onChange: () => { loadChats().then(() => { if (current && visible) renderThread(); }); },
    send: (obj) => { if (ws && ws.readyState === 1) ws.send(JSON.stringify(obj)); else notify('Connection to the app was lost. Try again in a moment.', true); } });
  connect();
  poll = setInterval(() => { if (!ws || ws.readyState !== 1) { loadChats(); if (current && visible) loadMessages(); } else ws.send('ping'); }, 5000);
  loadChats();
  api('/chat/people').then(p => { people = p; }).catch(() => {});
  return {
    show() { visible = true; loadChats(); if (current) loadMessages(); },
    hide() { visible = false; },
    stop() { clearInterval(poll); ws?.close(); },
  };
}
