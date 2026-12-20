"""Full-length lip-sync on Kaggle's free GPU (30 h a week): LatentSync 1.5 (8 GB VRAM, fits a T4), no 8 s limit.

Flow: the base video and the voice go up as a private Kaggle dataset version, a private GPU script kernel is pushed
that installs LatentSync in its own Python 3.10 env and writes out.mp4, and this side waits and downloads it.
Needs KAGGLE_USERNAME and KAGGLE_KEY (GitHub secrets). Returns None on any failure so the caller can fall back.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

DATASET = 'stage-lipsync-input'
KERNEL = 'stage-lipsync-run'
COMMIT = '3c3a1a2b62'  # LatentSync code as of v1.5 (v1.6 needs 18 GB, more than a T4 has)

RUN = r'''
import glob, os, shutil, subprocess
def sh(cmd):
    print('+', cmd, flush=True)
    subprocess.run(cmd, shell=True, check=True)
inp = glob.glob('/kaggle/input/**/voice.wav', recursive=True)[0].rsplit('/', 1)[0]
sh('pip install -q uv')
sh('uv python install 3.10 && uv venv -p 3.10 /kaggle/tmp/ls')
py = '/kaggle/tmp/ls/bin/python'
sh('git clone -q https://github.com/bytedance/LatentSync /kaggle/tmp/code && cd /kaggle/tmp/code && git checkout -q COMMIT')
sh(f'cd /kaggle/tmp/code && uv pip install -q --python {py} -r requirements.txt huggingface_hub[cli]')
sh(f'cd /kaggle/tmp/code && {py} -c "from huggingface_hub import hf_hub_download as d; '
   '[d(\'ByteDance/LatentSync-1.5\', f, local_dir=\'checkpoints\') for f in (\'latentsync_unet.pt\', \'whisper/tiny.pt\')]"')
sh(f'cd /kaggle/tmp/code && {py} -m scripts.inference --unet_config_path configs/unet/stage2.yaml '
   f'--inference_ckpt_path checkpoints/latentsync_unet.pt --inference_steps 20 --guidance_scale 1.5 '
   f'--video_path {inp}/video.mp4 --audio_path {inp}/voice.wav --video_out_path /kaggle/working/out.mp4')
print('DONE', flush=True)
'''.replace('COMMIT', COMMIT)


def ready():
    return bool(os.environ.get('KAGGLE_USERNAME') and os.environ.get('KAGGLE_KEY'))


def _kaggle(*args, check=True):
    result = subprocess.run([sys.executable, '-m', 'kaggle.cli', *map(str, args)], capture_output=True, text=True)
    if check and result.returncode:
        raise RuntimeError(f'kaggle {args[0]} {args[1]}: {(result.stderr or result.stdout)[-300:]}')
    return result.stdout + result.stderr


def sync(video, voice, output, folder, log=print, wait=2700):
    """Path of the lip-synced video, or None."""
    if not ready():
        return None
    user = os.environ['KAGGLE_USERNAME']
    folder = Path(folder) / 'kaggle'
    shutil.rmtree(folder, ignore_errors=True)
    data, code = folder / 'data', folder / 'code'
    data.mkdir(parents=True)
    code.mkdir()
    try:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', 'kaggle', 'six'], check=True)
        shutil.copyfile(video, data / 'video.mp4')
        shutil.copyfile(voice, data / 'voice.wav')
        (data / 'dataset-metadata.json').write_text(json.dumps(
            {'id': f'{user}/{DATASET}', 'title': DATASET, 'licenses': [{'name': 'other'}]}))
        exists = 'ready' in _kaggle('datasets', 'status', f'{user}/{DATASET}', check=False).lower()
        if exists:
            _kaggle('datasets', 'version', '-p', data, '-m', time.strftime('%Y-%m-%d %H:%M'))
        else:
            _kaggle('datasets', 'create', '-p', data)
        for _ in range(60):  # the new version must finish processing before the kernel mounts it
            if 'ready' in _kaggle('datasets', 'status', f'{user}/{DATASET}', check=False).lower():
                break
            time.sleep(10)
        (code / 'run.py').write_text(RUN, encoding='utf-8')
        (code / 'kernel-metadata.json').write_text(json.dumps({
            'id': f'{user}/{KERNEL}', 'title': KERNEL, 'code_file': 'run.py', 'language': 'python',
            'kernel_type': 'script', 'is_private': True, 'enable_gpu': True, 'enable_internet': True,
            'machine_shape': 'NvidiaTeslaT4', 'dataset_sources': [f'{user}/{DATASET}']}))
        _kaggle('kernels', 'push', '-p', code)
        log('Kaggle GPU lip-sync started')
        started = time.time()
        status = ''
        while time.time() - started < wait:
            time.sleep(45)
            status = _kaggle('kernels', 'status', f'{user}/{KERNEL}', check=False).lower()
            if any(word in status for word in ('complete', 'error', 'cancel')):
                break
        _kaggle('kernels', 'output', f'{user}/{KERNEL}', '-p', folder, check=False)
        result = folder / 'out.mp4'
        if 'complete' in status and result.exists():
            shutil.copyfile(result, output)
            log(f'Kaggle lip-sync done in {(time.time() - started) / 60:.0f} min')
            return Path(output)
        logs = sorted(folder.glob('*.log'))
        log(f'Kaggle lip-sync failed ({status.strip()[-120:]}): '
            f'{logs[0].read_text(errors="ignore")[-600:] if logs else "no log"}')
    except Exception as error:
        log(f'Kaggle lip-sync failed: {str(error)[:300]}')
    return None
