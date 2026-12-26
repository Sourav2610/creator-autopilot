"""Test once (owner, 2026-12-27: use the picture quota the Shorts no longer need for his daily photo): the avatar in a new
place from three CLOSE-UPS of his face instead of one wide stage picture, in which the face was only a few pixels."""
import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import avatar_photo as ap, quality  # noqa: E402

OUT = Path('photo-ref-test')
OUT.mkdir(exist_ok=True)
faces = quality._Faces()
looks = [ap.LOOKS / f'look_{n}.jpg' for n in ('11', '06', '03')]
crops, features = [], []
for look in looks:
    image = cv2.imread(str(look))
    x, y, w, h = faces.box(image)
    side = int(max(w, h) * 2.0)
    cx, cy = int(x + w / 2), int(y + h / 2)
    x0, y0 = max(0, cx - side // 2), max(0, cy - int(side * 0.55))
    crop = cv2.resize(image[y0:y0 + side, x0:x0 + side], (512, 512), interpolation=cv2.INTER_LANCZOS4)
    path = OUT / f'ref_{look.stem}.jpg'
    cv2.imwrite(str(path), crop, [cv2.IMWRITE_JPEG_QUALITY, 95])
    crops.append(path)
    features.append(faces.feature(crop))
print('references against each other:', [round(faces.same(features[0], f), 3) for f in features[1:]], flush=True)

SCENES = {
    'cafe': 'sitting by a big cafe window with a cup of chai, warm morning light, wearing a beige knitted sweater',
    'valley': 'standing in a misty green valley with a waterfall behind, natural daylight, wearing an olive casual shirt with rolled sleeves',
}
PROMPT = ('Images 0, 1 and 2 are close-ups of the same man. Make a new candid Instagram photo of exactly this man: identical face, '
          'same thick black handlebar moustache, same nose, eyes, eyebrows, jaw, wavy black hair and skin tone as in the images. He is {place}. '
          'Waist-up framing, face clearly visible and looking near the camera, relaxed natural expression. Photorealistic, real skin '
          'texture, 50mm lens, soft background, no text, no microphone, no neon sign.')


def ask(model, prompt, seed, width, height, extra):
    fields = {'prompt': prompt, 'width': width, 'height': height, 'seed': seed, **extra}
    files = {f'input_image_{n}': (p.name, p.read_bytes()) for n, p in enumerate(crops)}
    body, kind = ap._multipart(fields, files)
    account, token = os.environ['CLOUDFLARE_ACCOUNT_ID'].strip(), os.environ['CLOUDFLARE_AI_TOKEN'].strip()
    request = Request(f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}', data=body, method='POST',
                      headers={'Authorization': f'Bearer {token}', 'Content-Type': kind})
    try:
        with urlopen(request, timeout=240) as response:
            raw = response.read()
    except HTTPError as error:
        raise RuntimeError(f'HTTP {error.code}: {error.read(300).decode("utf-8", "replace")}') from None
    import base64
    return base64.b64decode((json.loads(raw).get('result') or {})['image'])


results = {}
for name, model, scene, seed, size, extra in (
        ('klein9_cafe', '@cf/black-forest-labs/flux-2-klein-9b', 'cafe', 11, (1024, 1280), {}),
        ('klein9_valley', '@cf/black-forest-labs/flux-2-klein-9b', 'valley', 7, (1024, 1280), {}),
        ('klein4_cafe', '@cf/black-forest-labs/flux-2-klein-4b', 'cafe', 11, (1024, 1280), {}),
        ('dev_cafe', '@cf/black-forest-labs/flux-2-dev', 'cafe', 11, (768, 960), {'steps': 20})):
    try:
        path = OUT / f'{name}.jpg'
        path.write_bytes(ask(model, PROMPT.format(place=SCENES[scene]), seed, *size, extra))
        found = faces.feature(cv2.imread(str(path)))
        results[name] = [round(faces.same(found, f), 3) for f in features] if found is not None else 'no face'
    except Exception as error:
        results[name] = str(error)[:250]
    print(name, results[name], flush=True)
(OUT / 'results.json').write_text(json.dumps(results, indent=1))
