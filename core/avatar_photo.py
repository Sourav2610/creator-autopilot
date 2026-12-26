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


# About 1,550 of the 10,000 free neurons a picture. ([dev] costs 4,100 and kept his face less reliably: 0.78, then 0.52.)
NAME, MODEL, TRIES = 'cloudflare flux-2-klein', '@cf/black-forest-labs/flux-2-klein-9b', 3


class Spent(RuntimeError):
    """The day's free quota is used up, or the service is down: no other picture can be made now either."""


def scene(outfit, place, pose, output, day, log=print, width=1024, height=1280):
    """Make the owner's avatar in `place` wearing `outfit`; returns (engine, look name, face score).

    Raises RuntimeError when no engine kept his face (the post is then not sent for approval)."""
    import cv2
    from core import quality
    faces = quality._Faces()
    pictures, wanted = closeups(faces)
    prompt = ('Images 0, 1 and 2 are close-ups of the same man. Make a new candid photo of exactly this man: '
              'identical face, same thick black handlebar moustache, same nose, eyes, eyebrows, jaw, wavy black hair and '
              f'skin tone as in the images. He is in {place}, wearing {outfit}. {{pose}}Waist-up framing, face clearly '
              'visible and looking near the camera. Photorealistic, real skin texture, natural light, 50mm lens, soft '
              'background, no text, no microphone, no neon sign.')
    best, tried = (0.0, None), []
    for number in range(TRIES):
        # The service's filter sometimes flags a harmless everyday scene; the next try then goes without the pose line.
        words = prompt.replace('{pose}', pose.strip() + ' ' if pose and 'flagged' not in tried else '')
        try:
            data = _cloudflare(MODEL, pictures, words, int(day) * 7 + number, width, height)
        except Exception as error:
            log(f'photo {NAME} failed: {str(error)[:200]}')
            if 'flagged' not in str(error):
                if best[0] < SAME_FACE:
                    raise Spent(f'{NAME}: {str(error)[:160]}') from None
                break
            tried.append('flagged')
            continue
        candidate = Path(output).with_name(f'candidate_{number}.jpg')
        candidate.write_bytes(data)
        found = faces.feature(cv2.imread(str(candidate)))
        score = max(faces.same(w, found) for w in wanted) if found is not None else 0.0
        log(f'photo {NAME} (try {number + 1}): face match {score:.3f}')
        tried.append(f'{score:.2f}')
        if score > best[0]:
            best = (score, candidate)
        if score >= (SAME_FACE if number else GOOD_FACE):  # a second picture only for a clearly better face
            break
    if best[0] < SAME_FACE:
        raise RuntimeError(f'chehra avatar se nahi mila ({", ".join(tried)})')
    shutil.copyfile(best[1], output)
    return NAME, 'close-ups', round(best[0], 3)
