"""Score speaker grouping from a volunteer session (docs/volunteer-voice-test.md).

    python scripts/score_voice_groups.py grouped.txt truth.txt

grouped.txt: the note text the app saved with groups left unnamed, one line per turn, e.g.
    [00:07] Speaker 2: I saw him rotate late.
truth.txt: the same lines, in the same order, with the real speaker written in place of the group, e.g.
    [00:07] Volunteer B: I saw him rotate late.
Use made-up labels (Volunteer A, B, C), never real names. Prints the number of groups against the number of people,
the share of lines in the right group (each group counted as the person it mostly holds), and a table.
"""
import re
import sys
from collections import Counter, defaultdict

LINE = re.compile(r'^\s*\[\d{2}:\d{2}\]\s*([^:]{1,40}):\s*(.*)$')


def read(path):
    rows = []
    with open(path, encoding='utf-8') as f:
        for raw in f:
            m = LINE.match(raw)
            if m:
                rows.append((m.group(1).strip(), m.group(2).strip()))
    return rows


def score(grouped, truth):
    if len(grouped) != len(truth):
        raise ValueError(f'{len(grouped)} grouped lines but {len(truth)} truth lines: they must match one to one.')
    for n, (g, t) in enumerate(zip(grouped, truth), 1):
        if g[1] != t[1]:
            raise ValueError(f'Line {n} has different text in the two files; only the speaker may differ.')
    table = defaultdict(Counter)
    for (g, _), (t, _) in zip(grouped, truth):
        table[g][t] += 1
    unassigned = sum(table.pop('Unknown', Counter()).values())
    right = sum(max(c.values()) for c in table.values())
    people = {t for t, _ in truth}
    return {'lines': len(truth), 'people': len(people), 'groups': len(table), 'right': right,
            'unassigned': unassigned, 'table': {g: dict(c) for g, c in sorted(table.items())}}


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    r = score(read(sys.argv[1]), read(sys.argv[2]))
    print(f"{r['groups']} groups for {r['people']} people")
    print(f"{r['right']}/{r['lines']} lines in the right group ({100 * r['right'] / max(1, r['lines']):.0f}%), "
          f"{r['unassigned']} left as Unknown")
    for g, c in r['table'].items():
        print(f'  {g}: ' + ', '.join(f'{t} {n}' for t, n in sorted(c.items(), key=lambda x: -x[1])))


if __name__ == '__main__':
    main()
