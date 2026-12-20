"""The owner's own voice model (RVC via Applio, MIT): trained once on his Telegram voice notes on Kaggle's free GPU,
then used on CPU here to turn any recited line into his voice while keeping its timing, pauses and delivery.

train(): all voice notes -> Kaggle kernel 'owner-rvc-train' -> its output keeps owner.pth + owner.index.
convert(): source speech -> his voice (None when no model is trained yet, so callers fall back to Chatterbox VC).
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

from core import kaggle, media, telegram, worker_api

NAME = 'owner-rvc-train'
HOME = Path.home()
VENV, CODE = HOME / '.rvc-venv', HOME / '.rvc-code'
APPLIO = 'https://github.com/IAHispano/Applio'

TRAIN = r'''
import glob, os, shutil, subprocess
def sh(cmd):
    print('+', cmd, flush=True)
    subprocess.run(cmd, shell=True, check=True)
inp = os.path.dirname(glob.glob('/kaggle/input/**/note_00.wav', recursive=True)[0])
sh('pip install -q uv && uv python install 3.11 && uv venv -p 3.11 /kaggle/tmp/rvc')
py = '/kaggle/tmp/rvc/bin/python'
sh('git clone -q --depth 1 APPLIO /kaggle/tmp/applio')
os.chdir('/kaggle/tmp/applio')
sh(f'uv pip install -q --python {py} -r requirements-engine.txt click --index-strategy unsafe-best-match --extra-index-url https://download.pytorch.org/whl/cu126')
sh(f'{py} core.py prerequisites --models --pretraineds-hifigan --no-exe')
sh(f'{py} core.py preprocess --model-name owner --dataset-path {inp} --sample-rate 40000')
sh(f'{py} core.py extract --model-name owner --f0-method rmvpe --gpu 0 --sample-rate 40000')
sh(f'{py} core.py train --model-name owner --total-epoch EPOCHS --save-every-epoch 50 --sample-rate 40000 '
   '--batch-size 8 --gpu 0')
sh(f'{py} core.py index --model-name owner')
os.makedirs('/kaggle/working/model', exist_ok=True)
weights = sorted(glob.glob('logs/owner/owner_*e_*s.pth'), key=os.path.getmtime)
shutil.copyfile(weights[-1], '/kaggle/working/model/owner.pth')
index = [p for p in glob.glob('logs/owner/*.index') if 'trained' not in os.path.basename(p)] or glob.glob('logs/owner/*.index')
shutil.copyfile(index[0], '/kaggle/working/model/owner.index')
print('DONE', weights[-1], flush=True)
'''.replace('APPLIO', APPLIO)


def notes(folder, log=print):
    """Every voice note the owner sent, cleaned to 40 kHz mono WAV."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for n, file_id in enumerate(worker_api.memory_get('voice_refs') or []):
        try:
            raw = telegram.download(file_id, folder / f'raw_{n:02d}.ogg')
            wav = folder / f'note_{len(out):02d}.wav'
            media.run('-i', raw, '-ac', 1, '-ar', 40000, '-af', 'highpass=f=70,afftdn=nf=-25,loudnorm=I=-18', wav)
            out.append(wav)
        except Exception as error:
            log(f'voice note {n} unreadable: {str(error)[:100]}')
    return out


def train(folder, log=print, epochs=300):
    """True when a new voice model was trained and kept on Kaggle."""
    wavs = notes(Path(folder) / 'notes', log)
    seconds = sum(float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of',
                                                 'csv=p=0', str(w)]).decode() or 0) for w in wavs)
    log(f'Training the owner voice model on {len(wavs)} notes, {seconds / 60:.1f} min of speech')
    if not wavs:
        return False
    out = kaggle.run(NAME, wavs, TRAIN.replace('EPOCHS', str(epochs)), folder, log=log, wait=5400)
    return bool(out and list(Path(out).rglob('owner.pth')))


def setup(log=print):
    if not CODE.exists():
        subprocess.run(['git', 'clone', '-q', '--depth', '1', APPLIO, str(CODE)], check=True)
    python = VENV / 'bin' / 'python' if os.name != 'nt' else VENV / 'Scripts' / 'python.exe'
    if not python.exists():
        log('Setting up the voice model tools (first time only)')
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', 'uv'], check=True)
        subprocess.run([sys.executable, '-m', 'uv', 'venv', '--clear', '-p', '3.11', str(VENV)], check=True)
        subprocess.run([sys.executable, '-m', 'uv', 'pip', 'install', '-q', '--python', str(python), '-r',
                        str(CODE / 'requirements-engine.txt'), 'click', '--index-strategy', 'unsafe-best-match',
                        '--extra-index-url', 'https://download.pytorch.org/whl/cpu'], check=True)
        subprocess.run([str(python), 'core.py', 'prerequisites', '--models', '--no-pretraineds-hifigan', '--no-exe'], check=True, cwd=CODE)
    return python


def convert(source, output, folder, log=print, pitch=0, index_rate=0.75):
    """Path of `source` spoken in the owner's own trained voice, or None when there is no model yet."""
    try:
        model = kaggle.output(NAME, folder)
        pth = next(iter(Path(model).rglob('owner.pth')), None) if model else None
        index = next(iter(Path(model).rglob('owner.index')), None) if model else None
        if not pth:
            return None
        python = setup(log)
        subprocess.run([str(python), 'core.py', 'infer', '--input-path', str(Path(source).resolve()),
                        '--output-path', str(Path(output).resolve()), '--pth-path', str(pth.resolve()),
                        '--index-path', str(index.resolve()) if index else '', '--pitch', str(pitch),
                        '--index-rate', str(index_rate), '--protect', '0.4'], check=True, cwd=CODE, timeout=1800)
        return Path(output) if Path(output).exists() else None
    except Exception as error:
        log(f'own voice model unavailable: {str(error)[:200]}')
        return None
