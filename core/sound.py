"""Sound design for the cinematic edit: a score bed under the voice and varied effects on the cuts.

Everything is synthesised here, so there is nothing to license and no Content ID claim:
- score(): low drone, a dark chord pad, a soft pulse and a high shimmer that change every 20-30 s,
  chosen by mood, ducked under the narration like a mixer would.
- effect(): whoosh, hit, boom, braam, riser, glitch, swell, tick, heartbeat, sub drop. Each call uses
  fresh random settings, so two cuts never sound exactly the same.
- reverb() gives effects a room/hall tail.
If CC0 recordings are placed in assets/sfx/<kind>/*.wav they are mixed in as extra variants.
"""
from pathlib import Path
import wave

import numpy as np

RATE = 24000
ASSETS = Path(__file__).resolve().parent.parent / 'assets' / 'sfx'
KINDS = ['whoosh', 'hit', 'boom', 'braam', 'riser', 'glitch', 'swell', 'tick', 'heartbeat', 'subdrop']


def _t(seconds):
    return np.arange(int(RATE * seconds)) / RATE


def band(x, low=None, high=None):
    """Brick-wall band filter in the frequency domain (good enough for noise shaping)."""
    spectrum = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(x.size, 1 / RATE)
    if low:
        spectrum[freqs < low] = 0
    if high:
        spectrum[freqs > high] = 0
    return np.fft.irfft(spectrum, x.size)


def sweep_filter(noise, start, end):
    """Noise whose brightness moves from start Hz to end Hz (chunked band filter)."""
    out = np.zeros_like(noise)
    chunks = 24
    size = noise.size // chunks + 1
    for i in range(chunks):
        a, b = i * size, min(noise.size, (i + 1) * size)
        if a >= b:
            break
        centre = start * (end / start) ** (i / (chunks - 1))
        out[a:b] = band(noise[max(0, a - 256):b], centre * 0.5, centre * 1.6)[a - max(0, a - 256):]
    return out


def reverb(x, seconds=1.2, mix=0.3, seed=0):
    rng = np.random.default_rng(seed)
    t = _t(seconds)
    ir = rng.standard_normal(t.size) * np.exp(-t * 5.5 / seconds)
    ir = band(ir, 200, 7000)
    n = x.size + ir.size
    wet = np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(ir, n), n)
    wet /= max(1e-9, np.max(np.abs(wet))) / max(1e-9, np.max(np.abs(x)))
    dry = np.pad(x, (0, ir.size))
    return (1 - mix) * dry + mix * wet


def effect(kind, rng=None):
    """One sound effect, different every call."""
    rng = rng or np.random.default_rng()
    recorded = _recorded(kind, rng)
    if recorded is not None and rng.random() < 0.5:
        return recorded
    if kind == 'whoosh':
        length = rng.uniform(0.45, 1.1)
        t = _t(length)
        env = np.sin(np.pi * t / length) ** rng.uniform(1.5, 3)
        up = rng.random() < 0.5
        x = sweep_filter(rng.standard_normal(t.size), *((300, 3500) if up else (3500, 300))) * env
        return 0.5 * reverb(x, 0.6, 0.25, int(rng.integers(1e6)))
    if kind == 'hit':
        t = _t(1.4)
        f0 = rng.uniform(48, 70)
        thump = np.sin(2 * np.pi * (f0 * t - rng.uniform(10, 25) * t * t)) * np.exp(-t * rng.uniform(5, 9))
        crack = band(rng.standard_normal(t.size), 1500, 9000) * np.exp(-t * 40)
        return reverb(0.9 * thump + 0.35 * crack, 1.4, 0.35, int(rng.integers(1e6)))
    if kind == 'boom':
        t = _t(3.2)
        f0 = rng.uniform(38, 55)
        body = np.sin(2 * np.pi * (f0 * t - rng.uniform(4, 9) * t * t)) * np.exp(-t * rng.uniform(1.2, 2))
        rumble = band(rng.standard_normal(t.size), 25, 160) * np.exp(-t * 1.5) * 0.6
        return reverb(body + rumble, 2.5, 0.4, int(rng.integers(1e6)))
    if kind == 'braam':  # the low brass blast of trailers
        length = rng.uniform(2.2, 3.4)
        t = _t(length)
        f0 = rng.choice([43.65, 49.0, 55.0, 41.2])
        saw = sum((np.sin(2 * np.pi * f0 * k * t * (1 + rng.uniform(-0.004, 0.004))) / k) for k in range(1, 14))
        env = np.minimum(1, t / 0.08) * np.exp(-t * 0.9)
        x = band(saw * env, 30, rng.uniform(700, 1400))
        return reverb(0.5 * x, 2.8, 0.45, int(rng.integers(1e6)))
    if kind == 'riser':
        length = rng.uniform(1.6, 3.0)
        t = _t(length)
        env = (t / length) ** 2
        noise = sweep_filter(rng.standard_normal(t.size), 400, 6000) * env
        tone = np.sin(2 * np.pi * (180 * t + rng.uniform(150, 400) * t * t / length)) * env * 0.4
        return 0.45 * (noise + tone)
    if kind == 'glitch':
        t = _t(rng.uniform(0.25, 0.5))
        x = np.sign(np.sin(2 * np.pi * rng.uniform(80, 400) * t)) * 0.3
        x += band(rng.standard_normal(t.size), 2000, 9000) * 0.4
        gate = (np.floor(t * rng.uniform(18, 40)) % 2).astype(float)
        return x * gate * np.exp(-t * 3)
    if kind == 'swell':  # reversed cymbal feel
        length = rng.uniform(1.0, 2.0)
        t = _t(length)
        return 0.4 * band(rng.standard_normal(t.size), 3000, 11000) * (t / length) ** 3
    if kind == 'tick':
        t = _t(2.0)
        x = np.zeros(t.size)
        for beat in np.arange(0, 2.0, rng.choice([0.5, 0.25])):
            i = int(beat * RATE)
            click = band(rng.standard_normal(400), 2500, 8000) * np.exp(-np.arange(400) / 60)
            x[i:i + 400] += click[: x.size - i]
        return 0.4 * x
    if kind == 'heartbeat':
        t = _t(1.8)
        f0 = rng.uniform(42, 55)

        def beat(start):
            return np.where(t > start, np.sin(2 * np.pi * f0 * (t - start)) * np.exp(-(t - start) * 14), 0)
        gap = rng.uniform(0.75, 0.95)
        return 0.7 * (beat(0.0) + 0.7 * beat(0.27) + beat(gap) + 0.7 * beat(gap + 0.27))
    if kind == 'subdrop':
        t = _t(2.2)
        return 0.8 * np.sin(2 * np.pi * (rng.uniform(70, 90) * t - 15 * t * t)) * np.exp(-t * 1.6)
    return np.zeros(1)


def _recorded(kind, rng):
    folder = ASSETS / kind
    files = sorted(folder.glob('*.wav')) if folder.exists() else []
    if not files:
        return None
    with wave.open(str(files[int(rng.integers(len(files)))])) as handle:
        if handle.getframerate() != RATE:
            return None
        raw = np.frombuffer(handle.readframes(handle.getnframes()), np.int16).astype(np.float32) / 32768
        if handle.getnchannels() == 2:
            raw = raw.reshape(-1, 2).mean(1)
    return raw * 0.8


CHORDS = {  # root and minor-ish voicings per mood
    'horror': [41.2, 43.65], 'tension': [49.0, 46.25], 'past': [55.0, 49.0],
    'grief': [55.0, 61.74], 'news': [46.25, 49.0], 'warm': [65.41, 58.27],
}


def score(seconds, moods, seed=7):
    """A score bed that follows the moods of the film; moods: [(start_second, mood), ...]."""
    rng = np.random.default_rng(seed)
    total = int(RATE * seconds)
    out = np.zeros(total)
    sections = moods + [(seconds, None)]
    for (start, mood), (end, _) in zip(sections, sections[1:]):
        a, b = int(start * RATE), min(total, int(end * RATE))
        if b <= a:
            continue
        t = np.arange(b - a) / RATE
        root = rng.choice(CHORDS.get(mood, CHORDS['tension']))
        drone = (np.sin(2 * np.pi * root * t) + 0.4 * np.sin(2 * np.pi * root * 2.003 * t))
        pad = sum(np.sin(2 * np.pi * root * ratio * t + rng.uniform(0, 6)) / (i + 1.5)
                  for i, ratio in enumerate([3, 3.6, 4.5, 6]))  # minor colour
        pad *= 0.5 + 0.5 * np.sin(2 * np.pi * t / rng.uniform(6, 11))
        pulse_rate = {'tension': 1.25, 'horror': 0.9, 'news': 1.5}.get(mood, 0)
        pulse = np.zeros_like(t)
        if pulse_rate:
            phase = (t * pulse_rate) % 1
            pulse = np.sin(2 * np.pi * root * 2 * t) * np.exp(-phase * 9) * 0.8
        shimmer = band(rng.standard_normal(t.size), 4000, 9000) * 0.05 * (0.5 + 0.5 * np.sin(2 * np.pi * t / 13))
        section = 0.33 * drone + 0.22 * band(pad, 60, 1800) + 0.25 * pulse + shimmer
        fade = np.minimum(1, np.minimum(t / 1.5, (t[-1] - t) / 1.5 + 1e-3))
        out[a:b] += section * fade
    return (out / max(1e-9, np.max(np.abs(out)))).astype(np.float32)


def duck(bed, voice, depth=0.7):
    """Lower the bed while the narrator speaks (smoothed envelope, like a sidechain compressor)."""
    size = int(RATE * 0.25)
    env = np.sqrt(np.convolve(voice ** 2, np.ones(size) / size, 'same'))
    env = env / max(1e-6, np.percentile(env, 95))
    env = np.convolve(np.clip(env, 0, 1), np.ones(size) / size, 'same')
    return bed[: voice.size] * (1 - depth * env[: bed.size])


def space_out(cues, rng, gap=4.0, window=12.0):
    """Fewer, different effects: at least `gap` seconds apart, and no kind twice within `window` seconds
    (another kind is chosen instead), so nothing sounds like one effect on a loop."""
    kept = []
    swaps = {'whoosh': ['swell', 'tick', 'glitch'], 'hit': ['boom', 'subdrop', 'heartbeat'], 'swell': ['riser', 'whoosh'],
             'glitch': ['tick', 'whoosh'], 'boom': ['subdrop', 'braam'], 'braam': ['boom', 'subdrop']}
    for at, kind in cues:
        big = kind in ('braam', 'boom', 'riser', 'subdrop')
        if kept and at - kept[-1][0] < (2.0 if big else gap):
            continue
        recent = {k for t, k in kept if at - t < window}
        if kind in recent:
            options = [k for k in swaps.get(kind, []) if k not in recent]
            if not options:
                continue
            kind = str(rng.choice(options))
        kept.append((at, kind))
    return kept


def mix(voice, cues, moods, seed=7):
    """voice: narration track; cues: [(second, kind)]. Returns the finished mix (not yet loudness-normalised)."""
    rng = np.random.default_rng(seed)
    seconds = voice.size / RATE
    bed = duck(score(seconds, moods, seed), voice) * 0.22
    out = voice * 0.95 + bed[: voice.size]
    last = None
    for at, kind in cues:
        if kind == last and kind in ('whoosh', 'hit'):  # alternate so consecutive cuts differ
            kind = 'hit' if kind == 'whoosh' else 'whoosh'
        last = kind
        sound = effect(kind, rng) * rng.uniform(0.55, 0.85)
        start = int(at * RATE) - (sound.size if kind in ('riser', 'swell') else 0)  # risers end on the cut
        start = max(0, start)
        end = min(out.size, start + sound.size)
        out[start:end] += sound[: end - start]
    return out.astype(np.float32)


def cinematic(seconds, mood='sad', seed=3):
    """Soft cinematic bed for shayari reels: a warm low drone, slow string chords that swell and breathe, sparse
    felt-piano notes, all in a big hall reverb. Same key and feel as the old soft pad the owner liked, only fuller."""
    rng = np.random.default_rng(seed)
    t = _t(seconds)
    keys = {'sad': (57, [0, 3, 7, 10], [0, 8, 5, 3]), 'romantic': (59, [0, 4, 7, 11], [0, 9, 5, 7]),
            'hopeful': (60, [0, 4, 7, 9], [0, 5, 9, 7]), 'spiritual': (50, [0, 7, 12, 14], [0, 5, 7, 0])}
    root, chord, steps = keys.get(str(mood).lower(), keys['sad'])
    hz = lambda note: 440.0 * 2 ** ((note - 69) / 12)
    out = np.zeros(t.size)
    # low drone: root an octave down, slow tremble
    drone = hz(root - 24)
    out += 0.05 * (np.sin(2 * np.pi * drone * t) + 0.4 * np.sin(2 * np.pi * drone * 2 * t)) * (0.8 + 0.2 * np.sin(2 * np.pi * t / 11))
    # strings: one chord every 8 s, slow attack and release, a little vibrato and detune
    span = 8.0
    for k in range(int(seconds // span) + 1):
        start = k * span
        base = root + steps[k % len(steps)]
        seg = (t >= start) & (t < start + span + 2.5)
        local = t[seg] - start
        env = np.minimum(1, local / 2.5) * np.clip((span + 2.5 - local) / 2.5, 0, 1)
        for n in chord[:3]:
            f = hz(base + n - 12)
            for detune in (-0.12, 0.12):
                vib = 1 + 0.003 * np.sin(2 * np.pi * 5.2 * local + rng.random() * 6)
                phase = 2 * np.pi * f * (1 + detune / 100) * local * vib
                out[seg] += 0.016 * env * (np.sin(phase) + 0.35 * np.sin(2 * phase) + 0.15 * np.sin(3 * phase))
    # felt piano: a soft note every 2-4 s from the chord, quick attack, long fade
    when = 1.5
    while when < seconds - 2:
        base = root + steps[int(when // span) % len(steps)]
        f = hz(base + chord[rng.integers(len(chord))] + 12 * rng.integers(0, 2))
        seg = (t >= when) & (t < when + 4)
        local = t[seg] - when
        env = (1 - np.exp(-local * 60)) * np.exp(-local * 1.3)
        tone = sum(np.sin(2 * np.pi * f * h * local) / h ** 1.6 for h in (1, 2, 3, 4))
        out[seg] += 0.05 * env * tone
        when += rng.uniform(2.0, 4.0)
    out = band(out, 40, 6000)
    wet = reverb(out, seconds=3.0, mix=0.45, seed=seed)[:t.size]
    fade = np.minimum(1, t / 2.5) * np.minimum(1, (seconds - t) / 2.5)
    wet *= fade
    return (0.09 * wet / max(1e-9, np.max(np.abs(wet)))).astype(np.float32)  # dips under the voice via duck()
