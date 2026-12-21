"""Test: what the owner's NVIDIA API key can do for us. Lists the text models it opens, then asks FLUX.1 Kontext [dev]
to put the avatar (assets/looks/look_04.jpg) into a new place and checks the face like a feed photo. Nothing is
published. Run by .github/workflows/nvidia-test.yml.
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
OUT = Path(os.environ.get('OUT', 'nvidia-test'))
KEY = os.environ.get('NVIDIA_API_KEY', '').strip()
PROMPT = ('Photo of this exact same man (keep his face, moustache, hairstyle, skin tone and build exactly as in the '
          'reference). He is now in a cosy old bookshop with wooden shelves, wearing a cream linen shirt, reading a book '
          'with a soft smile. Remove the stage, microphone and neon sign completely. Candid Instagram photo, natural light, '
          'photorealistic, no text.')


def call(url, body=None):
    request = Request(url, data=json.dumps(body).encode() if body is not None else None,
                      method='POST' if body is not None else 'GET',
                      headers={'Authorization': f'Bearer {KEY}', 'Accept': 'application/json',
                               'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=300) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, error.read(1500).decode('utf-8', 'replace')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if not KEY:
        print('NVIDIA_API_KEY is not set')
        return 1
    status, models = call('https://integrate.api.nvidia.com/v1/models')
    names = [m['id'] for m in models.get('data', [])] if isinstance(models, dict) else []
    print('text models:', status, len(names), [n for n in names if any(w in n for w in ('llama-3.3', 'deepseek', 'qwen3', 'gemma', 'kimi', 'mistral-large'))][:25])
    status, reply = call('https://integrate.api.nvidia.com/v1/chat/completions',
                         {'model': 'meta/llama-3.3-70b-instruct', 'max_tokens': 60,
                          'messages': [{'role': 'user', 'content': 'Ek line mein Hindi mein batao: chai kyun achhi lagti hai?'}]})
    print('chat:', status, reply['choices'][0]['message']['content'] if status == 200 else str(reply)[:400])
    look = ROOT / 'assets' / 'looks' / 'look_04.jpg'
    image = 'data:image/jpeg;base64,' + base64.b64encode(look.read_bytes()).decode()
    for name, value in (('our photo', image), ('sample 0', 'data:image/png;example_id,0')):
        status, reply = call('https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-kontext-dev',
                             {'prompt': PROMPT, 'image': value, 'aspect_ratio': '3:4', 'steps': 28, 'cfg_scale': 3.5, 'seed': 11})
        art = (reply.get('artifacts') or [{}])[0] if isinstance(reply, dict) else {}
        print(f'kontext with {name}:', status, art.get('finishReason') if art else str(reply)[:600])
        if art.get('base64') and name == 'our photo':
            out = OUT / 'kontext_nvidia.jpg'
            out.write_bytes(base64.b64decode(art['base64']))
            import cv2
            from core import quality
            faces = quality._Faces()
            a, b = faces.feature(cv2.imread(str(look))), faces.feature(cv2.imread(str(out)))
            print('face match:', round(faces.same(a, b), 3) if b is not None else 'no face found')
    return 0


if __name__ == '__main__':
    sys.exit(main())
