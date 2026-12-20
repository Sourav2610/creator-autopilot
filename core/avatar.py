"""The owner's own illustrated avatar (Ghibli-like hand-painted style), made once from his photos.

- reference(): the avatar sheet. Made the first time from his best photos with Gemini image editing, sent to
  his Telegram, and its Telegram file id kept in Worker memory ('avatar_ref') so every reel shows the same "him".
- scene(): one vertical picture of that same character inside the scene a shayari needs.
Plain snapshots of the owner are never used as a reel background; if the avatar cannot be drawn, the caller
falls back to a cinematic scene without people.
"""
import base64
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

from core import host, telegram, worker_api

STYLE = ('hand-painted anime film style inspired by Studio Ghibli: soft watercolour textures, warm cinematic light, '
         'gentle film grain, rich atmospheric colour, detailed painted background')
MODEL = 'gemini-2.5-flash-image'


def _draw(images, prompt, aspect='9:16'):
    """Image bytes: Gemini first; when its free quota is spent, FLUX.1 Kontext on a free Hugging Face GPU."""
    try:
        return _gemini(images, prompt, aspect)
    except Exception as error:
        print(f'Gemini image failed ({str(error)[:80]}), trying FLUX Kontext', flush=True)
    return _kontext(images[0], prompt)


def _kontext(image, prompt):
    from gradio_client import Client, handle_file
    try:
        client = Client('black-forest-labs/FLUX.1-Kontext-Dev', token=os.environ.get('HF_TOKEN') or None)
    except TypeError:  # older gradio_client names it hf_token
        client = Client('black-forest-labs/FLUX.1-Kontext-Dev', hf_token=os.environ.get('HF_TOKEN') or None)
    result = client.predict(handle_file(str(image)), prompt, 0, True, 2.5, 28, api_name='/infer')
    first = result[0] if isinstance(result, (list, tuple)) else result
    path = first.get('path') if isinstance(first, dict) else first
    return Path(path).read_bytes()


def _gemini(images, prompt, aspect):
    key = os.environ.get('GEMINI_API_KEY', '').strip()
    if not key:
        raise RuntimeError('no Gemini key')
    parts = [{'inlineData': {'mimeType': 'image/jpeg', 'data': base64.b64encode(Path(p).read_bytes()).decode()}}
             for p in images] + [{'text': prompt}]
    body = {'contents': [{'parts': parts}],
            'generationConfig': {'responseModalities': ['IMAGE'], 'imageConfig': {'aspectRatio': aspect}}}
    request = Request(f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent',
                      data=json.dumps(body).encode(), method='POST',
                      headers={'x-goog-api-key': key, 'Content-Type': 'application/json'})
    with urlopen(request, timeout=180) as response:
        reply = json.load(response)
    for part in ((reply.get('candidates') or [{}])[0].get('content') or {}).get('parts') or []:
        if part.get('inlineData', {}).get('data'):
            return base64.b64decode(part['inlineData']['data'])
    raise RuntimeError('Gemini drew no image')


def _crops(folder, log, count=3):
    """Tight crops of the owner's best photos (one face, large, sharp), so the model studies his face, not the party."""
    import cv2
    out = []
    for n, (path, box) in enumerate(host.host_photos(folder / 'faces', limit=count, log=log)):
        target = folder / f'face_ref{n}.jpg'
        cv2.imwrite(str(target), cv2.cvtColor(host.portrait(path, box, vertical=True), cv2.COLOR_RGB2BGR))
        out.append(target)
    return out


def reference(folder, log=print, fresh=False):
    """Path of the avatar sheet, or None when there are no photos or no drawing model."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / 'avatar_ref.jpg'
    if not fresh:
        try:
            file_id = worker_api.memory_get('avatar_ref')
            if file_id:
                telegram.download(file_id, target)
                return target
        except Exception as error:
            log(f'saved avatar unavailable: {str(error)[:80]}')
    photos = _crops(folder, log)
    if not photos:
        return None
    target.write_bytes(_draw(photos, (
        'These photos are all the same man. Draw him as ONE character in a ' + STYLE + '. Keep his identity exactly: '
        'face shape, eyes, nose, moustache, hairstyle, skin tone and build, so anyone who knows him recognises him. '
        'Half-body portrait, facing the camera with a calm, thoughtful expression, simple plain clothes, '
        'plain softly lit background. No text, no logo, no watermark, no other people.')))
    sent = telegram.photo(target, 'Aapka avatar (AI se bana). Ab har reel mein yahi "aap" dikhoge.\n'
                                  'Pasand na aaye to bolna, naya banega.')
    worker_api.memory_put('avatar_ref', sent['photo'][-1]['file_id'], days=365)
    log('Avatar made from the owner\'s photos and saved')
    return target


def scene(visual, mood, target, folder, log=print):
    """Draw the owner's avatar inside the shayari's scene. True when done."""
    ref = reference(folder, log)
    if not ref:
        return False
    Path(target).write_bytes(_draw([ref], (
        'The man in this picture is the main character. Keep his face, moustache, hair and skin tone exactly the same. '
        f'Show him in this scene: {visual}. Mood: {mood}. Vertical film frame, {STYLE}; emotional, cinematic '
        'composition with depth, he is in the upper half of the frame and the lower third is calm and darker so '
        'poem lines can be read over it. No text, no letters, no logo, no watermark.')))
    log('Background: the owner\'s avatar in the scene')
    return True
