// Web Worker: runs speaker grouping off the main thread, so the page stays responsive.
// Loads onnxruntime-web (MIT) and the two models from this server's /speaker-models/ folder (set up with
// scripts/get_speaker_models.py). Nothing is sent anywhere: the audio arrives from the page and only time
// segments go back. Messages: in {audio: Float32Array}, out {type: 'progress'|'done'|'error', ...}.
import { groupSpeakers } from './speaker-groups.js';

const BASE = '/speaker-models/';
let models = null;

async function download(url, onBytes) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(r.status === 404 ? 'missing' : `Download failed (${r.status}).`);
  const reader = r.body.getReader(); const parts = []; let got = 0;
  for (;;) { const { done, value } = await reader.read(); if (done) break; parts.push(value); got += value.length; onBytes(value.length); }
  const out = new Uint8Array(got); let o = 0;
  for (const p of parts) { out.set(p, o); o += p.length; }
  return out;
}

async function load(post) {
  if (models) return models;
  const manifest = await fetch(BASE + 'manifest.json').then(r => (r.ok ? r.json() : null)).catch(() => null);
  if (!manifest) throw new Error('missing');
  const ort = await import(/* @vite-ignore */ new URL(BASE + manifest.runtime.module, self.location.origin).href);
  ort.env.wasm.numThreads = 1;                        // no special server headers needed
  ort.env.wasm.wasmPaths = new URL(BASE, self.location.origin).href;
  const total = manifest.download_bytes; let got = 0;
  const tick = n => { got += n; post({ type: 'progress', step: 'Downloading the speaker models (once)', fraction: total ? got / total : 0 }); };
  const [vadBytes, embBytes] = await Promise.all([download(BASE + manifest.vad, tick), download(BASE + manifest.embedding, tick)]);
  const opts = { executionProviders: ['wasm'], graphOptimizationLevel: 'all' };
  post({ type: 'progress', step: 'Starting the speaker models', fraction: 1 });
  models = { ort, vad: await ort.InferenceSession.create(vadBytes, opts), emb: await ort.InferenceSession.create(embBytes, opts) };
  return models;
}

self.onmessage = async (event) => {
  const post = (m) => self.postMessage(m);
  try {
    const { ort, vad, emb } = await load(post);
    const zeros = () => new ort.Tensor('float32', new Float32Array(128), [2, 1, 64]);
    const t0 = performance.now();
    const result = await groupSpeakers(event.data.audio, {
      runVad: async (chunk, state) => {
        const r = await vad.run({ x: new ort.Tensor('float32', Float32Array.from(chunk), [1, 512]), h: state?.h || zeros(), c: state?.c || zeros() });
        return { prob: r.prob.data[0], state: { h: r.new_h, c: r.new_c } };
      },
      runEmbedding: async (feats, frames) => {
        const out = await emb.run({ feats: new ort.Tensor('float32', feats, [1, frames, 80]) });
        return out[Object.keys(out)[0]].data;
      },
      onStep: (step, fraction) => post({ type: 'progress', step, fraction }),
    });
    post({ type: 'done', ...result, ms: Math.round(performance.now() - t0) });
  } catch (error) {
    post({ type: 'error', missing: error.message === 'missing', message: error.message });
  }
};
