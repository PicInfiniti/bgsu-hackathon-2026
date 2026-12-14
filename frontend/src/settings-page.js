// Settings page: only settings that change how the app behaves.
import { smallPhoto } from './profile-menu.js';
import { KIND_LABELS } from './bell.js';

const esc = (s = '') => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const ROLES = ['Head coach', 'Offensive coordinator', 'Defensive coordinator', 'Special teams coordinator', 'Position coach', 'Graduate assistant', 'Analyst', 'Other'];

const n = (v) => Number(v || 0).toLocaleString('en-US');

/** What is left: monthly budget or total allowance, with an estimate of Ask questions left. */
function leftLine(u) {
  const a = u.allowance || { mode: 'monthly', limit: u.budget, remaining: u.remaining, percent_used: u.percent_used, warning: u.warning };
  if (!a.limit) return a.mode === 'total' ? '<p class="muted">No total allowance set. Enter one below to see what is left.</p>'
    : '<p class="muted">No monthly budget set. Set one below to see what is left.</p>';
  const when = a.mode === 'total' ? (a.start_date ? ` since ${esc(a.start_date)}` : ' in total') : ' this month';
  const tail = a.mode === 'monthly' && u.resets_on ? ` Resets ${esc(u.resets_on)}.` : '';
  const before = a.mode === 'total' && a.already_used ? ` Includes ${n(a.already_used)} used before tracking started.` : '';
  const asks = a.questions_left != null
    ? `<p class="usage-asks">About <strong>${n(a.questions_left)}</strong> more Ask question${a.questions_left === 1 ? '' : 's'} left <span class="muted">(estimate: tokens left ÷ ${n(a.average_call_tokens)}, the average of your last ${n(a.average_based_on?.calls)} ${a.average_based_on?.feature === 'Ask Aivana' ? 'Ask' : 'AI'} call${a.average_based_on?.calls === 1 ? '' : 's'})</span></p>`
    : '<p class="muted">The number of Ask questions left appears after your first AI call.</p>';
  return `<p class="usage-left ${a.warning ? 'warn' : ''}"><strong>${n(a.remaining)}</strong> of ${n(a.limit)} tokens left${when} (${a.percent_used}% used)${a.warning ? ' · Over 80% of your budget' : ''}.${tail}${before}</p>${asks}`;
}

/** The "AI usage" card body: today, this month, by feature, and what is left. Coaches only. */
export function usageCard(u) {
  if (!u) return '<p class="muted">Loading AI usage…</p>';
  const left = leftLine(u);
  const rows = u.by_feature.map(f => `<tr><td>${esc(f.feature)}</td><td>${n(f.calls)}</td><td>${n(f.tokens)}</td></tr>`).join('') || '<tr><td colspan="3" class="muted">No AI calls this month.</td></tr>';
  const est = u.month.estimated_calls ? `<p class="muted">${u.month.estimated_calls} call${u.month.estimated_calls === 1 ? '' : 's'} had no usage numbers from Aivana and are estimated (about 4 characters per token).</p>` : '';
  return `${left}<div class="usage-totals"><span>Today<strong>${n(u.today.tokens)}</strong><small>${n(u.today.calls)} calls</small></span><span>This month<strong>${n(u.month.tokens)}</strong><small>${n(u.month.calls)} calls</small></span></div>
    <table class="usage-table"><thead><tr><th>Feature</th><th>Calls</th><th>Tokens</th></tr></thead><tbody>${rows}</tbody></table>${est}
    <p class="muted">${esc(u.source)} ${esc(u.balance_note)}${u.private_mode ? ' Private mode is on, so AI features use 0 tokens right now.' : ''}</p>`;
}

export function renderSettings(root, { getSettings, saveSettings, notify, onChanged, replayTour }) {
  const s = getSettings();
  const b = s.ai_budget || {};
  const p = s.profile || {}, team = s.team || {}, season = s.season || { start: '08-01', end: '01-31' }, cal = s.calendar || {}, privacy = s.privacy || {};
  let photo = p.photo || null;
  root.innerHTML = `<div class="section-heading"><div><p class="eyebrow">YOUR WORKSPACE</p><h2 id="settings-title" tabindex="-1">Settings</h2><p>Saved on this computer for the local demo.</p></div></div>
  <div class="settings-grid">
    <form class="panel settings-card" data-settings-form="profile"><h3>Profile</h3>
      <div class="settings-photo"><span class="pp-photo small">${photo ? `<img src="${photo}" alt="">` : esc((p.name || 'Coach').split(/\s+/).map(w => w[0]).slice(0, 2).join('').toUpperCase())}</span><label>Photo<input type="file" name="photo" accept="image/png,image/jpeg"></label>${photo ? '<label class="check-line"><input type="checkbox" name="remove"> Remove</label>' : ''}</div>
      <label>Name<input name="name" maxlength="80" value="${esc(p.name || '')}" placeholder="Coach Reed"></label>
      <label>Role<select name="role"><option value="">—</option>${ROLES.map(r => `<option ${r === p.role ? 'selected' : ''}>${r}</option>`).join('')}</select></label>
      <p class="muted">Shown in the account menu.</p><button class="primary compact" type="submit">Save profile</button></form>
    <form class="panel settings-card" data-settings-form="team"><h3>Team &amp; season</h3>
      <label>Team name<input name="team" maxlength="80" value="${esc(team.name || '')}" placeholder="Falcons"></label>
      <div class="form-row"><label>Season starts<input name="start" pattern="\\d{2}-\\d{2}" value="${esc(season.start)}" placeholder="08-01"></label><label>Season ends<input name="end" pattern="\\d{2}-\\d{2}" value="${esc(season.end)}" placeholder="01-31"></label></div>
      <label>Game day<select name="game_day"><option value="saturday" ${s.game_day === 'saturday' ? 'selected' : ''}>Saturday</option><option value="friday" ${s.game_day === 'friday' ? 'selected' : ''}>Friday</option></select></label>
      <p class="muted">The season sets the default export range. Game day sets the day labels (Game day − 1…).</p><button class="primary compact" type="submit">Save team &amp; season</button></form>
    <form class="panel settings-card" data-settings-form="calendar"><h3>Calendar</h3>
      <label>Open the schedule in<select name="default_view">${['day', 'week', 'month'].map(v => `<option value="${v}" ${cal.default_view === v ? 'selected' : ''}>${v[0].toUpperCase() + v.slice(1)} view</option>`).join('')}</select></label>
      <label class="check-line"><input type="checkbox" name="show_homework" ${cal.show_homework !== false ? 'checked' : ''}> Show assignment deadlines on the calendar</label>
      <button class="primary compact" type="submit">Save calendar</button></form>
    <form class="panel settings-card" data-settings-form="privacy"><h3>Privacy &amp; notifications</h3>
      <label class="check-line"><input type="checkbox" name="private_mode" ${privacy.private_mode !== false ? 'checked' : ''}> <strong>Private mode</strong>: make no AI calls at all</label>
      <p class="muted">On by default. When off, Live features send text to Aivana with player names, nicknames and jersey numbers replaced by codes (for example P02a); the answer is mapped back on this computer. Stored notes and names are encrypted when DATA_ENCRYPTION_KEY is set.</p>
      <label class="check-line"><input type="checkbox" name="hold_back_health" ${privacy.hold_back_health !== false ? 'checked' : ''}> Keep health and insurance sentences on this computer</label>
      <p class="muted">On by default. Before a note goes to Aivana to find homework, sentences with words such as injury, medical, trainer or insurance are taken out by code. Add a record for them by hand.</p>
      <label>Delete unapproved drafts after<input name="keep_drafts_days" type="number" min="1" max="3650" step="1" value="${esc(privacy.keep_drafts_days ?? '')}" placeholder="days (empty: keep them)"></label>
      <p class="muted">Off by default. Drafts you never approved (a copy of the note and the AI answer) are deleted after this many days. Approved records stay.</p>
      <label class="check-line"><input type="checkbox" name="export_names" ${privacy.export_names ? 'checked' : ''}> Include player names in calendar exports</label>
      <p class="muted">Off by default, so a shared calendar shows "Assignment due" without names. You can still change it for one export.</p>
      <fieldset class="settings-kinds"><legend>Show on the bell</legend>${Object.entries(KIND_LABELS).map(([k, v]) => `<label class="check-line"><input type="checkbox" name="kind_${k}" ${s.notification_kinds?.[k] !== false ? 'checked' : ''}> ${esc(v)}</label>`).join('')}</fieldset>
      <button class="primary compact" type="submit">Save privacy &amp; notifications</button></form>
    <form class="panel settings-card" data-settings-form="ai"><h3>AI usage</h3><div data-usage>${usageCard(null)}</div>
      <label>Count against<select name="mode"><option value="monthly" ${b.mode !== 'total' ? 'selected' : ''}>A monthly budget (resets on the 1st)</option><option value="total" ${b.mode === 'total' ? 'selected' : ''}>A total allowance (for example the 1M free tokens)</option></select></label>
      <label data-for-mode="monthly" ${b.mode === 'total' ? 'hidden' : ''}>Monthly token budget<input name="monthly_tokens" type="number" min="1000" max="100000000" step="1000" value="${esc(b.monthly_tokens ?? '')}" placeholder="for example 200000"></label>
      <label data-for-mode="total" ${b.mode !== 'total' ? 'hidden' : ''}>Total allowance (tokens)<input name="total_tokens" type="number" min="1000" max="1000000000" step="1000" value="${esc(b.total_tokens ?? '')}" placeholder="for example 1000000"></label>
      <div class="form-row" data-for-mode="total" ${b.mode !== 'total' ? 'hidden' : ''}><label>Counting from<input name="start_date" type="date" value="${esc(b.start_date ?? '')}"></label><label>Already used before then<input name="already_used" type="number" min="0" max="1000000000" value="${esc(b.already_used || '')}" placeholder="from the Billing page"></label></div>
      <p class="muted">Aivana gives each student 1M free tokens but doesn't tell apps the balance. Copy "used" from its Billing page once so the count lines up. Leave a number empty for none.</p><button class="primary compact" type="submit">Save budget</button></form>
    <section class="panel settings-card"><h3>Guided tour</h3><p class="muted">The tour you saw at your first sign-in: notes, calendar, chat, film and strategy. It is remembered on your account, so it only starts by itself once.</p>
      <button class="secondary compact" type="button" data-replay-tour>Replay tour</button></section>
  </div>`;
  root.querySelector('[data-replay-tour]')?.addEventListener('click', () => replayTour?.());
  fetch('/api/ai-usage', { credentials: 'same-origin' }).then(r => r.ok ? r.json() : null).then(u => {
    const box = root.querySelector('[data-usage]');
    if (box) box.innerHTML = u ? usageCard(u) : '<p class="muted">AI usage is not available.</p>';
  }).catch(() => {});
  root.querySelector('select[name="mode"]')?.addEventListener('change', (e) => {
    root.querySelectorAll('[data-for-mode]').forEach(el => { el.hidden = el.dataset.forMode !== e.target.value; });
  });
  root.onsubmit = async (e) => {
    e.preventDefault();
    const form = e.target, f = new FormData(form), which = form.dataset.settingsForm;
    try {
      if (which === 'profile') {
        const file = f.get('photo');
        if (f.get('remove')) photo = null; else if (file?.size) photo = await smallPhoto(file);
        await saveSettings({ profile: { name: f.get('name') || null, role: f.get('role') || null, photo } });
      } else if (which === 'team') {
        await saveSettings({ team: { name: f.get('team') || null }, season: { start: f.get('start'), end: f.get('end') }, game_day: f.get('game_day') });
      } else if (which === 'calendar') {
        await saveSettings({ calendar: { default_view: f.get('default_view'), show_homework: f.get('show_homework') === 'on' } });
      } else if (which === 'ai') {
        const num = (k) => (f.get(k) ? Number(f.get(k)) : null);
        await saveSettings({ ai_budget: { mode: f.get('mode'), monthly_tokens: num('monthly_tokens'), total_tokens: num('total_tokens'),
          start_date: f.get('start_date') || null, already_used: num('already_used') || 0 } });
      } else {
        await saveSettings({ privacy: { export_names: f.get('export_names') === 'on', private_mode: f.get('private_mode') === 'on', hold_back_health: f.get('hold_back_health') === 'on', keep_drafts_days: f.get('keep_drafts_days') ? Number(f.get('keep_drafts_days')) : null }, notification_kinds: Object.fromEntries(Object.keys(KIND_LABELS).map(k => [k, f.get(`kind_${k}`) === 'on'])) });
      }
      notify('Settings saved.');
      onChanged?.();
      renderSettings(root, { getSettings, saveSettings, notify, onChanged, replayTour });
    } catch (error) { notify(error.message, true); }
  };
}
