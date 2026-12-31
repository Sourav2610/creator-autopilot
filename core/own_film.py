"""Hand-made Shorts in the owner's own cloned voice (he chose version B on 2026-12-29: "Haan, B theek hai").

His voice never lies in this public repository: tools/voice_hindi_test.py speaks the lines in the cloud and keeps them in
the Worker's private memory; `python -m core.own_film build <name> out.mp4` fits them to the film (word times, captions,
effects, mix), keeps the finished sound there too and draws the film once to be heard. A film whose film.json says
"own_voice": true then uses that sound on its day. If anything is missing it keeps the narrator's: a Short never waits.
"""
import base64
import json
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

from core import film, worker_api

RATE, CHUNK, DAYS = film.RATE, 350_000, 120
FINISH = 'highpass=f=70,acompressor=threshold=0.1:ratio=2.5:attack=5:release=150:makeup=1.6'


def texts(name):
    return [text for text, _ in film.spec(name)['lines']]


# ---------------------------------------------------------------- the Worker's private memory

def keep_line(name, number, wav, text):
    """One spoken line, small enough for one note."""
    sound = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(wav), '-ac', '1', '-b:a', '128k', '-f', 'mp3', '-'],
                           capture_output=True, check=True).stdout
    worker_api.memory_put(f'voice:{name}:line:{number}', {'text': text, 'sound': base64.b64encode(sound).decode()}, days=DAYS)


def keep(name, folder):
    """The finished sound, its word times and captions. The note that names the pieces is written last."""
    sound = base64.b64encode((folder / 'audio' / 'mix.m4a').read_bytes()).decode()
    pieces = [sound[i:i + CHUNK] for i in range(0, len(sound), CHUNK)]
    for n, piece in enumerate(pieces):
        worker_api.memory_put(f'voice:{name}:mix:{n}', piece, days=DAYS)
    worker_api.memory_put(f'voice:{name}', {
        'texts': texts(name), 'pieces': len(pieces), 'size': len(sound),
        'timing': json.loads((folder / 'audio' / 'timing.json').read_text(encoding='utf-8')),
        'captions': (folder / 'captions.ass').read_text(encoding='utf-8')}, days=DAYS)


def fetch(name, folder, log=print):
    """Put his voice into a film about to be drawn. False, with the narrator's sound untouched, when it cannot be had."""
    if not film.spec(name).get('own_voice'):
        return False
    try:
        saved = worker_api.memory_get(f'voice:{name}')
        if not saved or saved['texts'] != texts(name):
            raise ValueError('not made for these lines')
        sound = ''.join(worker_api.memory_get(f'voice:{name}:mix:{n}') or '' for n in range(saved['pieces']))
        if len(sound) != saved['size']:
            raise ValueError('a piece is missing')
        sound = base64.b64decode(sound)
    except (Exception, SystemExit) as error:
        log(f"The owner's voice for {name} is not available ({type(error).__name__}); using the narrator")
        return False
    (folder / 'audio' / 'mix.m4a').write_bytes(sound)
    (folder / 'audio' / 'timing.json').write_text(json.dumps(saved['timing']), encoding='utf-8')
    (folder / 'captions.ass').write_text(saved['captions'], encoding='utf-8')
    log(f"{name} speaks in the owner's voice")
    return True


# ---------------------------------------------------------------- word times, found by laying his line over the narrator's

def features(x):
    """Every 10 ms: twelve cepstral values and the loudness, each brought to the same scale."""
    hop, window, size = RATE // 100, RATE // 40, 1024
    count = max(1, (len(x) - window) // hop)
    frames = np.stack([x[i * hop:i * hop + window] * np.hanning(window) for i in range(count)])
    power = np.abs(np.fft.rfft(frames, size)) ** 2
    hertz = np.linspace(0, RATE / 2, power.shape[1])
    edges = 700 * (10 ** (np.linspace(2595 * np.log10(1 + 100 / 700), 2595 * np.log10(1 + 7000 / 700), 28) / 2595) - 1)
    bank = np.stack([np.clip(np.minimum((hertz - edges[i]) / (edges[i + 1] - edges[i]),
                                        (edges[i + 2] - hertz) / (edges[i + 2] - edges[i + 1])), 0, None) for i in range(26)])
    mel = np.log(power @ bank.T + 1e-6)
    shape = mel @ np.cos(np.pi / 26 * (np.arange(26) + .5)[:, None] * np.arange(1, 13))
    loud = mel.mean(1, keepdims=True)
    return np.hstack([(shape - shape.mean(0)) / (shape.std(0) + 1e-6), 2.5 * (loud - loud.mean()) / (loud.std() + 1e-6)])


def follow(a, b, step=0.6):
    """For every frame of a, the frame of b that says the same thing (dynamic time warping)."""
    apart = np.sqrt(((a[:, None] - b[None]) ** 2).sum(2))
    n, m = apart.shape
    total = np.full((n + 1, m + 1), np.inf)
    total[0, 0] = 0
    for i in range(1, n + 1):
        best, running = np.minimum(total[i - 1, 1:] + step, total[i - 1, :-1]), np.inf
        for j in range(m):
            running = min(best[j], running + step) + apart[i - 1, j]
            total[i, j + 1] = running
    at, i, j = np.zeros(n), n, m
    while i and j:
        at[i - 1] = j - 1
        way = np.argmin((total[i - 1, j - 1], total[i - 1, j] + step, total[i, j - 1] + step))
        i, j = i - (way != 2), j - (way != 1)
    return at


def fit(narrator, words, own):
    at = follow(features(narrator), features(own))

    def moved(second):
        return float(at[int(np.clip(second * 100, 0, len(at) - 1))]) / 100
    return [(word, moved(a), max(moved(a) + 0.06, moved(b))) for word, a, b in words]


def load(path, sound_filter='anull'):
    return np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-af', sound_filter, '-ac', '1', '-ar', str(RATE),
                                         '-f', 'f32le', '-'], capture_output=True, check=True).stdout, np.float32)


def narration(spec, raw, own):
    """narration.wav and the timing, like film.voice() but in his voice. raw: the narrator's lines; own: his, line_01.mp3 …"""
    cursor, track, segments = 0.25, [np.zeros(int(RATE * 0.25), np.float32)], []
    for n, (text, gap) in enumerate(spec['lines'], 1):
        words = json.loads((raw / f'{n}.json').read_text(encoding='utf-8'))['words']
        audio = load(own / f'line_{n:02d}.mp3', FINISH)
        audio, words = film.tighten(audio, fit(load(raw / f'{n}.mp3'), words, audio))
        segments.append({'id': n, 'start': round(cursor, 3), 'end': round(cursor + len(audio) / RATE, 3), 'vo': text,
                         'words': [(w, round(cursor + a, 3), round(cursor + b, 3)) for w, a, b in words]})
        track += [audio, np.zeros(int(RATE * (gap + 0.12)), np.float32)]
        cursor += (len(track[-2]) + len(track[-1])) / RATE
    total, sound = cursor + 2.2, np.concatenate(track)
    sound = np.pad(sound, (0, int(total * RATE) - len(sound)))
    with wave.open(str(raw / 'narration.wav'), 'wb') as out:
        out.setnchannels(1), out.setsampwidth(2), out.setframerate(RATE)
        out.writeframes((sound / max(1, np.abs(sound).max() / .95) * 32767).astype(np.int16).tobytes())
    return {'total_duration': round(total, 3), 'segments': segments}


def build(name, output):
    """All of it for one film whose lines are in the Worker's memory; works on a copy, the film's folder stays as it is."""
    home, own = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
    for n, text in enumerate(texts(name), 1):
        line = worker_api.memory_get(f'voice:{name}:line:{n}')
        if not line or line['text'] != text:
            raise SystemExit(f'Line {n} of {name} is not spoken yet')
        (own / f'line_{n:02d}.mp3').write_bytes(base64.b64decode(line['sound']))
    shutil.copytree(film.FILMS / name, home / name)
    note = home / name / 'film.json'  # the copy is drawn with the sound made here, never with an older one from the memory
    note.write_text(json.dumps({**json.loads(note.read_text(encoding='utf-8')), 'own_voice': False}), encoding='utf-8')
    film.FILMS = home
    raw = film.ROOT / 'out' / 'film' / f'{name}-voice'
    raw.mkdir(parents=True, exist_ok=True)
    film.voice(film.spec(name), raw)
    timing = narration(film.spec(name), raw, own)
    (home / name / 'audio' / 'timing.json').write_text(json.dumps(timing), encoding='utf-8')
    film.prepare(name, new_voice=False)
    keep(name, home / name)
    film.render(name, output, film.ROOT / 'out' / 'film' / f'{name}-own')


def check():
    """Every film set to his voice really gets it on its day. Reads the memory, draws and publishes nothing."""
    names = [p.parent.name for p in sorted(film.FILMS.glob('*/film.json')) if film.spec(p.parent.name).get('own_voice')]
    missing = []
    for name in names:
        folder = Path(tempfile.mkdtemp())
        (folder / 'audio').mkdir()
        if not fetch(name, folder):
            missing.append(name)
    if missing:
        raise SystemExit(f"No stored voice for: {', '.join(missing)}")


if __name__ == '__main__':
    check() if sys.argv[1] == 'check' else build(sys.argv[2], sys.argv[3])
