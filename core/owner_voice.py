"""The owner's own voice for narration, cloned from the voice notes he sent to the bot.

The cloning model runs in its own virtual environment (installed on first use, cached by the workflow) and
is fed one reference clip: the cleanest stretch of his longest voice note. If anything fails, callers get
None and must not publish with another voice (the Instagram publisher enforces this).
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import wave

import numpy as np

from core import media, telegram, worker_api

VENV = Path(os.environ.get('VOICE_VENV', Path.home() / '.voice-venv'))
PACKAGES = ['chatterbox-tts==0.1.7']
TORCH_INDEX = 'https://download.pytorch.org/whl/cpu'


def _python():
    return VENV / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def setup(log=print):
    if _python().exists() and subprocess.run([str(_python()), '-c', 'import chatterbox'],
                                             capture_output=True).returncode == 0:
        return
    log('Installing the voice-clone model (first run only)')
    subprocess.run([sys.executable, '-m', 'venv', str(VENV)], check=True)
    pip = [str(_python()), '-m', 'pip', 'install', '--quiet']
    subprocess.run(pip + ['--upgrade', 'pip'], check=True)
    subprocess.run(pip + ['torch==2.6.0', 'torchaudio==2.6.0', '--index-url', TORCH_INDEX], check=True)
    subprocess.run(pip + PACKAGES, check=True)


def _seconds(path):
    with wave.open(str(path)) as handle:
        return handle.getnframes() / handle.getframerate()


def best_window(path, seconds):
    """Start of the stretch with the most steady speech (fewest pauses, no clipping)."""
    with wave.open(str(path)) as handle:
        rate = handle.getframerate()
        audio = np.frombuffer(handle.readframes(handle.getnframes()), np.int16).astype(np.float32) / 32768
    frame = rate // 10
    energy = np.array([np.sqrt(np.mean(audio[i:i + frame] ** 2)) for i in range(0, len(audio) - frame, frame)])
    if len(energy) <= seconds * 10:
        return 0.0
    voiced = (energy > max(0.01, np.percentile(energy, 30))).astype(float)
    clipped = np.array([np.max(np.abs(audio[i:i + frame])) > 0.98 for i in range(0, len(audio) - frame, frame)], float)
    score = voiced - 2 * clipped
    span = int(seconds * 10)
    sums = np.convolve(score, np.ones(span), 'valid')
    return float(np.argmax(sums)) / 10


def reference(folder, log=print, seconds=10.0, name='reference.wav'):
    """Download the owner's voice notes and cut the best reference: ~12 s of speech from the longest one."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ids = worker_api.memory_get('voice_refs') or []
    clips = []
    for n, file_id in enumerate(ids[-10:]):
        try:
            raw = telegram.download(file_id, folder / f'voice{n:02d}.ogg')
            wav = folder / f'voice{n:02d}.wav'
            media.run('-i', raw, '-ac', 1, '-ar', 24000, '-af',
                      'highpass=f=70,afftdn=nf=-25,silenceremove=start_periods=1:start_threshold=-40dB', wav)
            clips.append((_seconds(wav), wav))
        except Exception as error:
            log(f'voice note {n} unreadable: {str(error)[:100]}')
    if not clips:
        return None
    length, best = max(clips)  # the longest note gives the steadiest likeness (a 19 s note sounded less like him)
    ref = folder / name
    seconds = min(seconds, length)
    start = best_window(best, seconds)
    media.run('-ss', round(start, 2), '-t', seconds, '-i', best, '-af', 'loudnorm=I=-18', '-ac', 1, '-ar', 24000, ref)
    log(f'Voice reference: {seconds:.0f}s from {start:.0f}s of a {length:.0f}s note ({len(clips)} notes)')
    return ref


def clean_edges(audio, rate=None):
    """Cut the click/garble the model sometimes makes before the first word, then fade in and out softly."""
    rate = rate or media.RATE
    frame = rate // 100  # 10 ms
    energy = np.array([np.sqrt(np.mean(audio[i:i + frame] ** 2)) for i in range(0, max(0, len(audio) - frame), frame)])
    if len(energy) > 20:
        loud = energy > max(0.02, float(np.max(energy)) * 0.12)
        # Only a short burst (under 80 ms) with 200 ms of quiet after it is a click. Asking for 120 ms of steady sound cut
        # real openings like "आपको क्या" and "अब सबसे", whose sounds are shorter than that (found 2026-12-29).
        start = next((i for i in range(len(loud)) if loud[i]), 0)
        while True:
            stop = next((i for i in range(start, len(loud)) if not loud[i]), len(loud))
            again = next((i for i in range(stop, len(loud)) if loud[i]), None)
            if again is None or stop - start >= 8 or again - stop < 20:
                break
            start = again
        first = max(0, start * frame - rate // 25)
        end = len(loud) - next((i for i in range(len(loud)) if loud[::-1][i]), 0)
        audio = audio[first:min(len(audio), end * frame + rate // 5)]
    fade_in, fade_out = min(len(audio), rate // 40), min(len(audio), rate // 10)
    audio = audio.astype(np.float32).copy()
    audio[:fade_in] *= np.linspace(0, 1, fade_in, dtype=np.float32)
    audio[len(audio) - fade_out:] *= np.linspace(1, 0, fade_out, dtype=np.float32)
    return audio


def _run(request, folder, count, log):
    out = folder / 'cloned'
    out.mkdir(parents=True, exist_ok=True)
    for stale in out.glob('*.wav'):
        stale.unlink()
    request['out'] = str(out)
    path = folder / 'clone.json'
    path.write_text(json.dumps(request, ensure_ascii=False), encoding='utf-8')
    worker = Path(__file__).with_name('clone_worker.py')
    subprocess.run([str(_python()), str(worker), str(path)], check=True, timeout=3600)
    result = []
    for n in range(count):
        wav = out / f'line_{n:02d}.wav'
        fixed = out / f'line_{n:02d}_24k.wav'
        media.run('-i', wav, '-ac', 1, '-ar', media.RATE, '-c:a', 'pcm_s16le', fixed)
        with wave.open(str(fixed)) as handle:
            audio = np.frombuffer(handle.readframes(handle.getnframes()), np.int16).astype(np.float32) / 32768
        result.append(clean_edges(audio / max(1e-6, float(np.max(np.abs(audio)))) * 0.9))
    return result


def speak_lines(lines, folder, pace=0.4, emotion=0.5, speed=0.85, mode='convert', log=print):
    """[audio array at media.RATE] in the owner's voice, one per line; None when it is not possible.

    mode 'convert' (default): the Hindi narrator voice reads each line with exact pronunciation and only the
    voice is converted to the owner's. mode 'clone': the cloned voice reads the text itself.
    """
    folder = Path(folder)
    try:
        ref = reference(folder / 'voice_ref', log)
        if ref is None:
            log('No voice notes from the owner yet: send a 1-2 minute voice note to the bot.')
            return None
        setup(log)
        if mode == 'convert':
            sources = []
            for n, line in enumerate(lines):
                source = folder / f'narrator_{n:02d}.wav'
                media.write_wav(media.speak(line, speed=speed), source)
                sources.append(str(source))
            return _run({'mode': 'convert', 'ref': str(ref), 'sources': sources}, folder, len(lines), log)
        request = {'mode': 'clone', 'ref': str(ref), 'pace': pace, 'emotion': emotion}
        audio = _run({**request, 'lines': list(lines)}, folder, len(lines), log)
        return _verified(audio, list(lines), lambda redo: _run({**request, 'lines': redo}, folder, len(redo), log),
                         folder, log)
    except Exception as error:
        log(f'Owner voice ({mode}) failed: {str(error)[:300]}')
        return None


# A live-mic finish for converted speech: warmth, less digital fizz, even level, and a small stage-room reflection,
# so it sounds recorded on a mic rather than generated dry.
POLISH = ('highpass=f=70,equalizer=f=160:t=q:w=1.0:g=2.5,equalizer=f=3200:t=q:w=1.4:g=-2,'
          'equalizer=f=7500:t=q:w=1.0:g=-3,acompressor=threshold=-21dB:ratio=2.5:attack=8:release=140:makeup=2,'
          'aecho=0.85:0.6:38|71:0.10|0.06')


def polish(audio, folder):
    """The same audio (array at media.RATE) with the POLISH chain applied."""
    folder = Path(folder)
    raw, done = folder / 'polish_in.wav', folder / 'polish_out.wav'
    media.write_wav(audio, raw)
    media.run('-i', raw, '-af', POLISH, '-ac', 1, '-ar', media.RATE, '-c:a', 'pcm_s16le', done)
    with wave.open(str(done)) as handle:
        out = np.frombuffer(handle.readframes(handle.getnframes()), np.int16).astype(np.float32) / 32768
    return out[:len(audio)] if len(out) >= len(audio) else np.pad(out, (0, len(audio) - len(out)))


_WHISPER = []
_MARKS = set('\u093c\u093e\u093f\u0940\u0941\u0942\u0943\u0944\u0945\u0946\u0947\u0948\u0949\u094a\u094b\u094c'
             '\u094d\u0901\u0902\u0903')


def _skeleton(text):
    """Consonants and vowel letters only: spelling, matras and punctuation differences between what was meant and
    what Whisper wrote down do not count, wrong or invented words do."""
    return ''.join(ch for ch in text if '\u0900' <= ch <= '\u097f' and ch not in _MARKS)


def heard(audio, folder):
    """What Whisper hears in one line of audio (Hindi)."""
    if not _WHISPER:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', 'faster-whisper'], check=True)
            from faster_whisper import WhisperModel
        _WHISPER.append(WhisperModel('small', device='cpu', compute_type='int8'))
    # Whisper wants 16 kHz float samples; passing the array avoids its own file decoder (PyAV version clashes).
    path = Path(folder) / 'heard.wav'
    media.write_wav(audio, path)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'],
                         capture_output=True, check=True).stdout
    samples = np.frombuffer(raw, np.float32).copy()
    segments, _ = _WHISPER[0].transcribe(samples, language='hi', beam_size=5, vad_filter=False)
    return ' '.join(segment.text for segment in segments)


def _has_word(word, words):
    import difflib
    target = _skeleton(word)
    return not target or any(difflib.SequenceMatcher(None, _skeleton(w), target).ratio() >= 0.6 for w in words)


def score(audio, line, folder):
    import difflib
    text = heard(audio, folder)
    said, meant = _skeleton(text), _skeleton(line)
    value = difflib.SequenceMatcher(None, said, meant).ratio()
    if meant and len(said) > 1.3 * len(meant):  # extra invented words before or after the real line
        value *= len(meant) / len(said)
    # The model sometimes swallows the first or last word (e.g. "बरसों" dropped, the line starting at "पहले"):
    # a line whose opening or closing word is not heard where it belongs is not good enough, however close the rest.
    words, spoken = [w for w in line.split() if _skeleton(w)], [w for w in text.split() if _skeleton(w)]
    if words and spoken and (not _has_word(words[0], spoken[:2]) or not _has_word(words[-1], spoken[-2:])):
        value *= 0.5
    return value


def _verified(audio, lines, redo, folder, log, tries=3, good=0.65):
    """Every line checked by ear: a line the model garbled (invented words, skipped half) is made again, the best
    take kept. Never blocks: if checking itself fails, the takes are returned as they are."""
    try:
        scores = [score(a, line, folder) for a, line in zip(audio, lines)]
        for attempt in range(tries):
            bad = [n for n, value in enumerate(scores) if value < good]
            log(f'Voice check: line scores {" ".join(f"{v:.2f}" for v in scores)}'
                + (f'; redoing lines {[n + 1 for n in bad]}' if bad else ''))
            if not bad:
                break
            again = redo([lines[n] for n in bad])
            for n, take in zip(bad, again or []):
                value = score(take, lines[n], folder)
                if value > scores[n]:
                    audio[n], scores[n] = take, value
        else:
            log(f'Voice check after retries: {" ".join(f"{v:.2f}" for v in scores)}')
    except Exception as error:
        log(f'voice check skipped: {str(error)[:160]}')
    return audio
