"""Token sizes of Extraction requests, measured from the exact request bodies the app builds (nothing is sent).

Usage: python token_sizes.py <saved-run.json> <out.json>
Input = the request body after pseudonymization; output = Aivana's saved answer. Tokens are estimated the same
way the app does when Aivana returns no usage numbers: about 4 characters per token.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend import aivana, security  # noqa: E402

security.set_private_mode(False)
captured = []


def capture(endpoint, body):
    captured.append(len(json.dumps(body, ensure_ascii=False)))
    raise aivana.AivanaError('captured, not sent', 499, kind='request')


aivana._send = capture
saved = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
meetings = {m['id']: m for m in json.loads((ROOT / 'data/synthetic/meetings.json').read_text(encoding='utf-8'))}
roster = json.loads((ROOT / 'data/synthetic/roster.json').read_text(encoding='utf-8'))
calls = []
for case in saved['cases']:
    meeting = meetings[case['id']]
    players = [p for p in roster if p['id'] in meeting['attendees']]
    for payload in case['raw']:
        try:
            aivana.extract(meeting, players)
        except aivana.AivanaError:
            pass
        sent = captured[-1]
        received = len(json.dumps(payload, ensure_ascii=False))
        calls.append({'case': case['id'], 'input_tokens': round(sent / 4), 'output_tokens': round(received / 4)})
Path(sys.argv[2]).write_text(json.dumps({'feature': 'Extraction', 'estimated': True, 'calls': calls}, indent=1), encoding='utf-8')
tot = [c['input_tokens'] + c['output_tokens'] for c in calls]
print(len(calls), 'calls; mean tokens per call', round(sum(tot) / len(tot)))
