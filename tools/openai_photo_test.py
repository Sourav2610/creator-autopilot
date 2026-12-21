"""Test: ONE feed photo of the avatar with OpenAI gpt-image-2 (image edit with the look as reference), then the
same face check as feed photos (SFace >= 0.72). Paid per call: the personal key is tried first, and the other
keys only if it has no credit; at most one picture is made. Nothing is published. Run by openai-photo-test.yml.
"""
import base64
import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.avatar_photo import SAME_FACE, _multipart  # noqa: E402

OUT = Path(os.environ.get('OUT', 'openai-photo-test'))
LOOK = ROOT / 'assets' / 'looks' / 'look_04.jpg'
PROMPT = ('Photo of this exact same man (keep his face, moustache, hairstyle, skin tone and build exactly as in the '
          'reference). He is now in a cosy old bookshop with wooden shelves, wearing a cream linen shirt, reading a '
          'book with a soft smile. Remove the stage, microphone and neon sign completely. Candid Instagram photo, '
          'natural light, photorealistic, 50mm lens, sharp focus on his face, no text, no watermark.')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    body, kind = _multipart({'model': 'gpt-image-2', 'prompt': PROMPT, 'size': '1024x1536', 'quality': 'medium', 'n': '1'},
                            {'image[]': ('look.jpg', LOOK.read_bytes())})
    for name in ('OPEN_AI_PERSONAL', 'OPEN_AI2', 'OPEN_AI'):
        key = os.environ.get(name, '').strip()
        if not key:
            continue
        request = Request('https://api.openai.com/v1/images/edits', data=body, method='POST',
                          headers={'Authorization': f'Bearer {key}', 'Content-Type': kind})
        try:
            with urlopen(request, timeout=600) as response:
                reply = json.load(response)
        except HTTPError as error:
            detail = error.read(800).decode('utf-8', 'replace')
            print(f'{name}:', error.code, detail)
            if error.code == 429 or 'billing' in detail or 'quota' in detail:
                continue  # no credit on this key: try the next one
            return 1
        data = reply['data'][0]
        photo = OUT / 'openai_photo.jpg'
        photo.write_bytes(base64.b64decode(data['b64_json']))
        print(f'{name}: made a picture; usage', reply.get('usage'))
        import cv2
        from core import quality
        faces = quality._Faces()
        a, b = faces.feature(cv2.imread(str(LOOK))), faces.feature(cv2.imread(str(photo)))
        score = round(faces.same(a, b), 3) if b is not None else None
        print('face match:', score, 'PASS' if score and score >= SAME_FACE else 'below the 0.72 gate')
        return 0
    print('no OpenAI key had credit')
    return 1


if __name__ == '__main__':
    sys.exit(main())
