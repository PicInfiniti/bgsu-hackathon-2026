"""Separate voices in a multi-microphone recording with Independent Component Analysis (FastICA).

What ICA can and cannot do:
- It needs AT LEAST AS MANY MICROPHONES (channels) AS SPEAKERS. With one microphone (a laptop or
  a phone) it cannot separate anyone, so a mono file is refused with a clear message and the coach
  keeps tagging speakers by hand ("Who's talking?").
- It only separates signals. It never knows who a voice belongs to: the coach listens to each
  track and labels it. Nothing here guesses or names a person.
- Audio is processed on this computer and is never sent to Aivana or stored.
"""
import base64
import io
import wave

import numpy as np

MAX_BYTES = 30 * 1024 * 1024
MAX_SECONDS = 300
MAX_SPEAKERS = 6


def read_wav(data):
    try:
        with wave.open(io.BytesIO(data)) as w:
            channels, width, rate, frames = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            raw = w.readframes(frames)
    except (wave.Error, EOFError):
        raise ValueError('Upload a WAV recording (PCM).') from None
    if width != 2:
        raise ValueError('Use a 16-bit PCM WAV recording.')
    if frames / rate > MAX_SECONDS:
        raise ValueError('Use a recording of 5 minutes or less.')
    samples = np.frombuffer(raw, dtype='<i2').astype(np.float64).reshape(-1, channels) / 32768.0
    return samples, rate


def write_wav(signal, rate):
    peak = float(np.max(np.abs(signal))) or 1.0
    pcm = np.clip(signal / peak * 0.9, -1, 1)
    out = io.BytesIO()
    with wave.open(out, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((pcm * 32767).astype('<i2').tobytes())
    return out.getvalue()


def separate(samples, speakers, seed=0):
    """samples: (n_samples, n_channels). Returns (n_samples, speakers) separated sources."""
    channels = samples.shape[1]
    if channels < 2:
        raise ValueError('This recording has one microphone. ICA needs at least 2 microphones (channels) to separate voices. '
                         'Use "Who\'s talking?" to tag speakers by hand, or record with 2 or more microphones.')
    if not 2 <= speakers <= MAX_SPEAKERS:
        raise ValueError(f'Choose 2 to {MAX_SPEAKERS} speakers.')
    if speakers > channels:
        raise ValueError(f'This recording has {channels} microphones, so ICA can separate at most {channels} voices. '
                         'Choose fewer speakers or record with more microphones.')
    if samples.shape[0] < 1000:
        raise ValueError('The recording is too short.')
    from sklearn.decomposition import FastICA
    ica = FastICA(n_components=speakers, whiten='unit-variance', random_state=seed, max_iter=1000)
    return ica.fit_transform(samples - samples.mean(axis=0))


def separate_wav(data, speakers):
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise ValueError('Upload a WAV recording.')
    if len(data) > MAX_BYTES:
        raise ValueError('The recording is too large (30 MB maximum).')
    samples, rate = read_wav(data)
    sources = separate(samples, speakers)
    tracks = [{'index': i + 1, 'label': None, 'seconds': round(len(sources) / rate, 1),
               'wav_base64': base64.b64encode(write_wav(sources[:, i], rate)).decode('ascii')} for i in range(sources.shape[1])]
    return {'tracks': tracks, 'channels': samples.shape[1], 'rate': rate,
            'note': 'Separated on this computer with ICA. Listen to each track and choose who it is: ICA does not know who is speaking.'}
