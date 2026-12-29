"""Run by hand: which way of making the owner's voice sounds most like him, line after line.

He said of the first try (29 Dec 2026): "sometimes it is me, sometimes not". So every line is made four times from two of his
notes, the take most like him is kept, and the same is tried again through his own trained voice model (RVC, version C).

His voice notes and the result are private: they leave only encrypted to the certificate of whoever started the run.
"""
import base64
import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import media, own_film, owner_voice as ov  # noqa: E402

TEMP = Path(os.environ['RUNNER_TEMP']) / 'voice'
FILM = os.environ.get('FILM', '')  # a whole film in version B, the one he chose on 29 Dec 2026; empty: the first comparison
LINES = [line for line, _ in json.loads(Path(f"films/{FILM or 'cyclops'}/film.json").read_text(encoding='utf-8'))['lines']]
PART, PARTS = (int(v) for v in os.environ.get('PART', '1/1').split('/'))
# Which lines of the film: all, or only those that came out badly the last time ("2,12,14"); each part makes its share.
NUMBERS = [int(n) for n in os.environ.get('ONLY', '').split(',') if n.strip()] or list(range(1, len(LINES) + 1))
AGAIN = len(NUMBERS) < len(LINES)
NUMBERS = NUMBERS[PART - 1::PARTS] if FILM else NUMBERS[:6]
LINES = [LINES[n - 1] for n in NUMBERS]


def second_reference(folder, first):
    """A clip from another note than the first reference, so one odd recording does not decide the voice."""
    clips = sorted(((ov._seconds(p), p) for p in folder.glob('voice??.wav')), reverse=True)[1:]
    if not clips or clips[0][0] < 5:
        return first
    length, best = clips[0]
    seconds, out = min(10.0, length), folder / 'reference2.wav'
    media.run('-ss', round(ov.best_window(best, seconds), 2), '-t', seconds, '-i', best, '-af', 'loudnorm=I=-18', '-ac', 1, '-ar', 24000, out)
    return out


def likeness(notes, clips, folder, name):
    """Independent speaker model: {"clips": [...], "real": [...]}."""
    job = folder / f'{name}.json'
    job.write_text(json.dumps({'notes': notes, 'clips': [str(c) for c in clips], 'out': str(folder / f'{name}_out.json')}))
    subprocess.run([str(ov._python()), 'tools/voice_judge.py', str(job)], check=True)
    return json.loads((folder / f'{name}_out.json').read_text())


def pick(takes, alike, clear):
    """Per line the take most like him among those spoken about as clearly as the clearest one. A take far longer than
    the others has noise or a false ending behind its words (Cyclops line 11, 2026-12-29: 11.6 s instead of 7)."""
    usual = float(np.median([len(take) for take in takes]))
    whole = [n for n in range(len(takes)) if len(takes[n]) <= 1.3 * usual]
    best = max(clear[n] for n in whole)
    return max((n for n in whole if clear[n] >= best - 0.12), key=lambda n: alike[n])


def join(lines, path):
    gap = np.zeros(int(media.RATE * 0.45), np.float32)
    media.write_wav(np.concatenate([part for line in lines for part in (line, gap)]), path)
    return path


def main():
    from core import rvc
    TEMP.mkdir(parents=True, exist_ok=True)
    refs = [ov.reference(TEMP, log=lambda text: None)]
    notes = [str(p) for p in sorted(TEMP.glob('voice??.wav'))]
    refs.append(second_reference(TEMP, refs[0]))
    ov.setup()
    pip = [str(ov._python()), '-m', 'pip', 'install', '--quiet']
    # Without its own dependencies: they replaced torchaudio, and the cloning model could no longer save (2026-12-29).
    subprocess.run(pip + ['--no-deps', 'speechbrain'], check=True)
    subprocess.run(pip + ['hyperpyyaml', 'joblib', 'sentencepiece', 'scipy', 'packaging', 'tqdm', 'torch==2.6.0', 'torchaudio==2.6.0',
                          '--extra-index-url', ov.TORCH_INDEX], check=True)
    subprocess.run([str(ov._python()), '-c', 'import io,torch,torchaudio;print(torch.__version__, torchaudio.__version__);'
                    'torchaudio.save("try.wav", torch.zeros(1, 2400), 24000)'], check=True)
    likeness(notes, refs, TEMP, 'try')  # fails here, not after half an hour, when a tool is missing
    model = rvc.kaggle.output(rvc.NAME, TEMP)
    rvc.kaggle.output = lambda *_: model  # one download for all lines
    count, takes = len(LINES), [[] for _ in LINES]
    for ref, pace in [(ref, pace) for ref in refs for pace in ((0.4, 0.6) if AGAIN else (0.4,))]:
        made = ov._run({'mode': 'clone', 'weights': 'hi', 'ref': str(ref), 'pace': pace, 'emotion': 0.45, 'lines': LINES * 2}, TEMP, count * 2, print)
        for n, audio in enumerate(made):
            takes[n % count].append(audio)
    files = []
    for n, line in enumerate(takes):
        for k, audio in enumerate(line):
            files.append(TEMP / f'take_{n}_{k}.wav')
            media.write_wav(audio, files[-1])
    judged = likeness(notes, files, TEMP, 'takes')
    size = len(takes[0])
    alike = [judged['clips'][n * size:(n + 1) * size] for n in range(count)]
    clear = [[round(ov.score(audio, LINES[n], TEMP), 2) for audio in line] for n, line in enumerate(takes)]
    chosen = [pick(takes[n], alike[n], clear[n]) for n in range(count)]
    best = [takes[n][chosen[n]] for n in range(count)]
    versions = {'A': best}
    for name, index in (('B', 0.4),) if FILM else (('B', 0.4), ('C', 0.75)):
        lines = []
        for n, audio in enumerate(best):
            source, out = TEMP / f'best_{n}.wav', TEMP / f'{name}_{n}.wav'
            media.write_wav(audio, source)
            own = rvc.convert(source, out, TEMP, log=lambda text: None, index_rate=index)
            if not own:
                break
            media.run('-i', out, '-ac', 1, '-ar', media.RATE, '-c:a', 'pcm_s16le', TEMP / f'{name}_{n}_24k.wav')
            lines.append(media.read_wav(TEMP / f'{name}_{n}_24k.wav'))
        if len(lines) == count:
            versions[name] = lines
    report = {'lines': NUMBERS, 'heard': [ov.heard(audio, TEMP) for audio in versions.get('B', [])], 'his real voice': judged['real'], 'all takes': alike, 'clear': clear, 'chosen': chosen, 'versions': {}}
    for name, lines in versions.items():
        paths = []
        for n, audio in enumerate(lines):
            paths.append(TEMP / f'final_{name}_{n}.wav')
            media.write_wav(audio, paths[-1])
        report['versions'][name] = {'alike': likeness(notes, paths, TEMP, f'final{name}')['clips'],
                                    'clear': [round(ov.score(a, line, TEMP), 2) for a, line in zip(lines, LINES)]}
        media.run('-i', join(lines, TEMP / f'all_{name}.wav'), '-b:a', '192k', TEMP / f'awaaz_{name}.mp3')
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, 'w') as archive:
        for name in versions:
            archive.write(TEMP / f'awaaz_{name}.mp3', f'awaaz_{name}.mp3')
        for n, audio in enumerate(versions.get('B', []) if FILM else []):
            media.write_wav(audio, TEMP / 'line.wav')
            archive.write(TEMP / 'line.wav', f'line_{NUMBERS[n]:02d}.wav')
            own_film.keep_line(FILM, NUMBERS[n], TEMP / 'line.wav', LINES[n])  # private; `core.own_film build` uses it
        archive.writestr('report.json', json.dumps(report, ensure_ascii=False, indent=1))
    cert = TEMP / 'cert.pem'
    cert.write_bytes(base64.b64decode(os.environ['CERT']))
    sealed = subprocess.run(['openssl', 'smime', '-encrypt', '-aes256', '-binary', '-outform', 'DER', str(cert)],
                            input=packed.getvalue(), capture_output=True, check=True).stdout
    Path('out.der').write_bytes(sealed)
    print('sealed', len(sealed))


if __name__ == '__main__':
    main()
