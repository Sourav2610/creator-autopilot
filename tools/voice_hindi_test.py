"""Run by hand, once: the owner's voice on Resemble's Hindi-only Chatterbox model, reading lines of a finished film.

His voice notes and the result are private: they leave only encrypted to the certificate of whoever started the run.
"""
import base64
import io
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import media, owner_voice as ov  # noqa: E402

TEMP = Path(os.environ['RUNNER_TEMP']) / 'voice'
LINES = [line for line, _ in json.loads(Path('films/cyclops/film.json').read_text(encoding='utf-8'))['lines'][:6]]


def main():
    TEMP.mkdir(parents=True, exist_ok=True)
    ref = ov.reference(TEMP, log=lambda text: None)
    others = [str(p) for p in sorted(TEMP.glob('voice??.wav'))]
    ov.setup()
    started = time.time()
    lines = ov._run({'mode': 'clone', 'weights': 'hi', 'ref': str(ref), 'pace': 0.4, 'emotion': 0.45, 'lines': LINES,
                     'compare': others}, TEMP, len(LINES), print)
    report = {'seconds to make': round(time.time() - started), 'heard right (0-1)': [round(ov.score(a, l, TEMP), 2) for a, l in zip(lines, LINES)],
              'heard': [ov.heard(a, TEMP) for a in lines], 'likeness': json.loads((TEMP / 'cloned' / 'likeness.json').read_text())}
    gap = np.zeros(int(media.RATE * 0.45), np.float32)
    whole = np.concatenate([part for line in lines for part in (line, gap)])
    report['seconds of speech'] = round(len(whole) / media.RATE, 1)
    media.write_wav(whole, TEMP / 'all.wav')
    media.run('-i', TEMP / 'all.wav', '-b:a', '192k', TEMP / 'meri_awaaz_hindi_model.mp3')
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, 'w') as archive:
        archive.write(TEMP / 'meri_awaaz_hindi_model.mp3', 'meri_awaaz_hindi_model.mp3')
        archive.write(ref, 'reference.wav')
        archive.writestr('report.json', json.dumps(report, ensure_ascii=False, indent=1))
    cert = TEMP / 'cert.pem'
    cert.write_bytes(base64.b64decode(os.environ['CERT']))
    sealed = subprocess.run(['openssl', 'smime', '-encrypt', '-aes256', '-binary', '-outform', 'DER', str(cert)],
                            input=packed.getvalue(), capture_output=True, check=True).stdout
    Path('out.der').write_bytes(sealed)
    print('sealed', len(sealed))


if __name__ == '__main__':
    main()
