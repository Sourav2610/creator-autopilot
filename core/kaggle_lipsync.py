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
# The web demo is not needed; mediapipe 0.10.11 has no Linux wheel on PyPI any more, 0.10.15 is the nearest.
sh('cd /kaggle/tmp/code && sed -i -e "/^gradio/d" -e "s/^mediapipe==0.10.11/mediapipe==0.10.15/" requirements.txt')
sh(f'cd /kaggle/tmp/code && uv pip install -q --python {py} --index-strategy unsafe-best-match '
   '-r requirements.txt "huggingface_hub[cli]==0.30.2"')  # torch index + PyPI, best version from either
sh(f'cd /kaggle/tmp/code && {py} -c "from huggingface_hub import hf_hub_download as d; '
   '[d(\'ByteDance/LatentSync-1.5\', f, local_dir=\'checkpoints\') for f in (\'latentsync_unet.pt\', \'whisper/tiny.pt\')]"')
sh(f'cd /kaggle/tmp/code && {py} -m scripts.inference --unet_config_path configs/unet/stage2.yaml '
   f'--inference_ckpt_path checkpoints/latentsync_unet.pt --inference_steps 20 --guidance_scale 1.5 '
   f'--video_path {inp}/video.mp4 --audio_path {inp}/voice.wav --video_out_path /kaggle/working/out.mp4')
print('DONE', flush=True)
'''.replace('COMMIT', COMMIT)


def ready():
    from core import kaggle
    return kaggle.ready()


def sync(video, voice, output, folder, log=print, wait=6000):  # a 30-40 s reel takes about an hour on a T4
    """Path of the lip-synced video, or None."""
    from core import kaggle
    if not kaggle.ready():
        return None
    try:
        staging = Path(folder) / 'kaggle-staging'
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True)
        shutil.copyfile(video, staging / 'video.mp4')
        shutil.copyfile(voice, staging / 'voice.wav')
        out = kaggle.run(KERNEL, [staging / 'video.mp4', staging / 'voice.wav'], RUN, folder, log=log, wait=wait)
        result = next(iter(Path(out).rglob('out.mp4')), None) if out else None
        if result:
            shutil.copyfile(result, output)
            return Path(output)
    except Exception as error:
        log(f'Kaggle lip-sync failed: {str(error)[:300]}')
    return None
