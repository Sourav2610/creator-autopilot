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


def reference(folder, log=print):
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
    length, best = max(clips)
    ref = folder / 'reference.wav'
    start = 1.0 if length > 16 else 0.0
    media.run('-ss', start, '-t', 12, '-i', best, '-af', 'loudnorm=I=-18', '-ac', 1, '-ar', 24000, ref)
    log(f'Voice reference: {min(12, length):.0f}s from a {length:.0f}s note ({len(clips)} notes)')
    return ref


def speak_lines(lines, folder, pace=0.4, emotion=0.5, log=print):
    """[audio array at media.RATE] in the owner's voice, one per line; None when cloning is not possible."""
    folder = Path(folder)
    try:
        ref = reference(folder / 'voice_ref', log)
        if ref is None:
            log('No voice notes from the owner yet: send a 1-2 minute voice note to the bot.')
            return None
        setup(log)
        out = folder / 'cloned'
        out.mkdir(parents=True, exist_ok=True)
        request = folder / 'clone.json'
        request.write_text(json.dumps({'ref': str(ref), 'lines': list(lines), 'out': str(out), 'pace': pace,
                                       'emotion': emotion}, ensure_ascii=False), encoding='utf-8')
        worker = Path(__file__).with_name('clone_worker.py')
        subprocess.run([str(_python()), str(worker), str(request)], check=True, timeout=3600)
        result = []
        for n in range(len(lines)):
            wav = out / f'line_{n:02d}.wav'
            fixed = out / f'line_{n:02d}_24k.wav'
            media.run('-i', wav, '-ac', 1, '-ar', media.RATE, '-c:a', 'pcm_s16le', fixed)
            with wave.open(str(fixed)) as handle:
                audio = np.frombuffer(handle.readframes(handle.getnframes()), np.int16).astype(np.float32) / 32768
            result.append((audio / max(1e-6, float(np.max(np.abs(audio)))) * 0.9).astype(np.float32))
        return result
    except Exception as error:
        log(f'Owner voice failed: {str(error)[:300]}')
        return None
