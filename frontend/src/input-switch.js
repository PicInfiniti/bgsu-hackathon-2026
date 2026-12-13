// One input switcher for notes (coach note editor and player notes): Type | Voice | Pen | Photo.
// Same size for each; Voice starts recording with one tap (red, with a timer) and stops with the next.
// Shortcuts (desktop): Alt+1 Type, Alt+2 Voice (start/stop), Alt+3 Pen, Alt+4 Photo. The last mode is remembered.
export const INPUT_MODES = [
  { id: 'type', label: 'Type', key: '1', icon: '⌨' },
  { id: 'voice', label: 'Voice', key: '2', icon: '🎙' },
  { id: 'pen', label: 'Pen', key: '3', icon: '✎' },
  { id: 'photo', label: 'Photo', key: '4', icon: '📷' },
];
export const NO_VOICE = 'Voice needs speech recognition in the browser (Chrome, Edge or Safari). It is not available here, so type instead. No recording is sent anywhere.';
const STORE = 'falcon.noteInput.v1';

/** The switcher's HTML. `recording` turns Voice red with a timer; `off` lists modes that can't be used here. */
export function switchHtml(current, { voiceSupported = true, recording = false, timer = '0:00', off = {} } = {}) {
  return INPUT_MODES.map(m => {
    const unavailable = (m.id === 'voice' && !voiceSupported) || off[m.id];
    const rec = m.id === 'voice' && recording;
    const label = rec ? `Stop recording (${timer})` : unavailable ? `${m.label}: not available here` : m.id === 'voice' ? 'Voice: tap to start recording' : `Write with ${m.label.toLowerCase()}`;
    return `<button type="button" role="tab" class="input-mode${rec ? ' recording' : ''}${unavailable ? ' unavailable' : ''}" data-input="${m.id}"
      aria-selected="${current === m.id}" aria-label="${label} (Alt+${m.key})" title="${label} · Alt+${m.key}" ${rec ? 'aria-pressed="true"' : ''}>
      <span class="im-icon" aria-hidden="true">${rec ? '●' : m.icon}</span><span class="im-label">${rec ? timer : m.label}</span></button>`;
  }).join('');
}

/** Alt+1..4 → the mode id, otherwise null. */
export function shortcutMode(event) {
  if (!event.altKey || event.ctrlKey || event.metaKey) return null;
  const digit = /^Digit([1-4])$/.exec(event.code || '')?.[1] || (/^[1-4]$/.test(event.key) ? event.key : null);
  return INPUT_MODES.find(m => m.key === digit)?.id || null;
}

export function readMode(storage, fallback = 'type') {
  try { const v = storage?.getItem(STORE); return INPUT_MODES.some(m => m.id === v) ? v : fallback; } catch { return fallback; }
}
export function rememberMode(storage, mode) { try { storage?.setItem(STORE, mode); } catch { /* works without storage */ } }
