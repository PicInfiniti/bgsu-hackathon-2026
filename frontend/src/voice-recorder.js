// Records the microphone on this device, at 16 kHz mono, for speaker grouping. The audio stays in this page's
// memory: it is never uploaded, never saved, and is thrown away after grouping. It runs alongside the browser's
// dictation (which is the browser's own service; see the Voice text).

export const MAX_MINUTES = 45;   // 45 min at 16 kHz in 16-bit is about 86 MB of memory

// A real same-origin file (public/voice-tap.worklet.js), not a blob: or data: URL, so the page's
// Content-Security-Policy (script-src 'self') allows it.
const TAP_URL = '/voice-tap.worklet.js';

/** Start recording. Returns { stop(): Float32Array (16 kHz), elapsedMs() }. Throws a friendly Error if refused. */
export async function startLocalRecording(win = globalThis) {
  const media = win.navigator?.mediaDevices;
  if (!media?.getUserMedia || !win.AudioContext || !win.AudioWorkletNode) throw new Error('This browser cannot record for speaker grouping. Speaker names can still be tapped by hand.');
  let stream;
  try {
    stream = await media.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: false, autoGainControl: true } });
  } catch {
    throw new Error('Allow the microphone to group speakers.');
  }
  const ctx = new win.AudioContext({ sampleRate: 16000 });
  await ctx.audioWorklet.addModule(TAP_URL);
  const source = ctx.createMediaStreamSource(stream);
  const tap = new win.AudioWorkletNode(ctx, 'falcon-tap');
  const chunks = []; let samples = 0; const limit = MAX_MINUTES * 60 * ctx.sampleRate; const started = win.performance.now();
  tap.port.onmessage = (e) => {
    if (samples >= limit) return;
    const f = e.data, q = new Int16Array(f.length);
    for (let i = 0; i < f.length; i++) q[i] = Math.max(-32768, Math.min(32767, Math.round(f[i] * 32767)));
    chunks.push(q); samples += q.length;
  };
  source.connect(tap);
  const startedAt = Date.now();   // same clock as the dictation lines' times
  return {
    startedAt,
    elapsedMs: () => win.performance.now() - started,
    sampleRate: ctx.sampleRate,
    async stop() {
      source.disconnect(); tap.port.onmessage = null;
      stream.getTracks().forEach(t => t.stop());
      await ctx.close();
      const out = new Float32Array(samples); let o = 0;
      for (const c of chunks) { for (let i = 0; i < c.length; i++) out[o + i] = c[i] / 32767; o += c.length; }
      chunks.length = 0;
      return { audio: out, sampleRate: ctx.sampleRate, truncated: samples >= limit };
    },
  };
}
