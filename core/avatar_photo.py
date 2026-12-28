"""AI feed photos of the owner in a new place: the face stays his, only clothes and scene change.

The face comes from the photos he sent to the bot as references. They are only shown to the image model: never posted,
saved in this public repository or printed. (Until 2026-12-27 the stage avatar was the reference: a copy of a copy, which
he did not recognise as himself. Those pictures matched the avatar at 0.67 but his real photos only at 0.50-0.53.)
Every result is checked against his real face (OpenCV SFace); one that does not keep it is never sent for approval.

Engine: FLUX.2 klein-4b on Cloudflare Workers AI, 10,000 free neurons a day (about 65 pictures). Gemini's picture API has no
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


# Cost of one 1024x1280 picture with four close-ups, in the 10,000 free neurons a day (Cloudflare price page, 2026-12):
# klein-4b about 152, klein-9b about 1,591, dev about 4,100. Until 2026-12-29 klein-9b was used, so a post and a story with
# their second tries emptied the day. klein-4b allows many tries of a scene, and the best face is kept.
NAME, MODEL, TRIES, COST = 'cloudflare flux-2-klein-4b', '@cf/black-forest-labs/flux-2-klein-4b', 10, 152
DAILY = 10_000
_spent = 0


def spent():
    """Neurons this run has used, by the published prices."""
    return _spent


class Spent(RuntimeError):
    """The day's free quota is used up, or the service is down: no other picture can be made now either."""


def _ask(pictures, words, seed, width, height):
    global _spent
    data = _cloudflare(MODEL, pictures, words, seed, width, height)
    _spent += round(104.2 * max(1, width * height / 1048576) + 21.48 * 0.25 * len(pictures))
    return data


FACE = ('Image 0 is a photo. Images 1 to {last} are real close-ups of the same man as in it. Return image 0 again with nothing '
        'changed: same crop, head position, head angle, expression, gaze, light, hair, clothes and background. Only correct the '
        'details of his face so that it is exactly the man of the close-ups: his own nose, eyes, eyebrows, jaw, cheeks, '
        'moustache, stubble and skin. Photorealistic, sharp, no text.')


def refine(picture, faces, closeup_pictures, wanted, seed, log=print):
    """A second look at the face only: small faces lose his features in a wide scene. The square around the head is
    redrawn from the close-ups and blended back, and kept only when it is more like him. Returns (image, score)."""
    import cv2
    import numpy as np

    def score(image):
        found = faces.feature(image)
        return sum(faces.same(w, found) for w in wanted) / len(wanted) if found is not None else 0.0
    before, box = score(picture), faces.box(picture)
    if box is None:
        return picture, before
    x, y, w, h = box
    height, width = picture.shape[:2]
    side = int(min(max(w, h) * 2.4, height, width))
    left = int(min(max(0, x + w / 2 - side / 2), width - side))
    top = int(min(max(0, y + h / 2 - side * 0.52), height - side))
    crop = cv2.resize(picture[top:top + side, left:left + side], (1024, 1024), interpolation=cv2.INTER_CUBIC)
    data = _ask([cv2.imencode('.jpg', cv2.resize(crop, (512, 512), interpolation=cv2.INTER_AREA))[1].tobytes(), *closeup_pictures[:3]],  # the service takes four pictures
                FACE.format(last=min(3, len(closeup_pictures))), seed, 1024, 1024)
    new = cv2.imdecode(np.frombuffer(data, np.uint8), 1)
    moved = faces.box(new) if new is not None else None
    if moved is None:
        return picture, before
    # The redrawn head must sit where it was, or the blend would show.
    here = ((x - left + w / 2) / side, (y - top + h / 2) / side, h / side)
    there = ((moved[0] + moved[2] / 2) / 1024, (moved[1] + moved[3] / 2) / 1024, moved[3] / 1024)
    if max(abs(a - b) for a, b in zip(here, there)) > 0.05:
        log('photo face pass: the head moved, not used')
        return picture, before
    mask = np.zeros((side, side), np.float32)
    cv2.ellipse(mask, (int(here[0] * side), int(here[1] * side)), (int(w * 0.72), int(h * 0.78)), 0, 0, 360, 1.0, -1)
    mask = cv2.GaussianBlur(mask, (0, 0), max(1.0, w * 0.09))[..., None]
    patch, base = cv2.resize(new, (side, side), interpolation=cv2.INTER_AREA).astype(np.float32), \
        picture[top:top + side, left:left + side].astype(np.float32)
    ring = (mask[..., 0] > 0.05) & (mask[..., 0] < 0.6)
    patch = np.clip(patch + (base[ring].mean(axis=0) - patch[ring].mean(axis=0)), 0, 255)  # same light at the seam
    result = picture.copy()
    result[top:top + side, left:left + side] = (patch * mask + base * (1 - mask)).astype(np.uint8)
    after = score(result)
    log(f'photo face pass: {before:.3f} -> {after:.3f}')
    return (result, after) if after > before else (picture, before)


def scene(outfit, place, pose, output, day, log=print, width=1024, height=1280, frame='', tries=TRIES):
    """A new photo of the owner in `place` wearing `outfit`, doing `pose`; returns (engine, look name, face score).

    Raises RuntimeError when no try kept his face (the post is then not sent for approval)."""
    import cv2
    from core import quality
    faces = quality._Faces()
    pictures, wanted = closeups(faces)
    # Owner, 2026-12-29: never "standing and getting his picture clicked". He is busy with something, as in his own feed.
    prompt = (f'Images 0 to {len(pictures) - 1} are real close-ups of the same man. Make a new unposed photo of exactly this '
              'man, taken by a friend while he is busy, so that his family would recognise him at once: copy his face shape, '
              'cheeks, jaw, nose, eyes, eyebrows, moustache, stubble, hairline, hairstyle, skin tone and age from the images; '
              f'do not beautify him or make his face fuller. {{pose}}Place: {place}. He wears {outfit}. {frame} '
              'He is not posing and not looking into the camera, but his face is turned mostly toward us, both eyes visible, clearly '
              'lit. Any smile is soft with the mouth closed or barely open. '
              'Natural hands with five fingers. Photorealistic, real skin texture, natural light, 35mm documentary photo, '
              'no text, no logo, no watermark, no readable number plate.')
    best, tried = (0.0, None), []
    for number in range(tries):
        # The service's filter sometimes flags a harmless everyday scene; the next try then goes without the pose line.
        words = prompt.replace('{pose}', pose.strip() + ' ' if pose and 'flagged' not in tried[-1:] else '')
        try:
            data = _ask(pictures, words, int(day) * 100 + number, width, height)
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
        if score >= GOOD_FACE:
            break
    if best[1] is None:
        raise RuntimeError(f'chehra asli photo se nahi mila ({", ".join(tried)})')
    final = best[0]
    try:
        image = cv2.imread(str(best[1]))
        for turn in range(2 if tries > 2 else 1):
            image, final = refine(image, faces, pictures, wanted, int(day) * 100 + 50 + turn, log)
        if final > best[0]:
            cv2.imwrite(str(best[1]), image, [cv2.IMWRITE_JPEG_QUALITY, 96])
    except Exception as error:  # the picture is already good enough without it
        log(f'photo face pass skipped: {str(error)[:160]}')
    if final < SAME_FACE:
        raise RuntimeError(f'chehra asli photo se nahi mila ({", ".join(tried)})')
    shutil.copyfile(best[1], output)
    return NAME, 'close-ups', round(final, 3)
