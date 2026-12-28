"""Run by hand: the owner's own reference photos (sent to the bot) as the face for the daily AI photo.

MODE=list  a sheet of the photos with exactly one clear face, and how alike the faces are
MODE=make  new photos from the chosen ones (PICKS=3,8,11), with the face check
MODE=moments  photos of config/moments.json (MAKE=0,3s: numbers, 's' for the story), made as the real job makes them;
              SEED=tries for each
This repository and its logs are public, so everything leaves only encrypted to the certificate of whoever started the
run (out.der); nothing about the photos is printed and nothing is posted or sent.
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

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import avatar_photo as ap, quality, telegram, worker_api  # noqa: E402

TEMP = Path(os.environ['RUNNER_TEMP']) / 'own'
TEMP.mkdir(parents=True, exist_ok=True)
SCENES = {
    'cafe': ('a cosy cafe by a big window, a cup of chai in front of him', 'a beige knitted sweater'),
    'valley': ('a misty green valley with a waterfall far behind', 'an olive green casual shirt with rolled sleeves'),
    'street': ('a city street at blue hour with warm lamps', 'a black t-shirt and a brown leather jacket'),
}


def faces_in(detector, image):
    height, width = image.shape[:2]
    detector.setInputSize((width, height))
    found = detector.detect(image)[1]
    return [] if found is None else [f for f in found if f[2] > 40 and f[14] > 0.75]


def fetch(file_id, target, tries=4):
    """Telegram drops a download now and then; try again before giving a photo up."""
    for n in range(tries):
        try:
            return telegram.download(file_id, target)
        except Exception:
            if n == tries - 1:
                raise
            time.sleep(2 * (n + 1))


def closeup(image, face, size=512, room=2.0):
    x, y, w, h = face[:4]
    side = int(max(w, h) * room)
    left, top = int(x + w / 2 - side / 2), int(y + h / 2 - side * 0.55)
    padded = cv2.copyMakeBorder(image, side, side, side, side, cv2.BORDER_REPLICATE)
    return cv2.resize(padded[top + side:top + 2 * side, left + side:left + 2 * side], (size, size), interpolation=cv2.INTER_AREA)


def moments(files, report):
    plans = json.loads((Path(__file__).resolve().parents[1] / 'config' / 'moments.json').read_text(encoding='utf-8'))
    for name in os.environ['MAKE'].split(','):
        plan, story, notes = plans[int(name.rstrip('s'))], name.endswith('s'), []
        target = TEMP / f'moment_{name}.jpg'
        try:
            report[name] = ap.scene(plan['outfit'], plan['place'], plan['story_doing' if story else 'doing'], target,
                                    int(name.rstrip('s')) + (500 if story else 0) + 1, log=notes.append, frame=plan['frame'],
                                    tries=int(os.environ.get('SEED') or 2), **({'width': 864, 'height': 1536} if story else {}))
            files[target.name] = target.read_bytes()
        except Exception as error:
            report[name] = str(error)[:200]
        report[f'{name} notes'] = notes
        for number, path in enumerate(sorted(TEMP.glob('candidate_*.jpg'))):
            files[f'moment_{name}_try{number}.jpg'] = path.read_bytes()
            path.unlink()
        if isinstance(report[name], str) and '429' in report[name]:
            break
    report['neurons used'] = ap.spent()


def main():
    files, kit, report = {}, quality._Faces(), {}
    if os.environ['MODE'] == 'moments':
        moments(files, report)
        return seal(files, report)
    ids = worker_api.memory_get('face_refs') or []
    own = {}
    wanted = [int(n) for n in os.environ.get('PICKS', '').split(',') if n.strip()]
    for n, file_id in enumerate(ids):
        if os.environ['MODE'] == 'make' and n not in wanted:
            continue
        try:
            image = cv2.imread(str(fetch(file_id, TEMP / f'{n}.jpg')))
            scale = min(1, 1600 / max(image.shape[:2]))
            image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            found = faces_in(kit.detector, image)
        except Exception as error:
            report[f'photo {n} not read'] = type(error).__name__
            continue
        if len(found) == 1:
            own[n] = (closeup(image, found[0]), kit.recognizer.feature(kit.recognizer.alignCrop(image, found[0])), int(found[0][2]))
    report['photos'], report['usable'] = len(ids), len(own)
    if os.environ['MODE'] == 'list':
        avatar = ap.closeups(kit)[1]
        for n, (_, feature, width) in own.items():
            others = [kit.same(feature, f) for m, (_, f, _) in own.items() if m != n]
            report[n] = {'face_px': width, 'like_others': round(float(np.median(others)), 2) if others else 0,
                         'like_avatar': round(max(kit.same(feature, a) for a in avatar), 2)}
        tiles = []
        for n, (crop, _, _) in own.items():
            tile = cv2.resize(crop, (260, 260), interpolation=cv2.INTER_AREA)
            cv2.putText(tile, str(n), (8, 34), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 255, 255), 3)
            tiles.append(tile)
        while len(tiles) % 7:
            tiles.append(np.zeros((260, 260, 3), np.uint8))
        if tiles:
            sheet = np.vstack([np.hstack(tiles[i:i + 7]) for i in range(0, len(tiles), 7)])
            files['sheet.jpg'] = cv2.imencode('.jpg', sheet)[1].tobytes()
    else:
        picks = [own[n] for n in wanted if n in own]
        if not picks:
            raise SystemExit('none of the chosen photos could be read')
        crops = [cv2.imencode('.jpg', p[0], [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes() for p in picks]
        for name in os.environ['MAKE'].split(','):
            place, outfit = SCENES[name]
            prompt = (f'Images 0 to {len(crops) - 1} are real close-ups of the same man. Make a new candid photo of exactly this man, so that '
                      'his family would recognise him at once: copy his real face shape, cheeks, jaw, nose, eyes, eyebrows, moustache, '
                      f'beard, hairline, hairstyle, skin tone and age from the images, do not beautify or slim him. He is in {place}, wearing {outfit}. '
                      'Waist-up framing, face clearly visible, looking near the camera, relaxed. Photorealistic, natural skin texture, '
                      'natural light, 50mm lens, soft background, no text.')
            try:
                data = ap._cloudflare(ap.MODEL, crops, prompt, int(os.environ.get('SEED') or 11), 1024, 1280)
                files[f'{name}.jpg'] = data
                found = kit.feature(cv2.imdecode(np.frombuffer(data, np.uint8), 1))
                report[name] = [round(kit.same(found, p[1]), 3) for p in picks] if found is not None else 'no face'
            except Exception as error:
                report[name] = str(error)[:200]
    seal(files, report)


def seal(files, report):
    files['report.json'] = json.dumps(report, indent=1).encode()
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, 'w') as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    cert = TEMP / 'cert.pem'
    cert.write_bytes(base64.b64decode(os.environ['CERT']))
    sealed = subprocess.run(['openssl', 'smime', '-encrypt', '-aes256', '-binary', '-outform', 'DER', str(cert)],
                            input=packed.getvalue(), capture_output=True, check=True).stdout
    Path('out.der').write_bytes(sealed)
    print('sealed', len(sealed))


if __name__ == '__main__':
    main()
