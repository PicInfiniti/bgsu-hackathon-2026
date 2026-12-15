// Speaker grouping ("diarization") from one microphone, computed on this device.
// Steps: speech detection (Silero VAD) -> 1.5 s windows -> one speaker embedding per window (CAM++) ->
// average-linkage clustering -> small groups folded in -> per-10 ms vote -> "Speaker 1, 2, ..." segments.
// The models run in a Web Worker (speaker-worker.js); this file has only plain math, so it is unit-tested.
// Nothing here names anyone: the coach names each group. Embeddings live only in memory during one run.
// Evaluated on synthetic voices: docs/diarization-evaluation.md.

export const SR = 16000;
export const WIN = 1.5;
export const HOP = 0.75;
export const DEFAULTS = { threshold: 0.45, minShare: 0.06, vadThreshold: 0.5, minSilence: 0.15, minSpeech: 0.2 };

// ---------- 80-bin Kaldi-style log-mel features (matched to sherpa-onnx: cosine 0.98+) ----------
const mel = f => 1127 * Math.log(1 + f / 700);
const BANKS = (() => {
  const n = 80, bins = 257, lo = mel(20), hi = mel(7600), c = [];
  for (let i = 0; i < n + 2; i++) c.push(lo + (hi - lo) * i / (n + 1));
  return Array.from({ length: n }, (_, i) => {
    const row = new Float64Array(bins);
    for (let k = 0; k < bins - 1; k++) {        // the Nyquist bin is left out, as in Kaldi
      const m = mel(k * SR / 512);
      row[k] = Math.max(0, Math.min((m - c[i]) / (c[i + 1] - c[i]), (c[i + 2] - m) / (c[i + 2] - c[i + 1])));
    }
    let first = 0, last = bins - 1;
    while (first < bins && row[first] === 0) first++;
    while (last > first && row[last] === 0) last--;
    return { row, first, last };
  });
})();
const POVEY = Float64Array.from({ length: 400 }, (_, i) => Math.pow(0.5 - 0.5 * Math.cos(2 * Math.PI * i / 399), 0.85));
const REV = (() => { const r = new Uint16Array(512); for (let i = 0; i < 512; i++) { let x = i, y = 0; for (let b = 0; b < 9; b++) { y = (y << 1) | (x & 1); x >>= 1; } r[i] = y; } return r; })();
const COS = Float64Array.from({ length: 256 }, (_, i) => Math.cos(-2 * Math.PI * i / 512));
const SIN = Float64Array.from({ length: 256 }, (_, i) => Math.sin(-2 * Math.PI * i / 512));

/** |FFT|^2 of a 400-sample frame padded to 512 (radix-2). */
export function powerSpectrum(frame, re = new Float64Array(512), im = new Float64Array(512), out = new Float64Array(257)) {
  for (let i = 0; i < 512; i++) { re[REV[i]] = i < frame.length ? frame[i] : 0; im[REV[i]] = 0; }
  for (let size = 2; size <= 512; size <<= 1) {
    const half = size >> 1, step = 512 / size;
    for (let s = 0; s < 512; s += size) {
      for (let j = 0; j < half; j++) {
        const k = j * step, a = s + j, b = a + half;
        const tr = re[b] * COS[k] - im[b] * SIN[k], ti = re[b] * SIN[k] + im[b] * COS[k];
        re[b] = re[a] - tr; im[b] = im[a] - ti; re[a] += tr; im[a] += ti;
      }
    }
  }
  for (let k = 0; k < 257; k++) out[k] = re[k] * re[k] + im[k] * im[k];
  return out;
}

/** Features for one window: { feats: Float32Array(frames*80), frames }, or null when shorter than 25 ms. */
export function fbank(x) {
  const n = 1 + Math.floor((x.length - 400) / 160);
  if (n < 1) return null;
  const feats = new Float32Array(n * 80), frame = new Float64Array(400), re = new Float64Array(512), im = new Float64Array(512), pow = new Float64Array(257);
  const mean = new Float64Array(80);
  for (let t = 0; t < n; t++) {
    let dc = 0;
    for (let i = 0; i < 400; i++) { frame[i] = x[t * 160 + i] * 32768; dc += frame[i]; }
    dc /= 400;
    for (let i = 0; i < 400; i++) frame[i] -= dc;
    for (let i = 399; i > 0; i--) frame[i] -= 0.97 * frame[i - 1];
    frame[0] *= 0.03;
    for (let i = 0; i < 400; i++) frame[i] *= POVEY[i];
    powerSpectrum(frame, re, im, pow);
    for (let m = 0; m < 80; m++) {
      const { row, first, last } = BANKS[m]; let e = 0;
      for (let k = first; k <= last; k++) e += row[k] * pow[k];
      const v = Math.log(Math.max(e, 1.1920929e-7));
      feats[t * 80 + m] = v; mean[m] += v;
    }
  }
  for (let m = 0; m < 80; m++) mean[m] /= n;
  for (let t = 0; t < n; t++) for (let m = 0; m < 80; m++) feats[t * 80 + m] -= mean[m];
  return { feats, frames: n };
}

/** Speech probabilities (one per 32 ms step) -> [start, end] seconds of speech. */
export function regionsFromProbs(probs, o = DEFAULTS) {
  const step = 512 / SR, regions = []; let start = null, quiet = 0;
  probs.forEach((p, k) => {
    if (p >= o.vadThreshold) { if (start === null) start = k; quiet = 0; }
    else if (start !== null) {
      quiet++;
      if (quiet * step >= o.minSilence) {
        const end = k - quiet + 1;
        if ((end - start) * step >= o.minSpeech) regions.push([Math.max(0, start * step - 0.03), end * step + 0.03]);
        start = null; quiet = 0;
      }
    }
  });
  if (start !== null && (probs.length - start) * step >= o.minSpeech) regions.push([start * step, probs.length * step]);
  return regions;
}

/** Speech regions -> overlapping 1.5 s windows (shorter regions stay whole; pieces under 0.3 s are dropped). */
export function windowsFrom(regions) {
  const wins = [];
  for (const [s, e] of regions) {
    if (e - s <= WIN) { wins.push([s, e]); continue; }
    let t = s;
    while (t + WIN < e) { wins.push([t, t + WIN]); t += HOP; }
    wins.push([Math.max(s, e - WIN), e]);
  }
  return wins.filter(([s, e]) => e - s >= 0.3);
}

/** Average-linkage clustering on cosine similarity of unit vectors; stops when the closest pair is below `stop`. */
export function averageLinkage(E, stop) {
  const n = E.length, S = Array.from({ length: n }, () => new Float64Array(n)), size = new Array(n).fill(1), alive = new Array(n).fill(true);
  const members = Array.from({ length: n }, (_, i) => [i]);
  for (let i = 0; i < n; i++) for (let j = i; j < n; j++) { let s = 0; for (let k = 0; k < E[i].length; k++) s += E[i][k] * E[j][k]; S[i][j] = S[j][i] = s; }
  for (;;) {
    let best = -2, a = -1, b = -1;
    for (let i = 0; i < n; i++) if (alive[i]) for (let j = i + 1; j < n; j++) if (alive[j]) {
      const avg = S[i][j] / (size[i] * size[j]);
      if (avg > best) { best = avg; a = i; b = j; }
    }
    if (a < 0 || best < stop) break;
    for (let k = 0; k < n; k++) if (alive[k] && k !== a && k !== b) { S[a][k] += S[b][k]; S[k][a] = S[a][k]; }
    S[a][a] += S[b][b] + 2 * S[a][b];
    size[a] += size[b]; alive[b] = false; members[a].push(...members[b]);
  }
  const lab = new Array(n); let g = 0;
  for (let i = 0; i < n; i++) if (alive[i]) { for (const m of members[i]) lab[m] = g; g++; }
  return lab;
}

/** Windows + embeddings -> time segments [{ speaker: 0.., start, end }], numbered by first appearance. */
export function segmentsFrom(wins, E, regions, durationS, o = DEFAULTS) {
  if (!wins.length) return [];
  let lab = averageLinkage(E, o.threshold);
  const dur = wins.map(([s, e]) => e - s), total = dur.reduce((a, b) => a + b, 0);
  const groups = [...new Set(lab)];
  const groupDur = g => dur.reduce((a, d, i) => a + (lab[i] === g ? d : 0), 0);
  let big = groups.filter(g => groupDur(g) >= Math.max(2, o.minShare * total));   // one cough is not a speaker
  if (!big.length) big = groups;
  const dot = (a, b) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s; };
  const cent = new Map(big.map(g => {
    const c = new Float64Array(E[0].length); let k = 0;
    E.forEach((v, i) => { if (lab[i] === g) { k++; for (let j = 0; j < v.length; j++) c[j] += v[j]; } });
    return [g, c.map(v => v / k)];
  }));
  lab = lab.map((l, i) => big.includes(l) ? l : big.reduce((m, g) => dot(E[i], cent.get(g)) > dot(E[i], cent.get(m)) ? g : m, big[0]));
  const n = Math.floor(durationS * 100) + 1, votes = big.map(() => new Float32Array(n)), speech = new Uint8Array(n);
  wins.forEach(([s, e], i) => { const v = votes[big.indexOf(lab[i])]; for (let f = Math.floor(s * 100); f < Math.min(n, Math.floor(e * 100)); f++) v[f]++; });
  for (const [s, e] of regions) for (let f = Math.floor(s * 100); f < Math.min(n, Math.floor(e * 100)); f++) speech[f] = 1;
  const best = new Int16Array(n).fill(-1);
  for (let f = 0; f < n; f++) if (speech[f]) { let m = 0; for (let g = 1; g < big.length; g++) if (votes[g][f] > votes[m][f]) m = g; best[f] = m; }
  const segs = [];
  for (let i = 0; i < n;) { let j = i; while (j < n && best[j] === best[i]) j++; if (best[i] >= 0) segs.push([best[i], i / 100, j / 100]); i = j; }
  const out = [];
  for (const g of segs) {
    const last = out[out.length - 1];
    if (last && g[2] - g[1] < 0.4 && Math.abs(g[1] - last[2]) < 0.011) last[2] = g[2];
    else if (last && last[0] === g[0] && g[1] - last[2] < 0.5) last[2] = g[2];
    else out.push(g);
  }
  const order = []; for (const [g] of out) if (!order.includes(g)) order.push(g);
  return out.map(([g, s, e]) => ({ speaker: order.indexOf(g), start: +s.toFixed(2), end: +e.toFixed(2) }));
}

/**
 * The whole pipeline. runVad(Float32Array[512], state) -> { prob, state } and runEmbedding(feats, frames) -> Float32Array
 * are supplied by the caller (the worker uses onnxruntime-web). onStep(text, fraction) reports progress.
 */
export async function groupSpeakers(x, { runVad, runEmbedding, options = {}, onStep = () => {} }) {
  const o = { ...DEFAULTS, ...options };
  onStep('Finding speech', 0);
  const probs = []; let state = null;
  for (let i = 0; i + 512 <= x.length; i += 512) {
    const r = await runVad(x.subarray(i, i + 512), state);
    probs.push(r.prob); state = r.state;
    if (i % (512 * 500) === 0) onStep('Finding speech', i / x.length);
  }
  const regions = regionsFromProbs(probs, o), wins = windowsFrom(regions), E = [];
  for (let i = 0; i < wins.length; i++) {
    const [s, e] = wins[i];
    const f = fbank(x.subarray(Math.floor(s * SR), Math.floor(e * SR)));
    const v = await runEmbedding(f.feats, f.frames); let norm = 0;
    for (let k = 0; k < v.length; k++) norm += v[k] * v[k];
    norm = Math.sqrt(norm) + 1e-9;
    E.push(Float32Array.from(v, a => a / norm));
    if (i % 5 === 0) onStep('Comparing voices', i / wins.length);
  }
  onStep('Grouping', 1);
  const segments = segmentsFrom(wins, E, regions, x.length / SR, o);
  E.length = 0;   // embeddings are not kept
  return { segments, speakers: new Set(segments.map(s => s.speaker)).size };
}

/** Give each transcript line ({start_ms, end_ms}) the group that overlaps it most; null when none does. */
export function alignLines(lines, segments) {
  return lines.map(line => {
    const s0 = line.start_ms / 1000, e0 = (line.end_ms ?? line.start_ms + 1500) / 1000;
    const share = new Map();
    for (const s of segments) {
      const o = Math.min(e0, s.end) - Math.max(s0, s.start);
      if (o > 0) share.set(s.speaker, (share.get(s.speaker) || 0) + o);
    }
    let group = null, most = 0;
    for (const [k, v] of share) if (v > most) { most = v; group = k; }
    if (group === null && segments.length) {   // no overlap (dictation is late): take the nearest segment before the line ends
      let best = Infinity;
      for (const s of segments) { const d = Math.min(Math.abs(s.end - s0), Math.abs(s.start - e0)); if (d < best && d < 2) { best = d; group = s.speaker; } }
    }
    return { ...line, group };
  });
}
