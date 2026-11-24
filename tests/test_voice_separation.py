"""ICA voice separation on synthetic signals: two "voices" mixed into two microphones."""
import io
import unittest
import wave

import numpy as np

from backend import voice_separation as vs


def wav_bytes(channels_data, rate=8000):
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
    voice_a = np.sin(2 * np.pi * 220 * t) * (1 + 0.5 * np.sin(2 * np.pi * 3 * t))   # a "coach" tone
    voice_b = np.sign(np.sin(2 * np.pi * 330 * t)) * 0.8                             # a "player" buzz
    noise = np.random.default_rng(1).normal(0, 0.02, (n, 2))
    return np.column_stack([voice_a, voice_b]), noise


class IcaTests(unittest.TestCase):
    def test_two_microphones_separate_two_voices(self):
        src, noise = sources()
        mixed = src @ np.array([[0.7, 0.4], [0.3, 0.6]]).T + noise  # each mic hears both voices
        result = vs.separate_wav(wav_bytes(mixed), 2)
        self.assertEqual(len(result['tracks']), 2)
        self.assertTrue(all(t['label'] is None for t in result['tracks']))  # never auto-named
        recovered = []
        for track in result['tracks']:
            samples, _ = vs.read_wav(__import__('base64').b64decode(track['wav_base64']))
            recovered.append(samples[:, 0])
        corr = np.abs(np.corrcoef(np.column_stack([src, np.column_stack(recovered)]).T)[:2, 2:])
        self.assertGreater(corr.max(axis=1).min(), 0.9)          # each voice is found
        self.assertNotEqual(corr[0].argmax(), corr[1].argmax())  # in different tracks

    def test_one_microphone_is_refused_with_a_clear_message(self):
        src, _ = sources()
        with self.assertRaisesRegex(ValueError, 'at least 2 microphones'):
            vs.separate_wav(wav_bytes(src[:, :1] + src[:, 1:]), 2)

    def test_more_speakers_than_microphones_and_bad_files(self):
        src, noise = sources()
        with self.assertRaisesRegex(ValueError, 'at most 2 voices'):
            vs.separate_wav(wav_bytes(src + noise), 3)
        with self.assertRaises(ValueError):
            vs.separate_wav(b'not a wav file', 2)
        with self.assertRaises(ValueError):
            vs.separate_wav(b'', 2)


if __name__ == '__main__':
    unittest.main()
