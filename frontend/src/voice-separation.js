// "Separate voices" (ICA) for a recording made with 2 or more microphones.
// The server separates the tracks on this computer; the coach listens and says who each one is.
// Nothing is named automatically, and audio never goes to Aivana.
const esc = (s = '') => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/** One line per labelled track, for the note. Unlabelled tracks are left out. */
export function trackSummary(tracks) {
  const named = tracks.filter(t => t.label);
  return named.length ? `[Separated voices] ${named.map(t => `Track ${t.index}: ${t.label}`).join(' · ')}` : '';
}

export function mountVoiceSeparation(el, { api, notify, players, onAdd }) {
  let tracks = [];
  el.innerHTML = `<details class="ica-box"><summary>Experimental: separate voices from a recording with 2+ microphones (ICA)</summary>
    <p class="muted">ICA needs at least as many microphones as people talking. It gives one audio track per voice; it does not write text and cannot tell who is speaking: you listen and choose. The recording is processed on this computer and never sent to Aivana.</p>
    <div class="form-row"><label>WAV recording<input type="file" accept=".wav,audio/wav" data-ica-file></label>
      <label>People talking<select data-ica-speakers>${[2, 3, 4, 5, 6].map(n => `<option>${n}</option>`).join('')}</select></label></div>
    <button type="button" class="secondary compact" data-ica-run>Separate voices</button>
    <div data-ica-tracks></div></details>`;
  const $ = (s) => el.querySelector(s);
  const options = ['Coach', ...players.map(p => p.name), 'Other'];
  function render() {
    $('[data-ica-tracks]').innerHTML = tracks.length ? `<ol class="ica-tracks">${tracks.map(t => `<li><audio controls src="data:audio/wav;base64,${t.wav_base64}"></audio>
      <label>Track ${t.index} is<select data-ica-label="${t.index}"><option value="">Choose who…</option>${options.map(o => `<option ${o === t.label ? 'selected' : ''}>${esc(o)}</option>`).join('')}</select></label></li>`).join('')}</ol>
      <button type="button" class="secondary compact" data-ica-add>Add speaker labels to the note</button>` : '';
  }
  el.addEventListener('click', async (e) => {
    if (e.target.closest('[data-ica-run]')) {
      const file = $('[data-ica-file]').files[0];
      if (!file) { notify('Choose a WAV recording first.', true); return; }
      const wav_base64 = await new Promise((resolve, reject) => { const r = new FileReader(); r.onload = () => resolve(String(r.result).split(',')[1] || ''); r.onerror = reject; r.readAsDataURL(file); });
      try {
        const result = await api('/voice/separate', { wav_base64, speakers: Number($('[data-ica-speakers]').value) });
        tracks = result.tracks; render(); notify(result.note);
      } catch (error) { tracks = []; render(); notify(error.message, true); }
    }
    if (e.target.closest('[data-ica-add]')) { const line = trackSummary(tracks); if (line) onAdd(line); else notify('Choose who is on at least one track.', true); }
  });
  el.addEventListener('change', (e) => { const s = e.target.closest('[data-ica-label]'); if (s) { const t = tracks.find(x => x.index === Number(s.dataset.icaLabel)); if (t) t.label = s.value || null; } });
  return { reset() { tracks = []; render(); } };
}
