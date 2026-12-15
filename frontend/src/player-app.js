// The player version: My homework · Calendar · My notes · Film · Strategy · Chat · Health.
// Everything comes from /api/me/..., which the server limits to this player's own items and
// to what the coach shared. Nothing here can change coach data.
import './player.scss';
import './strategy.scss';
import { fieldSvg } from './strategy-field.js';
import { mountChat } from './chat-ui.js';
import { startTour, shouldStart, tourActive, rememberTour } from './tour.js';
import { aiError, mountAiStatus } from './ai-status.js';
import { switchHtml, shortcutMode, readMode, rememberMode, NO_VOICE } from './input-switch.js';
import { voiceButtonState, startDictation, formatTimer } from './voice.js';
import './chat.scss';
import './tour.scss';

const esc = (s = '') => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const PLAYER_PAGES = [
  ['home', 'Home'], ['homework', 'My homework'], ['calendar', 'Calendar'], ['notes', 'My notes'],
  ['film', 'Film'], ['strategy', 'Strategy'], ['chat', 'Chat'], ['settings', 'Settings'],
];
// Health (workouts, check-offs) is planned: see docs/roadmap.md. It is left out of the menu until it exists.
export const PLANNED_PAGES = [['health', 'Health']];
const SOON = {
  health: ['Health is coming soon', 'Your workouts from the coach, check-offs and an estimated calories count. Your health data belongs to you: the coach only sees what you choose to share.'],
};

const today = () => new Date().toISOString().slice(0, 10);
const dayLabel = (iso) => new Date(`${iso}T12:00`).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });

/** Late / due soon / open / done, computed from dates (no AI). */
export function homeworkStatus(h, now = today()) {
  if (h.completed) return 'done';
  if (h.due_date && h.due_date < now) return 'late';
  if (h.due_date) { const days = (new Date(h.due_date) - new Date(now)) / 86400000; if (days <= 3) return 'soon'; }
  return 'open';
}

/** Events grouped by day, in date order. */
export function groupByDay(events) {
  const days = new Map();
  for (const e of [...events].sort((a, b) => (a.start_at || '').localeCompare(b.start_at || ''))) {
    const day = (e.date || e.start_at || '').slice(0, 10);
    if (!days.has(day)) days.set(day, []);
    days.get(day).push(e);
  }
  return [...days.entries()];
}

const STATUS_LABEL = { late: 'Late', soon: 'Due soon', open: 'Open', done: 'Done' };

export function startPlayerApp(root, user) {
  let page = 'home', me = null, cache = {};
  async function api(path, body, method = body === undefined ? 'GET' : 'POST') {
    const res = await fetch(`/api${path}`, { method, headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin', ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
    if (res.status === 401) { location.replace('/login'); throw Error('Please sign in.'); }
    if (res.status === 204) return null;
    const data = await res.json().catch(() => ({}));
    if (!res.ok) { const error = aiError(data); if (error.aiOff) window.dispatchEvent(new CustomEvent('falcon:ai-off')); throw error; }
    return data;
  }
  document.title = 'Home | Falcon Follow-up';
  root.innerHTML = `<div class="player-app">
    <aside class="pa-side"><a class="pa-brand" href="/workspace"><span class="pa-logo">F.</span><span>Falcon<small>Follow-up</small></span></a>
      <nav aria-label="Player pages">${PLAYER_PAGES.map(([id, label]) => `<button type="button" data-page="${id}">${label}${SOON[id] ? ' <small>soon</small>' : ''}</button>`).join('')}</nav>
      <div class="pa-who"><strong data-name>${esc(user.name || user.email)}</strong><small>Player · ${esc(user.email)}</small><button type="button" class="pa-signout" data-signout>Sign out</button></div></aside>
    <main class="pa-main"><header class="pa-top"><h1 data-title>Home</h1><span class="ai-status-slot" data-ai-status aria-live="polite"></span><span class="pa-lock">🔒 Only you and your coach see your homework. Your notes are private to you.</span></header>
      <div class="pa-toast" role="status" hidden></div><section data-content aria-live="polite"></section><section data-chat hidden></section></main></div>`;
  const $ = (s) => root.querySelector(s);
  const toast = (msg, bad) => { const t = $('.pa-toast'); t.textContent = msg; t.className = `pa-toast${bad ? ' bad' : ''}`; t.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, 3000); };

  const homeworkList = (rows) => rows.length ? `<ul class="pa-list">${rows.map(h => { const s = homeworkStatus(h); return `<li class="hw hw-${s}"><span class="hw-chip">${STATUS_LABEL[s]}</span><div><strong>${esc(h.text)}</strong><small>From ${esc(dayLabel(h.date))}${h.due_date ? ` · due ${esc(dayLabel(h.due_date))}` : ' · no due date'}${h.skill && !/^Not /.test(h.skill) ? ` · ${esc(h.skill)}` : ''}</small></div></li>`; }).join('')}</ul>` : '<p class="pa-empty">No homework right now. 🎉</p>';
  const eventList = (events) => events.length ? groupByDay(events).map(([day, list]) => `<div class="pa-day"><h3>${esc(dayLabel(day))}</h3><ul class="pa-list">${list.map(e => `<li class="ev ev-${esc(e.type)}"><span class="ev-type">${esc(e.type)}</span><div><strong>${esc(e.title)}</strong><small>${esc((e.start_at || '').slice(11, 16))}${e.location ? ` · ${esc(e.location)}` : ''}${e.opponent ? ` · vs ${esc(e.opponent)}` : ''}</small></div></li>`).join('')}</ul></div>`).join('') : '<p class="pa-empty">Nothing on the team calendar in the next 6 weeks.</p>';

  const pages = {
    async home() {
      const [hw, events] = await Promise.all([api('/me/homework'), api('/me/calendar')]);
      const open = hw.filter(h => !h.completed);
      return `<div class="pa-hello"><h2>Hi ${esc((me?.player?.name || user.name || '').split(' ')[0] || 'there')} 👋</h2><p>${me?.player ? `#${esc(me.player.number)} · ${esc(me.player.position || '')}` : ''}</p></div>
        <div class="pa-grid"><section class="pa-card"><h3>Homework to do <small>${open.length}</small></h3>${homeworkList(open.slice(0, 4))}<button type="button" class="pa-link" data-page="homework">See all homework →</button></section>
        <section class="pa-card"><h3>Coming up</h3>${eventList(events.slice(0, 5))}<button type="button" class="pa-link" data-page="calendar">Open calendar →</button></section></div>`;
    },
    async homework() {
      const hw = await api('/me/homework');
      return `<section class="pa-card"><p class="pa-help">Homework your coach gave you. Your coach marks it done after you talk about it.</p>${homeworkList(hw)}</section>`;
    },
    async calendar() {
      return `<section class="pa-card"><p class="pa-help">Team practices, games, film and lifts for the next 6 weeks.</p>${eventList(await api('/me/calendar'))}</section>`;
    },
    async notes() {
      const notes = await api('/me/notes');
      return `<section class="pa-card"><p class="pa-help">Private notes for yourself. Your coach can't read them, and they are never sent to AI.</p>
        <div class="input-switch pa-input-switch" role="tablist" aria-label="How do you want to write? Alt+1 to Alt+4" data-pa-switch>${paSwitch()}</div>
        <p class="pa-voice-live" data-pa-voice-live aria-live="polite" hidden></p>
        <form class="pa-note-form" data-note-form><label class="sr-only" for="pa-note">New note</label><textarea id="pa-note" rows="3" maxlength="5000" placeholder="Write a note… e.g. what to ask in the next 1-on-1"></textarea><button type="submit" class="pa-btn">Save note</button></form>
        <ul class="pa-list pa-notes">${notes.map(n => `<li><div><p>${esc(n.body).replace(/\n/g, '<br>')}</p><small>${esc(dayLabel(n.updated_at.slice(0, 10)))}</small></div><button type="button" class="pa-x" data-delete-note="${n.id}" aria-label="Delete note">Delete</button></li>`).join('') || '<li class="pa-empty">No notes yet.</li>'}</ul></section>`;
    },
    async film() {
      const films = cache.films = await api('/me/films');
      return films.length ? `<div class="pa-films">${films.map(f => `<section class="pa-card pa-film"><h3>${esc(f.title)}</h3><small>${esc(f.film_date || '')}</small>${filmPlayer(f)}</section>`).join('')}</div>` : '<section class="pa-card"><p class="pa-empty">Your coach hasn\'t shared any film with you yet.</p></section>';
    },
    async strategy() {
      const boards = await api('/me/strategy');
      if (!boards.length) return '<section class="pa-card"><p class="pa-empty">Your coach hasn\'t shared any strategy boards with you yet.</p></section>';
      const full = await Promise.all(boards.map(b => api(`/me/strategy/${encodeURIComponent(b.id)}`)));
      return full.map(b => `<section class="pa-card pa-board"><h3>${esc(b.title)}</h3><small>${esc([b.date, b.opponent].filter(Boolean).join(' · '))} · view only</small><div class="pa-field">${fieldSvg(b, [], { interactive: false })}</div>${b.notes ? `<p>${esc(b.notes)}</p>` : ''}</section>`).join('');
    },
    health: async () => soon('health'),
    async settings() {
      return `<section class="pa-card pa-settings"><h3>Guided tour</h3><p class="pa-help">A short walk through your pages: homework, calendar, notes, chat, film and strategy. It started by itself once, at your first sign-in.</p>
        <button type="button" class="pa-btn" data-replay-tour>Replay tour</button></section>`;
    },
  };
  // Notes input: Type and Voice work for players. Voice uses only the browser's speech recognition (no AI call);
  // the words land in the box so the player reads them before saving. Pen and Photo are for coach notes for now.
  let storage = null; try { storage = window.localStorage; } catch { /* fine */ }
  const voice = voiceButtonState(window);
  const PA_OFF = { pen: true, photo: true };
  let paMode = readMode(storage), stopVoice = null, voiceStarted = 0, voiceTick = null;
  if (PA_OFF[paMode]) paMode = 'type';
  const paSwitch = () => switchHtml(paMode, { voiceSupported: voice.supported, recording: Boolean(stopVoice), timer: formatTimer(stopVoice ? Date.now() - voiceStarted : 0), off: PA_OFF });
  const redrawSwitch = () => { const box = root.querySelector('[data-pa-switch]'); if (box) box.innerHTML = paSwitch(); };
  function stopPlayerVoice() { stopVoice?.(); stopVoice = null; clearInterval(voiceTick); redrawSwitch(); }
  function choosePlayerInput(mode) {
    if (PA_OFF[mode]) { toast('Pen and photo notes are for coach notes for now. Type, or tap Voice and talk.', true); return; }
    rememberMode(storage, mode);
    if (mode !== 'voice') { stopPlayerVoice(); paMode = mode; redrawSwitch(); $('#pa-note')?.focus(); return; }
    if (!voice.supported) { toast(NO_VOICE, true); return; }
    if (stopVoice) { stopPlayerVoice(); return; }
    paMode = 'voice';
    const box = $('#pa-note'), live = $('[data-pa-voice-live]'), before = box.value.trimEnd();
    try {
      stopVoice = startDictation(window, {
        onText: (final, interim) => { box.value = [before, final].filter(Boolean).join(before ? '\n' : ''); live.hidden = false; live.textContent = interim ? `Hearing: ${interim}` : 'Listening… tap Voice again to stop.'; },
        onEnd: () => { live.textContent = 'Read it over, fix anything, then Save note.'; },
        onError: (message) => { toast(message, true); stopPlayerVoice(); },
      });
    } catch (error) { toast(error.message, true); return; }
    voiceStarted = Date.now(); live.hidden = false; live.textContent = 'Listening… tap Voice again to stop.';
    voiceTick = setInterval(() => { const l = root.querySelector('.input-mode.recording .im-label'); if (l) l.textContent = formatTimer(Date.now() - voiceStarted); }, 250);
    redrawSwitch();
  }
  document.addEventListener('keydown', e => { const mode = shortcutMode(e); if (mode && page === 'notes') { e.preventDefault(); choosePlayerInput(mode); } });
  const soon = (id) => `<section class="pa-card pa-soon"><h2>${SOON[id][0]}</h2><p>${SOON[id][1]}</p></section>`;
  function filmPlayer(f) {
    if (f.source_type === 'upload' && f.playable) return `<video controls preload="metadata" src="/api/films/${f.id}/stream"></video>`;
    if (f.link_kind === 'youtube' && f.embed_id) return `<iframe title="${esc(f.title)}" src="https://www.youtube-nocookie.com/embed/${esc(f.embed_id)}" allowfullscreen loading="lazy"></iframe>`;
    if (f.link_kind === 'vimeo' && f.embed_id) return `<iframe title="${esc(f.title)}" src="https://player.vimeo.com/video/${esc(f.embed_id)}" allowfullscreen loading="lazy"></iframe>`;
    if (f.link) return `<a class="pa-btn" href="${esc(f.link)}" target="_blank" rel="noopener noreferrer">Open film</a>`;
    return '<p class="pa-empty">This film can\'t play in the browser yet.</p>';
  }

  let showTicket = 0;
  async function show(next) {
    const ticket = ++showTicket;   // a slower, older page load must never replace the page the player opened last
    page = next;
    $('[data-chat]').hidden = page !== 'chat'; $('[data-content]').hidden = page === 'chat';
    if (page === 'chat') chat.show(); else chat.hide();
    const label = (PLAYER_PAGES.find(([id]) => id === page) || PLANNED_PAGES.find(([id]) => id === page) || [page, page])[1];
    root.querySelectorAll('[data-page]').forEach(b => b.closest('nav') && b.setAttribute('aria-current', String(b.dataset.page === page)));
    $('[data-title]').textContent = label; document.title = `${label} | Falcon Follow-up`;
    if (page === 'chat') return;
    $('[data-content]').innerHTML = '<p class="pa-empty">Loading…</p>';
    let html;
    try { html = await pages[page](); }
    catch (error) { html = `<section class="pa-card"><p class="pa-empty">${esc(error.message)}</p></section>`; }
    if (ticket === showTicket) $('[data-content]').innerHTML = html;
  }

  mountAiStatus(root.querySelector("[data-ai-status]"), { api, role: "player" }); // players see only "AI help isn't available right now"
  root.addEventListener('click', async e => {
    const input = e.target.closest('[data-pa-switch] [data-input]'); if (input) { choosePlayerInput(input.dataset.input); return; }
    const nav = e.target.closest('[data-page]'); if (nav) { stopPlayerVoice(); show(nav.dataset.page); return; }
    if (e.target.closest('[data-replay-tour]')) { runTour(); return; }
    if (e.target.closest('[data-signout]')) { await fetch('/api/auth/logout', { method: 'POST' }).catch(() => {}); location.replace('/login'); return; }
    const del = e.target.closest('[data-delete-note]');
    if (del && confirm('Delete this note?')) { try { await api(`/me/notes/${del.dataset.deleteNote}`, undefined, 'DELETE'); toast('Note deleted.'); show('notes'); } catch (error) { toast(error.message, true); } }
  });
  root.addEventListener('submit', async e => {
    if (!e.target.closest('[data-note-form]')) return;
    e.preventDefault();
    const box = $('#pa-note'); if (!box.value.trim()) return;
    try { await api('/me/notes', { body: box.value }); toast('Note saved.'); show('notes'); } catch (error) { toast(error.message, true); }
  });
  const chat = mountChat($('[data-chat]'), { me: user, api, notify: toast,
    onUnread: (n) => { const b = root.querySelector('[data-page="chat"]'); b.innerHTML = `Chat${n ? ` <i class="chat-unread-nav">${n > 99 ? '99+' : n}</i>` : ''}`; },
    openAttachment: (a) => show(a.kind === 'film' ? 'film' : 'strategy') });
  // The player tour: once per account, at the first sign-in; finished or closed is remembered on the account.
  function runTour() {
    startTour('player', { onEnd: (how) => { user.tours = { ...user.tours, player: how }; rememberTour('player', how).catch(() => {}); } });
  }
  api('/me').then(data => { me = data; if (data.player) $('[data-name]').textContent = data.player.name; if (!showTicket) show('home');
    if (shouldStart(user, 'player') && !tourActive()) setTimeout(runTour, 500); })
    .catch(error => { $('[data-content]').innerHTML = `<section class="pa-card"><p class="pa-empty">${esc(error.message)}</p></section>`; });
}
