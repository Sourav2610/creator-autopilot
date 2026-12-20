"""Feed photos of the owner's own AI avatar in a new place: the face stays his, only clothes and scene change.

The stage looks (assets/looks/look_*.jpg) are the approved avatar of Sourav; his real photos are never used.
An image model that edits from a reference picture puts that same man into the day's scene. Every result is
checked against the reference face (OpenCV SFace, the same check the reels pass); only a picture that keeps
his face is returned, otherwise the next engine or seed is tried.

Engines, in order (all free): Cloudflare Workers AI FLUX.2 [dev] and FLUX.2 [klein] (reference images, free
daily neurons), Gemini image, then FLUX.1 Kontext on a free Hugging Face GPU (daily ZeroGPU quota).
Pictures are made days ahead (core/post_bank.py) right after the free quotas refill.
"""
import json
import os
import shutil
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

LOOKS = Path(__file__).resolve().parent.parent / 'assets' / 'looks'
SAME_FACE = 0.72  # SFace cosine; the reel gate uses the same limit


def _multipart(fields, files):
    boundary = uuid.uuid4().hex
    body = b''
    for name, value in fields.items():
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n').encode()
    for name, (filename, data) in files.items():
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
                 'Content-Type: image/jpeg\r\n\r\n').encode() + data + b'\r\n'
    return body + f'--{boundary}--\r\n'.encode(), f'multipart/form-data; boundary={boundary}'


def _cloudflare(model, reference, prompt, seed, width, height):
    import base64
    account = os.environ.get('CLOUDFLARE_ACCOUNT_ID', '').strip()
    token = os.environ.get('CLOUDFLARE_AI_TOKEN', '').strip()
    if not account or not token:
        raise RuntimeError('no Cloudflare AI credentials')
    body, kind = _multipart({'prompt': prompt[:2000], 'width': width, 'height': height, 'seed': seed},
                            {'input_image_0': ('reference.jpg', Path(reference).read_bytes())})
    request = Request(f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}', data=body,
                      method='POST', headers={'Authorization': f'Bearer {token}', 'Content-Type': kind})
    try:
        with urlopen(request, timeout=180) as response:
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


def _kontext(reference, prompt, seed, width, height):
    from gradio_client import Client, handle_file
    token = os.environ.get('HF_TOKEN') or None
    try:
        client = Client('black-forest-labs/FLUX.1-Kontext-Dev', token=token, verbose=False)
    except TypeError:
        client = Client('black-forest-labs/FLUX.1-Kontext-Dev', hf_token=token, verbose=False)
    result = client.predict(handle_file(str(reference)), prompt, seed, False, 2.5, 28, api_name='/infer')
    first = result[0] if isinstance(result, (list, tuple)) else result
    path = first.get('path') if isinstance(first, dict) else first
    return Path(path).read_bytes()


def _gemini(reference, prompt, seed, width, height):
    import base64
    key = os.environ.get('GEMINI_API_KEY', '').strip()
    if not key:
        raise RuntimeError('no Gemini key')
    body = {'contents': [{'parts': [
        {'inlineData': {'mimeType': 'image/jpeg', 'data': base64.b64encode(Path(reference).read_bytes()).decode()}},
        {'text': prompt + ' Vertical 4:5 portrait photo.'}]}],
        'generationConfig': {'responseModalities': ['TEXT', 'IMAGE']}}
    request = Request('https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-image:generateContent',
                      data=json.dumps(body).encode(), method='POST',
                      headers={'x-goog-api-key': key, 'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=180) as response:
            reply = json.load(response)
    except HTTPError as error:
        raise RuntimeError(f'HTTP {error.code}: {error.read(300).decode("utf-8", "replace")}') from None
    for part in ((reply.get('candidates') or [{}])[0].get('content') or {}).get('parts') or []:
        if part.get('inlineData', {}).get('data'):
            return base64.b64decode(part['inlineData']['data'])
    raise RuntimeError('Gemini returned no image')


ENGINES = [
    ('cloudflare flux-2-dev', lambda *a: _cloudflare('@cf/black-forest-labs/flux-2-dev', *a), (11, 29)),
    ('cloudflare flux-2-klein', lambda *a: _cloudflare('@cf/black-forest-labs/flux-2-klein-9b', *a), (11, 29)),
    ('gemini image', _gemini, (11,)),
    ('hf kontext', _kontext, (11,)),
]


def references():
    return sorted(LOOKS.glob('look_*.jpg'))


def scene(outfit, place, pose, output, day, log=print, width=1080, height=1344):
    """Make the owner's avatar in `place` wearing `outfit`; returns (engine, look name, face score).

    Raises RuntimeError when no engine kept his face (the post is then not sent for approval)."""
    import cv2
    from core import quality
    looks = references()
    if not looks:
        raise RuntimeError('no avatar looks in assets/looks')
    reference = looks[int(day) % len(looks)]
    faces = quality._Faces()
    wanted = faces.feature(cv2.imread(str(reference)))
    prompt = (f'Photo of this exact same man (keep his face, moustache, hairstyle, skin tone and build exactly as in '
              f'the reference). He is now in {place}, wearing {outfit}. {pose} Remove the stage, microphone and neon '
              'sign completely. Candid Instagram photo, natural light, photorealistic, 50mm lens, sharp focus on '
              'his face, no text, no watermark. Everyday clothes only, no wedding or festive wear. If a car or bike '
              'is visible its number plate is hidden or out of frame.')
    best = (0.0, None, None)
    tried = []
    for name, engine, seeds in ENGINES:
        for seed in seeds:
            try:
                data = engine(reference, prompt, seed, width, height)
            except Exception as error:
                log(f'photo {name} (seed {seed}) failed: {str(error)[:200]}')
                tried.append(f'{name}: error')
                break  # this engine is down or out of quota today: next engine
            candidate = Path(output).with_name(f'candidate_{len(tried)}.jpg')
            candidate.write_bytes(data)
            found = faces.feature(cv2.imread(str(candidate)))
            score = faces.same(wanted, found) if found is not None and wanted is not None else 0.0
            log(f'photo {name} (seed {seed}, {reference.name}): face match {score:.3f}')
            tried.append(f'{name}: {score:.2f}')
            if score > best[0]:
                best = (score, candidate, name)
            if score >= SAME_FACE:
                shutil.copyfile(candidate, output)
                return name, reference.name, round(score, 3)
    raise RuntimeError(f'chehra avatar se nahi mila ({", ".join(tried) or "koi engine nahi chala"})')
