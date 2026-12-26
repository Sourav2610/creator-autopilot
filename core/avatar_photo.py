"""AI feed photos of the owner in a new place: the face stays his, only clothes and scene change.

The face comes from the photos he sent to the bot as references. They are only shown to the image model: never posted,
saved in this public repository or printed. (Until 2026-12-27 the stage avatar was the reference: a copy of a copy, which
he did not recognise as himself. Those pictures matched the avatar at 0.67 but his real photos only at 0.50-0.53.)
Every result is checked against his real face (OpenCV SFace); one that does not keep it is never sent for approval.

Engine: FLUX.2 on Cloudflare Workers AI, 10,000 free neurons a day (about five pictures). Gemini's picture API has no
free quota. Pictures are made days ahead (core/post_bank.py) right after the quota refills.
"""
import json
import os
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

SAME_FACE = 0.62  # SFace cosine against his real photos (the pictures he rejected had 0.50-0.53); he approves each himself
GOOD_FACE = 0.70  # good enough to stop trying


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


PICTURES = 4  # reference close-ups given to the model
_own = None


def _fetch(file_id, target, tries=3):
    from core import telegram
    for n in range(tries):
        try:
            return telegram.download(file_id, target)
        except Exception:
            if n == tries - 1:
                raise
            time.sleep(2 * (n + 1))


def choose(photos, same, count=PICTURES):
    """The `count` photos most like all the others: [(face width, feature, picture)] -> the same, best first.
    Side views, caps, turbans and small or dark faces fall out by themselves."""
    large = [p for p in photos if p[0] >= 150]
    if len(large) < 2:
        return large
    likeness = [(sorted(same(p[1], q[1]) for q in large if q is not p)[(len(large) - 1) // 2], n)
                for n, p in enumerate(large)]
    return [large[n] for _, n in sorted(likeness, reverse=True)[:count]]


def closeups(faces):
    """512x512 close-ups of his real face and their face features, from the reference photos he sent to the bot."""
    global _own
    if _own:
        return _own
    import cv2
    from core import worker_api
    photos = []
    with tempfile.TemporaryDirectory() as folder:
        for n, file_id in enumerate((worker_api.memory_get('face_refs') or [])[-40:]):
            try:
                image = cv2.imread(str(_fetch(file_id, Path(folder) / f'{n}.jpg')))
                scale = min(1, 1600 / max(image.shape[:2]))
                image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                x, y, w, h = faces.box(image)
            except Exception:  # not downloaded, not a picture, or no face in it
                continue
            side = int(max(w, h) * 2.0)
            left, top = int(x + w / 2) - side // 2, int(y + h / 2) - int(side * 0.55)
            wide = cv2.copyMakeBorder(image, side, side, side, side, cv2.BORDER_REPLICATE)
            crop = cv2.resize(wide[top + side:top + 2 * side, left + side:left + 2 * side], (512, 512),
                              interpolation=cv2.INTER_AREA)
            feature = faces.feature(crop)
            if feature is not None:
                photos.append((w, feature, cv2.imencode('.jpg', crop, [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes()))
    best = choose(photos, faces.same)
    if len(best) < 3:
        raise Spent('his reference photos could not be read')
    _own = [p[2] for p in best], [p[1] for p in best]
    return _own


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
    prompt = (f'Images 0 to {len(pictures) - 1} are real close-ups of the same man. Make a new candid photo of exactly this '
              'man, so that his family would recognise him at once: copy his face shape, cheeks, jaw, nose, eyes, eyebrows, '
              'moustache, stubble, hairline, hairstyle, skin tone and age from the images; do not beautify him or make his '
              f'face fuller. He is in {place}, wearing {outfit}. {{pose}}Waist-up framing, face clearly '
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
        score = sum(faces.same(w, found) for w in wanted) / len(wanted) if found is not None else 0.0
        log(f'photo {NAME} (try {number + 1}): face match {score:.3f}')
        tried.append(f'{score:.2f}')
        if score > best[0]:
            best = (score, candidate)
        if score >= (SAME_FACE if number else GOOD_FACE):  # a second picture only for a clearly better face
            break
    if best[0] < SAME_FACE:
        raise RuntimeError(f'chehra asli photo se nahi mila ({", ".join(tried)})')
    shutil.copyfile(best[1], output)
    return NAME, 'close-ups', round(best[0], 3)
