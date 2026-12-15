// "Who's talking?" — speaker labels chosen by the coach while recording.
// The browser's speech-to-text returns one combined text with no speakers, so
// these labels are never "detected": every line is marked "tagged by coach".
export const SOURCE = 'coach_tag';
export const UNKNOWN = 'Unknown';

export const mmss = (ms) => { const s = Math.max(0, Math.floor(ms / 1000)); return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`; };

/** A speaker choice: { label, player_id }. Coach / Other / Unknown are never linked to a player. */
export function speaker(label, playerId = null) {
  const plain = ['Coach', 'Other', UNKNOWN].includes(label);
  return { label, player_id: plain ? null : playerId };
}

/** Add one finished piece of speech under the current speaker; nothing is added when no one was tapped. */
export function addLine(lines, current, text, startMs) {
  const t = (text || '').trim();
  if (!t || !current) return lines;
  const last = lines.at(-1);
  if (last && last.speaker_label === current.label && last.player_id === current.player_id && startMs - last.start_ms < 15000) {
    return [...lines.slice(0, -1), { ...last, text: `${last.text} ${t}` }];
  }
  return [...lines, { speaker_label: current.label, player_id: current.player_id, start_ms: startMs, text: t, source: SOURCE }];
}

export function relabel(lines, index, who) {
  return lines.map((l, i) => i === index ? { ...l, speaker_label: who.label, player_id: who.player_id } : l);
}

/** Split a line at a word position (the second half keeps the time and gets the same speaker until relabelled). */
export function splitLine(lines, index, at) {
  const l = lines[index];
  const first = l.text.slice(0, at).trim(), second = l.text.slice(at).trim();
  if (!first || !second) return lines;
  return [...lines.slice(0, index), { ...l, text: first }, { ...l, text: second, start_ms: l.start_ms + 1 }, ...lines.slice(index + 1)];
}

/** Text that goes into the note: one line per speaker turn, e.g. "[00:07] Alex Carter: I missed the safety." */
export function labelledText(lines) {
  return lines.map(l => `[${mmss(l.start_ms)}] ${l.speaker_label}: ${l.text}`).join('\n');
}

export function speakerCount(lines) {
  return new Set(lines.map(l => l.speaker_label).filter(l => l !== UNKNOWN)).size;
}

// ---------- Speaker grouping on this device (optional) ----------
// When the coach turns on "Group speakers automatically", every dictated piece becomes its own timed line.
// After recording, lines get the voice group computed on this device ("Speaker 1", "Speaker 2", ...). The coach
// names each group; nothing guesses who anyone is. Lines the coach tagged by hand keep the coach's tag.
export const GROUPED = 'device_group';          // "Speaker N", not named yet
export const NAMED_GROUP = 'coach_named_group'; // grouped on this device, name chosen by the coach

/** Add one dictated piece with its start and end time. Lines are never merged, so grouping can label each one. */
export function addTimedLine(lines, current, text, startMs, endMs) {
  const t = (text || '').trim();
  if (!t) return lines;
  const start = Math.max(0, Math.round(startMs)), end = Math.max(start + 1, Math.round(endMs));
  return [...lines, current
    ? { speaker_label: current.label, player_id: current.player_id, start_ms: start, end_ms: end, text: t, source: SOURCE }
    : { speaker_label: UNKNOWN, player_id: null, start_ms: start, end_ms: end, text: t, source: GROUPED, group: null }];
}

export const groupLabel = (g) => `Speaker ${g + 1}`;

/** Put the computed groups on lines that the coach did not tag by hand. `aligned` is alignLines() output. */
export function applyGroups(aligned) {
  return aligned.map(l => {
    if (l.source === SOURCE) return l;   // the coach's own tag wins
    return l.group === null || l.group === undefined
      ? { ...l, speaker_label: UNKNOWN, player_id: null, source: GROUPED }
      : { ...l, speaker_label: groupLabel(l.group), player_id: null, source: GROUPED };
  });
}

/** The coach names a group: every line in that group (not tagged by hand) gets the name. who = null clears it. */
export function nameGroup(lines, group, who) {
  return lines.map(l => {
    if (l.group !== group || l.source === SOURCE) return l;
    return who ? { ...l, speaker_label: who.label, player_id: who.player_id, source: NAMED_GROUP }
               : { ...l, speaker_label: groupLabel(group), player_id: null, source: GROUPED };
  });
}

/** One entry per group, for the naming panel: how many lines and the first words. */
export function groupSummary(lines) {
  const out = new Map();
  for (const l of lines) {
    if (l.group === null || l.group === undefined || l.source === SOURCE) continue;
    const g = out.get(l.group) || { group: l.group, lines: 0, sample: l.text.slice(0, 70), name: l.source === NAMED_GROUP ? l.speaker_label : null };
    g.lines++; out.set(l.group, g);
  }
  return [...out.values()].sort((a, b) => a.group - b.group);
}

export const SOURCE_TEXT = { [SOURCE]: 'tagged by coach', [GROUPED]: 'grouped on this device', [NAMED_GROUP]: 'grouped on this device · named by coach' };
