"""Re-check one saved Aivana run with one version's code (no AI calls, no tokens).

Usage: python renorm_version.py <version-root> <saved-run.json> <out.json> [--code-only]
The saved run holds Aivana's raw answers. Each version's own normalize_records() turns them into homework
records (same steps as its live path: a second saved answer is used only when the first had errors), and the
same scorer from scripts/benchmark_extraction.py scores them. With --code-only the AI answers are ignored and
the code-only extractor (used when AI is off / Private mode) reads the notes instead.
"""
import json
import sys
from pathlib import Path

root, saved_path, out_path = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), Path(sys.argv[3])
code_only = '--code-only' in sys.argv
sys.path.insert(0, str(root)); sys.path.insert(0, str(root / 'scripts'))
from backend.extraction import normalize_records  # noqa: E402  (this version's code)
from benchmark_extraction import score  # noqa: E402  (the scorer is identical in both versions)

meetings = {m['id']: m for m in json.loads((root / 'data/synthetic/meetings.json').read_text(encoding='utf-8'))}
roster = json.loads((root / 'data/synthetic/roster.json').read_text(encoding='utf-8'))
expected = json.loads((root / 'data/synthetic/expected.json').read_text(encoding='utf-8'))
saved = json.loads(saved_path.read_text(encoding='utf-8'))
out = []
for case in saved['cases']:
    meeting = meetings[case['id']]
    players = [p for p in roster if p['id'] in meeting['attendees']]
    if code_only:
        from backend.extraction import code_extract
        items = code_extract(meeting, players)
    else:
        items = []
        for n, payload in enumerate(case['raw']):
            try:
                items, warnings, errors = normalize_records(payload, meeting, players)
            except ValueError:
                items, errors = [], None
            if not errors:
                break
    s = score(meeting, expected[case['id']]['items'], items)
    exp = expected[case['id']]['items']
    hit = [False] * len(exp); action_hit = [False] * len(exp)
    for a in s['alignment']:
        ident = a['checks']['player_id'] and a['checks']['kind']
        hit[a['expected_index']] = bool(ident)
    aligned = {a['actual_index']: a for a in s['alignment']}
    records = [{'confidence': it.get('confidence'), 'skill': it.get('skill'), 'topic': it.get('topic'), 'tags': it.get('tags') or [],
                'kind': it.get('kind'), 'player_id': it.get('player_id'), 'aligned': j in aligned,
                'correct': bool(j in aligned and aligned[j]['checks']['player_id'] and aligned[j]['checks']['kind']),
                'wrong_player': bool(j in aligned and not aligned[j]['checks']['player_id']),
                'warnings': len(it.get('warnings') or [])} for j, it in enumerate(s['actual'])]
    out.append({'id': case['id'], 'counts': s['counts'], 'hits': hit, 'kinds': [e['kind'] for e in exp], 'records': records,
                'elapsed_seconds': case.get('elapsed_seconds')})
Path(out_path).write_text(json.dumps({'root': str(root), 'code_only': code_only, 'cases': out}, indent=1), encoding='utf-8')
t = {k: sum(c['counts'][k] for c in out) for k in out[0]['counts']}
print(root.name, 'code-only' if code_only else 'replay', 'TP', t['true_positive'], '/ expected', t['expected'], '/ actual', t['actual'], '| actions', t['action_true_positive'], '/', t['expected_actions'], '/', t['actual_actions'])
