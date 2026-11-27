"""ICA voice separation through Django (ported from tests/test_voice_separation.py): 2 microphones separate 2 voices,
tracks are never named automatically, one microphone is refused with a clear message, coaches only."""
import base64
import json

import numpy as np
import pytest
from django.conf import settings
from django.test import Client

pytestmark = pytest.mark.django_db(transaction=True)


def wav_bytes(channels_data, rate=8000):
    import io
    import wave
    data = np.asarray(channels_data, dtype=np.float64)
    frames = (np.clip(data / np.max(np.abs(data)) * 0.9, -1, 1) * 32767).astype('<i2')
    out = io.BytesIO()
    with wave.open(out, 'wb') as w:
        w.setnchannels(data.shape[1])
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames.tobytes())
    return out.getvalue()


def sources(n=16000, rate=8000):
    t = np.arange(n) / rate
    voice_a = np.sin(2 * np.pi * 220 * t) * (1 + 0.5 * np.sin(2 * np.pi * 3 * t))
    voice_b = np.sign(np.sin(2 * np.pi * 330 * t)) * 0.8
    return np.column_stack([voice_a, voice_b]), np.random.default_rng(1).normal(0, 0.02, (n, 2))


def signed_in(who):
    c = Client()
    c.post('/api/auth/login', json.dumps({'email': f'{who}.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json')
    return c


def test_two_microphones_two_voices_and_one_microphone_refused():
    src, noise = sources()
    mixed = src @ np.array([[0.7, 0.4], [0.3, 0.6]]).T + noise
    c = signed_in('coach')
    r = c.post('/api/voice/separate', json.dumps({'wav_base64': base64.b64encode(wav_bytes(mixed)).decode(), 'speakers': 2}), content_type='application/json')
    assert r.status_code == 200
    tracks = r.json()['tracks']
    assert len(tracks) == 2 and all(t['label'] is None for t in tracks)  # the coach names them, never the code
    mono = c.post('/api/voice/separate', json.dumps({'wav_base64': base64.b64encode(wav_bytes(src[:, :1] + src[:, 1:])).decode(), 'speakers': 2}), content_type='application/json')
    assert mono.status_code == 422 and 'at least 2 microphones' in mono.json()['detail']
    assert c.post('/api/voice/separate', json.dumps({'wav_base64': 'not base64!', 'speakers': 2}), content_type='application/json').status_code == 422
    assert signed_in('jordan').post('/api/voice/separate', json.dumps({'wav_base64': '', 'speakers': 2}), content_type='application/json').status_code == 403
