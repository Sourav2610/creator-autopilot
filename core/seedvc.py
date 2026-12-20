"""Seed-VC (GPL-3.0, github.com/Plachtaa/seed-vc): zero-shot voice conversion that keeps the source's timing,
pauses and delivery and takes the timbre from up to 30 s of the owner's voice. Runs on CPU in its own venv."""
import os
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
VENV = HOME / '.seedvc-venv'
CODE = HOME / '.seedvc-code'
PACKAGES = ['accelerate', 'scipy==1.13.1', 'librosa==0.10.2', 'huggingface-hub>=0.28.1', 'munch==4.0.0', 'einops==0.8.0',
            'descript-audio-codec==1.0.0', 'pydub==0.25.1', 'resemblyzer', 'jiwer==3.0.3', 'transformers==4.46.3',
            'soundfile==0.12.1', 'modelscope==1.18.1', 'funasr==1.1.5', 'numpy==1.26.4', 'hydra-core==1.3.2', 'pyyaml',
            'python-dotenv']


def _python():
    return VENV / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def setup(log=print):
    if not CODE.exists():
        subprocess.run(['git', 'clone', '--depth', '1', 'https://github.com/Plachtaa/seed-vc', str(CODE)], check=True)
    if _python().exists() and subprocess.run([str(_python()), '-c', 'import torch, librosa, munch; torch.jit.script'],
                                             capture_output=True).returncode == 0:
        return
    log('Setting up Seed-VC (first time only)')
    subprocess.run([sys.executable, '-m', 'venv', str(VENV)], check=True)
    pip = [str(_python()), '-m', 'pip', 'install', '--quiet']
    subprocess.run(pip + ['--upgrade', 'pip'], check=True)
    pins = ['torch==2.4.0', 'torchaudio==2.4.0']
    subprocess.run(pip + pins + ['--index-url', 'https://download.pytorch.org/whl/cpu'], check=True)
    # Pinned again here so no package upgrades torch (newer torch dropped torch.jit.script, which Seed-VC uses)
    subprocess.run(pip + PACKAGES + pins + ['--extra-index-url', 'https://download.pytorch.org/whl/cpu'], check=True)


def convert(source, reference, output_dir, steps=30, log=print):
    """Path of the converted WAV (same length and timing as the source)."""
    setup(log)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(_python()), 'inference.py', '--source', str(Path(source).resolve()),
                    '--target', str(Path(reference).resolve()), '--output', str(output_dir.resolve()),
                    '--diffusion-steps', str(steps), '--length-adjust', '1.0', '--inference-cfg-rate', '0.7',
                    '--f0-condition', 'False', '--fp16', 'False'], check=True, cwd=CODE, timeout=3000)
    found = sorted(output_dir.glob('*.wav'), key=lambda p: p.stat().st_mtime)
    if not found:
        raise RuntimeError('Seed-VC wrote no audio')
    return found[-1]
