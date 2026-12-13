// When AI can't be used (out of tokens, busy, key problem, Aivana down): a friendly banner in place of the AI answer,
// a small "AI off" pill with Retry in the header, and (coach only) notices at 80% and 95% of the AI budget.
// Nothing here blocks the rest of the app: notes, schedule, film, chat and manual entry keep working.
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const PLAYER_TEXT = "AI help isn't available right now. Your notes are safe.";
export const OUT_OF_TOKENS = 'Aivana is out of tokens for now. Your notes are safe. You can keep working without AI.';
export const BILLING_URL = 'https://developers.aivana.ai';
const DEFAULT_TEXT = {
  out_of_tokens: OUT_OF_TOKENS,
  busy: 'Aivana is busy right now. Your notes are safe. Try again in a moment.',
  key: "AI can't connect: the Aivana key needs attention. Your notes are safe. You can keep working without AI.",
  unavailable: "Aivana isn't answering right now. Your notes are safe. You can keep working without AI.",
};
export const OFF_KINDS = Object.keys(DEFAULT_TEXT);
const PILL = { out_of_tokens: 'AI off · out of tokens', busy: 'AI busy', key: 'AI off · key', unavailable: 'AI off' };

/** Error from an API answer that says AI is off; keeps the kind so screens can show the banner. */
export function aiError(data, fallback = 'Something went wrong.') {
  const error = Error(typeof data?.detail === 'string' ? data.detail : fallback);
  if (OFF_KINDS.includes(data?.ai_off)) Object.assign(error, { aiOff: data.ai_off, retryAfter: data.retry_after || null, reason: data.reason || null });
  return error;
}

export function messageFor(info, role = 'coach') {
  if (role !== 'coach') return PLAYER_TEXT;
  const kind = info?.aiOff || info?.ai_off;
  if (kind === 'busy' && (info.retryAfter || info.retry_after)) return `Aivana is busy right now. Your notes are safe. Try again in ${info.retryAfter || info.retry_after} seconds.`;
  return info?.message || info?.detail || DEFAULT_TEXT[kind] || OUT_OF_TOKENS;
}

/** The banner shown in place of an AI answer. Coach: what to do next. Player: one plain line. */
export function aiOffBanner(info, role = 'coach', { retry = true } = {}) {
  const kind = info?.aiOff || info?.ai_off;
  const coach = role === 'coach';
  const next = !coach ? '' : kind === 'out_of_tokens'
    ? (info?.reason === 'budget'
      ? '<p>Your AI budget in Settings is used up. Raise it in <button type="button" class="link-button" data-open-ai-usage>Settings → AI usage</button>.</p>'
      : `<p>Add tokens on Aivana's <a href="${BILLING_URL}" target="_blank" rel="noopener noreferrer">Billing page</a>, then press Retry. Track use in <button type="button" class="link-button" data-open-ai-usage>Settings → AI usage</button>.</p>`)
    : kind === 'key' ? '<p>Check the Aivana key in the backend settings, then press Retry.</p>' : '';
  return `<div class="ai-off-banner" role="status" data-ai-off="${esc(kind || '')}"><span class="ai-off-mark" aria-hidden="true">✦</span><div><strong>${esc(messageFor(info, role))}</strong>${next}</div>${retry ? '<button type="button" class="secondary compact" data-ai-retry>Retry</button>' : ''}</div>`;
}

/** Budget notice for the coach: 80% and 95% (and 100% = out of tokens). */
export function budgetNotice(status) {
  const n = status?.notice;
  if (n === 95) return { level: 95, text: `AI budget ${Math.round(status.percent_used)}% used. Only a little is left this month.` };
  if (n === 80) return { level: 80, text: `AI budget ${Math.round(status.percent_used)}% used.` };
  return null;
}

/** The header pill: "AI off" with Retry, or the coach's 80%/95% notice. */
export function mountAiStatus(slot, { api, role = 'coach', openUsage = () => {}, storage = null, onChange = () => {} } = {}) {
  let status = null;
  const seenKey = () => `falcon.aiNotice.${new Date().toISOString().slice(0, 7)}`;
  function render() {
    if (!slot) return;
    const notice = role === 'coach' ? budgetNotice(status) : null;
    let dismissed = 0; try { dismissed = Number(storage?.getItem(seenKey()) || 0); } catch { /* fine */ }
    if (status?.ai_off) {
      slot.innerHTML = `<span class="ai-pill off" role="status" title="${esc(messageFor(status, role))}"><span class="ai-dot" aria-hidden="true"></span><span class="ai-long">${esc(PILL[status.ai_off] || 'AI off')}</span><span class="ai-short">AI off</span><button type="button" data-ai-retry aria-label="Retry AI">Retry</button></span>`;
    } else if (notice && notice.level > dismissed) {
      slot.innerHTML = `<span class="ai-pill warn level-${notice.level}" role="status"><button type="button" class="ai-pill-text" data-open-ai-usage title="${esc(notice.text)}"><span class="ai-long">${esc(notice.text)}</span><span class="ai-short">AI ${Math.round(status.percent_used)}%</span></button><button type="button" data-ai-dismiss="${notice.level}" aria-label="Hide this notice">×</button></span>`;
    } else slot.innerHTML = '';
    onChange(status);
  }
  async function refresh(method) {
    try { status = await api('/ai/status', method === 'POST' ? {} : undefined, method || 'GET'); } catch { /* the pill is optional */ }
    render(); return status;
  }
  slot?.addEventListener('click', e => {
    if (e.target.closest('[data-ai-retry]')) { refresh('POST'); return; }
    const d = e.target.closest('[data-ai-dismiss]'); if (d) { try { storage?.setItem(seenKey(), d.dataset.aiDismiss); } catch { /* fine */ } render(); return; }
    if (e.target.closest('[data-open-ai-usage]')) openUsage();
  });
  window.addEventListener('falcon:ai-off', () => refresh());
  window.addEventListener('falcon:ai-used', () => refresh());
  refresh();
  return { refresh, retry: () => refresh('POST'), get status() { return status; } };
}
