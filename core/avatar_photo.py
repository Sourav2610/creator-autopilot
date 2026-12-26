"""Feed photos of the owner's own AI avatar in a new place: the face stays his, only clothes and scene change.

The stage looks (assets/looks/look_*.jpg) are the approved avatar of Sourav; his real photos are never used.
An image model that edits from reference pictures puts that same man into the day's scene. Every result is checked
against the reference face (OpenCV SFace); a picture that does not keep his face is never sent for approval.

Engine: FLUX.2 on Cloudflare Workers AI, 10,000 free neurons a day (about five pictures). Gemini's picture API has no
free quota. Pictures are made days ahead (core/post_bank.py) right after the quota refills.
"""
import json
import os
import shutil
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

LOOKS = Path(__file__).resolve().parent.parent / 'assets' / 'looks'
SAME_FACE = 0.62  # SFace cosine against his close-ups; the owner still approves every picture himself
GOOD_FACE = 0.68  # good enough to stop trying


def _multipart(fields, files):
    boundary = uuid.uuid4().hex
    body = b''
    for name, value in fields.items():
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n').encode()
    for name, (filename, data) in files.items():
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
                 'Content-Type: image/jpeg\r\n\r\n').encode() + data + b'\r\n'
    return body + f'--{boundary}--\r\n'.encode(), f'multipart/form-data; boundary={boundary}'


def _cloudflare(model, closeups, prompt, seed, width, height, extra=None):
    import base64
    account = os.environ.get('CLOUDFLARE_ACCOUNT_ID', '').strip()
    token = os.environ.get('CLOUDFLARE_AI_TOKEN', '').strip()
    if not account or not token:
        raise RuntimeError('no Cloudflare AI credentials')
    body, kind = _multipart({'prompt': prompt[:2000], 'width': width, 'height': height, 'seed': seed, **(extra or {})},
                            {f'input_image_{n}': (f'{n}.jpg', data) for n, data in enumerate(closeups)})
    request = Request(f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}', data=body,
                      method='POST', headers={'Authorization': f'Bearer {token}', 'Content-Type': kind})
    try:
        with urlopen(request, timeout=240) as response:
            raw = response.read()
    except HTTPError as error:
        raise RuntimeError(f'HTTP {error.code}: {error.read(300).decode("utf-8", "replace")}') from None
    if raw[:2] == b'\xff\xd8' or raw[:4] == b'\x89PNG':
        return raw
    reply = json.loads(raw)
    image = (reply.get('result') or reply).get('image')
    if not image:
        raise RuntimeError(f'no image in reply: {str(reply)[:200]}')
    return base64.b64decode(image)


CLOSEUPS = ('look_11.jpg', 'look_06.jpg', 'look_03.jpg')  # the looks in which his face is largest


def closeups(faces):
    """Three 512x512 close-ups of the avatar's face and their face features. (With one whole stage picture as the
    reference the face was a few pixels wide and the match only 0.45-0.51; with these it was 0.64-0.78, 2026-12-27.)"""
    import cv2
    pictures, features = [], []
    for name in CLOSEUPS:
        image = cv2.imread(str(LOOKS / name))
        x, y, w, h = faces.box(image)
        side = int(max(w, h) * 2.0)
        left, top = max(0, int(x + w / 2) - side // 2), max(0, int(y + h / 2) - int(side * 0.55))
        crop = cv2.resize(image[top:top + side, left:left + side], (512, 512), interpolation=cv2.INTER_LANCZOS4)
        pictures.append(cv2.imencode('.jpg', crop, [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes())
        features.append(faces.feature(crop))
    return pictures, features


# (name, model, seeds tried, extra fields). klein-9b looks most natural and costs about 1,550 of the 10,000 free
# neurons a day; [dev] costs about 4,100, so it is only tried when klein is not answering.
ENGINES = [
    ('cloudflare flux-2-klein', '@cf/black-forest-labs/flux-2-klein-9b', (0, 1), {}),
    ('cloudflare flux-2-dev', '@cf/black-forest-labs/flux-2-dev', (0,), {'steps': 20}),
]


def scene(outfit, place, pose, output, day, log=print, width=1024, height=1280):
    """Make the owner's avatar in `place` wearing `outfit`; returns (engine, look name, face score).

    Raises RuntimeError when no engine kept his face (the post is then not sent for approval)."""
    import cv2
    from core import quality
    faces = quality._Faces()
    pictures, wanted = closeups(faces)
    prompt = ('Images 0, 1 and 2 are close-ups of the same man. Make a new candid Instagram photo of exactly this man: '
              'identical face, same thick black handlebar moustache, same nose, eyes, eyebrows, jaw, wavy black hair and '
              f'skin tone as in the images. He is in {place}, wearing {outfit}. {pose} Waist-up framing, his face clearly '
              'visible. Photorealistic, real skin texture, natural light, 50mm lens, no text, no watermark, no microphone, '
              'no neon sign. Everyday clothes only. Any number plate is out of frame.')
    best, tried = (0.0, None, None), []
    for name, model, seeds, extra in ENGINES:
        for seed in seeds:
            try:
                data = _cloudflare(model, pictures, prompt, int(day) * 7 + seed, width, height, extra)
            except Exception as error:
                log(f'photo {name} failed: {str(error)[:200]}')
                tried.append(f'{name}: error')
                break  # this engine is down or out of quota today: next engine
            candidate = Path(output).with_name(f'candidate_{len(tried)}.jpg')
            candidate.write_bytes(data)
            found = faces.feature(cv2.imread(str(candidate)))
            score = max(faces.same(w, found) for w in wanted) if found is not None else 0.0
            log(f'photo {name} (try {seed + 1}): face match {score:.3f}')
            tried.append(f'{name}: {score:.2f}')
            if score > best[0]:
                best = (score, candidate, name)
            if score >= GOOD_FACE:
                break
        if best[0] >= SAME_FACE:
            shutil.copyfile(best[1], output)
            return best[2], 'close-ups', round(best[0], 3)
    raise RuntimeError(f'chehra avatar se nahi mila ({", ".join(tried) or "koi engine nahi chala"})')
