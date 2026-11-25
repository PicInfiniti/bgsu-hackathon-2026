// Voice and video calls inside chat. Browser to browser (WebRTC): audio and video never pass
// through our server and are encrypted on the way (DTLS-SRTP). Nothing is recorded or sent to AI.
// The server only relays the handshake between members of the chat.
const esc = (s = '') => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/** Tile grid columns for n people: 1, 2, then 2 or 3 per row. */
export const gridColumns = (n) => (n <= 1 ? 1 : n <= 4 ? 2 : 3);

export function createCalls({ me, send, api, notify, nameOf = () => 'Someone', onChange = () => {} }) {
  let call = null, ring = null, ice = null;
  const layer = document.createElement('div');
  layer.className = 'call-layer';
  document.body.append(layer);

  async function iceServers() {
    if (!ice) ice = await api('/chat/call-config').then(c => c.ice_servers).catch(() => []);
    return ice;
  }
  async function media(kind) {
    // Mic/camera permission is asked only now, when you start or accept a call.
    try { return await navigator.mediaDevices.getUserMedia(kind === 'video' ? { audio: true, video: { width: 640, height: 480 } } : { audio: true }); }
    catch { notify(kind === 'video' ? 'Allow the microphone and camera to join the call.' : 'Allow the microphone to join the call.', true); return null; }
  }

  function render() {
    if (!call) { layer.innerHTML = ringHtml(); return; }
    const people = [{ id: me.id, name: 'You', stream: call.local, self: true }, ...[...call.peers.entries()].map(([id, p]) => ({ id, name: nameOf(id), stream: p.stream }))];
    const status = call.status || (call.peers.size ? `${call.media === 'video' && !call.voiceOnly ? 'Video' : 'Voice'} call` : 'Calling…');
    layer.innerHTML = `${ringHtml()}<div class="call-screen" role="dialog" aria-label="Call">
      <header><strong>${esc(call.title)}</strong><span>${esc(status)}</span><small>🔒 Direct and encrypted · not recorded · never sent to AI</small></header>
      <div class="call-tiles" style="--cols:${gridColumns(people.length)}">${people.map(p => `<figure class="call-tile ${p.self ? 'self' : ''}" data-tile="${p.id}">
        <video autoplay playsinline ${p.self ? 'muted' : ''}></video><span class="call-initials">${esc(p.name.slice(0, 1))}</span><figcaption>${esc(p.name)}${p.self && call.muted ? ' · muted' : ''}</figcaption></figure>`).join('')}</div>
      <footer class="call-controls">
        <button type="button" data-call="mute" aria-pressed="${call.muted}">${call.muted ? '🔇 Unmute' : '🎤 Mute'}</button>
        ${call.media === 'video' && !call.voiceOnly ? `<button type="button" data-call="camera" aria-pressed="${call.cameraOff}">${call.cameraOff ? '📷 Camera on' : '📷 Camera off'}</button><button type="button" data-call="voice">🎧 Voice only</button>` : ''}
        <button type="button" class="call-leave" data-call="leave">📞 Leave</button></footer></div>`;
    for (const p of people) {
      const tile = layer.querySelector(`[data-tile="${p.id}"]`);
      const video = tile?.querySelector('video');
      if (video && p.stream) { video.srcObject = p.stream; const hasVideo = p.stream.getVideoTracks().some(t => t.enabled && t.readyState === 'live'); tile.classList.toggle('no-video', !hasVideo || (p.self && (call.cameraOff || call.voiceOnly))); }
      else tile?.classList.add('no-video');
    }
  }
  const ringHtml = () => ring ? `<div class="call-ring" role="alertdialog" aria-label="Incoming call"><div class="call-ring-pulse">${ring.media === 'video' ? '🎥' : '📞'}</div>
      <div><strong>${esc(ring.caller)}</strong><span>${ring.media === 'video' ? 'Video call' : 'Voice call'}${ring.chat_title ? ` · ${esc(ring.chat_title)}` : ''}</span></div>
      <button type="button" class="call-accept" data-ring="accept">Accept</button><button type="button" class="call-decline" data-ring="decline">Decline</button></div>` : '';

  async function peer(id, initiator) {
    if (call.peers.has(id)) return call.peers.get(id);
    const pc = new RTCPeerConnection({ iceServers: await iceServers() });
    const entry = { pc, stream: new MediaStream() };
    call.peers.set(id, entry);
    call.local.getTracks().forEach(t => pc.addTrack(t, call.local));
    pc.onicecandidate = (e) => { if (e.candidate) send({ type: 'call.signal', chat_id: call.chatId, to: id, data: { candidate: e.candidate } }); };
    pc.ontrack = (e) => { e.streams[0].getTracks().forEach(t => entry.stream.addTrack(t)); render(); };
    pc.onconnectionstatechange = () => { if (pc.connectionState === 'connected') { call.status = null; render(); } };
    if (initiator) {
      await pc.setLocalDescription(await pc.createOffer());
      send({ type: 'call.signal', chat_id: call.chatId, to: id, data: { description: pc.localDescription } });
    }
    render();
    return entry;
  }
  function cleanup() {
    if (!call) return;
    call.peers.forEach(p => p.pc.close());
    call.local?.getTracks().forEach(t => t.stop());
    call = null; render(); onChange();
  }

  async function start(chatId, kind, title) {
    if (call) { notify('You are already in a call.', true); return; }
    const local = await media(kind); if (!local) return;
    call = { chatId, media: kind, title, local, peers: new Map(), muted: false, cameraOff: false, voiceOnly: false, status: 'Calling…' };
    render(); send({ type: 'call.start', chat_id: chatId, media: kind }); onChange();
  }
  async function join(chatId, kind, title) {
    if (call) { notify('You are already in a call.', true); return; }
    const local = await media(kind); if (!local) { if (ring) { send({ type: 'call.decline', chat_id: chatId }); ring = null; render(); } return; }
    ring = null;
    call = { chatId, media: kind, title, local, peers: new Map(), muted: false, cameraOff: false, voiceOnly: false, status: 'Connecting…' };
    render(); send({ type: 'call.accept', chat_id: chatId }); onChange();
  }

  async function handle(msg) {
    if (msg.type === 'call.ring') { if (!call) { ring = msg; render(); } else send({ type: 'call.decline', chat_id: msg.chat_id }); return; }
    if (msg.type === 'call.error') { notify(msg.message, true); if (call && call.status === 'Calling…' && !call.peers.size) cleanup(); return; }
    if (msg.type === 'call.ended') {
      if (ring?.chat_id === msg.chat_id) { ring = null; render(); }
      if (call?.chatId === msg.chat_id) { cleanup(); notify(msg.line); }
      onChange(); return;
    }
    if (!call || msg.chat_id !== call.chatId) return;
    if (msg.type === 'call.declined') { notify(`${msg.name} declined.`); call.status = 'Declined'; render(); return; }
    if (msg.type === 'call.joined') {
      if (msg.user_id === me.id) { for (const id of msg.existing) await peer(id, true); }  // the newcomer calls everyone already in
      else { call.status = `${msg.name} joined`; render(); }
      return;
    }
    if (msg.type === 'call.left') { const p = call.peers.get(msg.user_id); if (p) { p.pc.close(); call.peers.delete(msg.user_id); render(); } return; }
    if (msg.type === 'call.signal') {
      const { pc } = await peer(msg.from, false);
      const d = msg.data || {};
      if (d.description) {
        await pc.setRemoteDescription(d.description);
        if (d.description.type === 'offer') { await pc.setLocalDescription(await pc.createAnswer()); send({ type: 'call.signal', chat_id: call.chatId, to: msg.from, data: { description: pc.localDescription } }); }
      } else if (d.candidate) { try { await pc.addIceCandidate(d.candidate); } catch { /* a late candidate is harmless */ } }
    }
  }

  layer.addEventListener('click', e => {
    const r = e.target.closest('[data-ring]');
    if (r && ring) {
      const current = ring;
      if (r.dataset.ring === 'accept') join(current.chat_id, current.media, current.chat_title || current.caller);
      else { send({ type: 'call.decline', chat_id: current.chat_id }); ring = null; render(); }
      return;
    }
    const b = e.target.closest('[data-call]'); if (!b || !call) return;
    const audio = call.local.getAudioTracks(), video = call.local.getVideoTracks();
    if (b.dataset.call === 'mute') { call.muted = !call.muted; audio.forEach(t => { t.enabled = !call.muted; }); }
    if (b.dataset.call === 'camera') { call.cameraOff = !call.cameraOff; video.forEach(t => { t.enabled = !call.cameraOff; }); }
    if (b.dataset.call === 'voice') { call.voiceOnly = true; video.forEach(t => { t.enabled = false; t.stop(); }); }
    if (b.dataset.call === 'leave') { send({ type: 'call.leave', chat_id: call.chatId }); cleanup(); return; }
    render();
  });

  return { start, join, handle, get active() { return call ? call.chatId : null; } };
}
