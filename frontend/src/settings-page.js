// Settings page: only settings that change how the app behaves.
import { smallPhoto } from './profile-menu.js';
import { KIND_LABELS } from './bell.js';

const esc = (s = '') => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const ROLES = ['Head coach', 'Offensive coordinator', 'Defensive coordinator', 'Special teams coordinator', 'Position coach', 'Graduate assistant', 'Analyst', 'Other'];

const n = (v) => Number(v || 0).toLocaleString('en-US');

/** The "AI usage" card body: today, this month, by feature, and what is left of the monthly budget. Coaches only. */
export function usageCard(u) {
  if (!u) return '<p class="muted">Loading AI usage…</p>';
  const left = u.budget ? `<p class="usage-left ${u.warning ? 'warn' : ''}"><strong>${n(u.remaining)}</strong> of ${n(u.budget)} tokens left this month (${u.percent_used}% used)${u.warning ? ' · Over 80% of your budget' : ''}. Resets ${u.resets_on}.</p>`
    : '<p class="muted">No monthly budget set. Set one below to see what is left.</p>';
  const rows = u.by_feature.map(f => `<tr><td>${esc(f.feature)}</td><td>${n(f.calls)}</td><td>${n(f.tokens)}</td></tr>`).join('') || '<tr><td colspan="3" class="muted">No AI calls this month.</td></tr>';
  const est = u.month.estimated_calls ? `<p class="muted">${u.month.estimated_calls} call${u.month.estimated_calls === 1 ? '' : 's'} had no usage numbers from Aivana and are estimated (about 4 characters per token).</p>` : '';
  return `${left}<div class="usage-totals"><span>Today<strong>${n(u.today.tokens)}</strong><small>${n(u.today.calls)} calls</small></span><span>This month<strong>${n(u.month.tokens)}</strong><small>${n(u.month.calls)} calls</small></span></div>
    <table class="usage-table"><thead><tr><th>Feature</th><th>Calls</th><th>Tokens</th></tr></thead><tbody>${rows}</tbody></table>${est}
    <p class="muted">${esc(u.source)} ${esc(u.balance_note)}${u.private_mode ? ' Private mode is on, so AI features use 0 tokens right now.' : ''}</p>`;
}

export function renderSettings(root, { getSettings, saveSettings, notify, onChanged }) {
  const s = getSettings();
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
      <label class="check-line"><input type="checkbox" name="export_names" ${privacy.export_names ? 'checked' : ''}> Include player names in calendar exports</label>
      <p class="muted">Off by default, so a shared calendar shows "Assignment due" without names. You can still change it for one export.</p>
      <fieldset class="settings-kinds"><legend>Show on the bell</legend>${Object.entries(KIND_LABELS).map(([k, v]) => `<label class="check-line"><input type="checkbox" name="kind_${k}" ${s.notification_kinds?.[k] !== false ? 'checked' : ''}> ${esc(v)}</label>`).join('')}</fieldset>
      <button class="primary compact" type="submit">Save privacy &amp; notifications</button></form>
    <form class="panel settings-card" data-settings-form="ai"><h3>AI usage</h3><div data-usage>${usageCard(null)}</div>
      <label>Monthly token budget<input name="monthly_tokens" type="number" min="1000" max="100000000" step="1000" value="${esc(s.ai_budget?.monthly_tokens ?? '')}" placeholder="for example 1000000"></label>
      <p class="muted">Aivana gives each student 1M free tokens. Leave empty for no budget.</p><button class="primary compact" type="submit">Save budget</button></form>
  </div>`;
  fetch('/api/ai-usage', { credentials: 'same-origin' }).then(r => r.ok ? r.json() : null).then(u => {
    const box = root.querySelector('[data-usage]');
    if (box) box.innerHTML = u ? usageCard(u) : '<p class="muted">AI usage is not available.</p>';
  }).catch(() => {});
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
        const value = f.get('monthly_tokens');
        await saveSettings({ ai_budget: { monthly_tokens: value ? Number(value) : null } });
      } else {
        await saveSettings({ privacy: { export_names: f.get('export_names') === 'on', private_mode: f.get('private_mode') === 'on' }, notification_kinds: Object.fromEntries(Object.keys(KIND_LABELS).map(k => [k, f.get(`kind_${k}`) === 'on'])) });
      }
      notify('Settings saved.');
      onChanged?.();
      renderSettings(root, { getSettings, saveSettings, notify, onChanged });
    } catch (error) { notify(error.message, true); }
  };
}
