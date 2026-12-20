"""Run a script on Kaggle's free GPU (30 h a week) with private input files, wait, and fetch its output files.

Needs KAGGLE_USERNAME and KAGGLE_KEY. Every dataset and kernel is private to the owner's Kaggle account.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


def ready():
    return bool(os.environ.get('KAGGLE_USERNAME') and os.environ.get('KAGGLE_KEY'))


def _kaggle(*args, check=True):
    result = subprocess.run([sys.executable, '-m', 'kaggle.cli', *map(str, args)], capture_output=True, text=True)
    if check and result.returncode:
        raise RuntimeError(f'kaggle {args[0]} {args[1]}: {(result.stderr or result.stdout)[-300:]}')
    return result.stdout + result.stderr


def run(name, files, script, folder, log=print, wait=2700, gpu=True, keep_dataset=False):
    """Folder with the kernel's output files after it completes, or None. `files`: paths uploaded as its input."""
    if not ready():
        return None
    user = os.environ['KAGGLE_USERNAME'].strip().lower()
    folder = Path(folder) / f'kaggle-{name}'
    shutil.rmtree(folder, ignore_errors=True)
    data, code, out = folder / 'data', folder / 'code', folder / 'out'
    for path in (data, code, out):
        path.mkdir(parents=True)
    subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', 'kaggle', 'six'], check=True)
    dataset = f'{user}/{name}-input'
    for file in files:
        shutil.copyfile(file, data / Path(file).name)
    (data / 'dataset-metadata.json').write_text(json.dumps(
        {'id': dataset, 'title': f'{name}-input', 'licenses': [{'name': 'other'}]}))
    if 'ready' in _kaggle('datasets', 'status', dataset, check=False).lower():
        _kaggle('datasets', 'version', '-p', data, '-m', time.strftime('%Y-%m-%d %H:%M'))
    else:
        _kaggle('datasets', 'create', '-p', data)
    for _ in range(60):  # the new version must finish processing before the kernel mounts it
        time.sleep(10)
        if 'ready' in _kaggle('datasets', 'status', dataset, check=False).lower():
            break
    (code / 'run.py').write_text(script, encoding='utf-8')
    (code / 'kernel-metadata.json').write_text(json.dumps({
        'id': f'{user}/{name}', 'title': name, 'code_file': 'run.py', 'language': 'python', 'kernel_type': 'script',
        'is_private': True, 'enable_gpu': gpu, 'enable_internet': True,
        **({'machine_shape': 'NvidiaTeslaT4'} if gpu else {}), 'dataset_sources': [dataset]}))
    pushed = _kaggle('kernels', 'push', '-p', code)
    # The real address is in the push reply (kaggle.com/code/<owner>/<slug>); the owner part may differ in case.
    found = __import__('re').search(r'kaggle\.com/code/([^/\s]+)/([^/\s?]+)', pushed)
    kernel = f'{found.group(1)}/{found.group(2)}' if found else f'{user}/{name}'
    log(f'Kaggle job {kernel} started')
    started, status = time.time(), ''
    while time.time() - started < wait:
        time.sleep(45)
        reply = _kaggle('kernels', 'status', kernel, check=False).lower()
        # Kaggle answers e.g. 'has status "KernelWorkerStatus.COMPLETE"' (older CLIs: 'has status "complete"').
        match = (__import__('re').search(r'kernelworkerstatus\.(\w+)', reply)
                 or __import__('re').search(r'status\W+(\w+)', reply))
        if not match:
            log(f'Kaggle status unreadable: {reply.strip()[-200:]}')
            continue
        status = match.group(1)
        if status in ('complete', 'error', 'cancelacknowledged', 'cancelrequested', 'cancelled'):
            break
    _kaggle('kernels', 'output', kernel, '-p', out, check=False)
    if 'complete' in status:
        log(f'Kaggle job {name} done in {(time.time() - started) / 60:.0f} min')
        return out
    logs = sorted(out.glob('*.log'))
    log(f'Kaggle job {name} failed ({status.strip()[-120:]}): {_errors(logs[0]) if logs else "no log"}')
    return None


def _errors(path):
    """The lines of a Kaggle log that explain a failure (its tail is only notebook-conversion noise)."""
    import json
    try:
        lines = [entry.get('data', '') for entry in json.loads(path.read_text(errors='ignore'))]
    except Exception:
        lines = path.read_text(errors='ignore').splitlines()
    text = ''.join(lines).splitlines()
    keep = [line for line in text if any(w in line for w in ('Error', 'Traceback', 'error:', 'Killed', 'No such'))
            and 'SyntaxWarning' not in line]
    return ' | '.join((keep or text)[-12:])[-1500:]


def output(name, folder):
    """Download the latest output files of an earlier kernel run (e.g. a trained model); folder or None."""
    if not ready():
        return None
    subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', 'kaggle', 'six'], check=True)
    out = Path(folder) / f'kaggle-{name}-output'
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    _kaggle('kernels', 'output', f"{os.environ['KAGGLE_USERNAME'].strip().lower()}/{name}", '-p', out, check=False)
    return out if any(out.iterdir()) else None
