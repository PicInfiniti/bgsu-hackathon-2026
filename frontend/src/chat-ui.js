// Team chat (coach and player versions). The server decides who may see what: this page only
// shows what /api/chat returns. Live updates come over a WebSocket; if it drops, we poll.
import { createCalls } from './calls.js';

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

export const totalUnread = (chats) => chats.reduce((n, c) => n + (c.unread || 0), 0);
const initials = (name = '?') => name.split(/\s+/).filter(Boolean).map(w => w[0]).slice(0, 2).join('').toUpperCase();

export function mountChat(el, { me, api, notify, onUnread = () => {}, openAttachment = () => {} }) {
  let chats = [], people = [], current = null, messages = [], query = '', ws = null, poll = null, visible = false, mode = null;
  el.classList.add('chat');
  el.innerHTML = `<aside class="chat-side">
      <div class="chat-side-head"><input type="search" placeholder="Search chats" aria-label="Search chats" data-chat-search>
        <button type="button" class="chat-new" data-new="direct">New chat</button><button type="button" class="chat-new" data-new="group">New group</button></div>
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
        <button type="button" class="chat-call" data-call-start="voice" aria-label="Voice call" title="Voice call">📞</button>
        <button type="button" class="chat-call" data-call-start="video" aria-label="Video call" title="Video call">🎥</button>
        <details class="chat-menu"><summary aria-label="Chat options">⋯</summary><div>
          ${current.kind === 'group' && current.owner ? '<button type="button" data-rename>Rename group</button><button type="button" data-add>Add people</button>' : ''}
          ${current.kind === 'group' && current.owner ? current.members.filter(m => m.id !== me.id).map(m => `<button type="button" data-remove="${m.id}">Remove ${esc(m.name)}</button>`).join('') : ''}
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

  function picker(kind) {
    mode = kind;
    const box = $('[data-picker]');
    box.hidden = false;
    box.innerHTML = `<div class="chat-picker-head"><strong>${kind === 'group' ? 'New group' : 'New chat'}</strong><button type="button" class="msg-act" data-close-picker>Cancel</button></div>
      ${kind === 'group' ? '<input data-group-name maxlength="60" placeholder="Group name, e.g. Wide Receivers">' : ''}
      <ul>${people.map(p => `<li><label>${kind === 'group' ? `<input type="checkbox" value="${p.id}" data-member>` : `<button type="button" class="chat-person" data-person="${p.id}" ${p.blocked ? 'disabled' : ''}>`}
        <span class="chat-avatar">${esc(initials(p.name))}</span><span>${esc(p.name)} <small>${p.role === 'coach' ? 'Coach' : 'Player'}${p.blocked ? ' · blocked' : ''}</small></span>${kind === 'group' ? '' : '</button>'}</label></li>`).join('') || '<li class="chat-none">No one else on the team has an account yet.</li>'}</ul>
      ${kind === 'group' ? '<button type="button" class="chat-send" data-create-group>Create group</button>' : ''}`;
    box.querySelector('input,button')?.focus();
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
    const nw = t.closest('[data-new]'); if (nw) { people = await api('/chat/people').catch(() => []); picker(nw.dataset.new); return; }
    if (t.closest('[data-close-picker]')) { closePicker(); return; }
    const person = t.closest('[data-person]');
    if (person) { try { const c = await api('/chat/direct', { user_id: Number(person.dataset.person) }); closePicker(); await loadChats(); open(c.id); } catch (error) { notify(error.message, true); } return; }
    if (t.closest('[data-create-group]')) {
      const ids = [...el.querySelectorAll('[data-member]:checked')].map(i => Number(i.value));
      try { const c = await api('/chat/groups', { name: el.querySelector('[data-group-name]').value, member_ids: ids }); closePicker(); await loadChats(); open(c.id); } catch (error) { notify(error.message, true); }
      return;
    }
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
      if (t.closest('[data-add]')) {
        people = await api('/chat/people');
        const choices = people.filter(p => !current.members.some(m => m.id === p.id));
        const name = prompt(`Add who? Type a name:\n${choices.map(p => p.name).join(', ')}`);
        const found = choices.find(p => name && p.name.toLowerCase().includes(name.trim().toLowerCase()));
        if (name && !found) notify('No one with that name to add.', true);
        if (found) { await api(`/chat/chats/${current.id}/members`, { member_ids: [found.id] }); notify(`${found.name} was added. They'll see new messages from now on.`); await loadChats(); renderThread(); }
      }
      const rm = t.closest('[data-remove]'); if (rm && confirm('Remove this person from the group?')) { await api(`/chat/chats/${current.id}/members/${rm.dataset.remove}`, undefined, 'DELETE'); await loadChats(); renderThread(); }
      if (t.closest('[data-leave]') && confirm('Leave this group? You will stop seeing its messages.')) { await api(`/chat/chats/${current.id}/members/${me.id}`, undefined, 'DELETE'); current = null; await loadChats(); renderThread(); }
      const bl = t.closest('[data-block]');
      if (bl) { const on = bl.dataset.blocked !== '1'; if (!on || confirm('Block this person? Neither of you can send 1-on-1 messages until you unblock.')) { await api(`/chat/block/${bl.dataset.block}`, { blocked: on }); people = await api('/chat/people'); notify(on ? 'Blocked.' : 'Unblocked.'); renderThread(); } }
    } catch (error) { notify(error.message, true); }
  });
  el.addEventListener('input', e => { if (e.target.closest('[data-chat-search]')) { query = e.target.value; renderList(); } });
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
