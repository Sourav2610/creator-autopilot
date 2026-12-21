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
_OLD_PROMPT = ('Photo of this exact same man (keep his face, moustache, hairstyle, skin tone and build exactly as in the '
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
            status, rid, raw = response.status, response.headers.get('NVCF-REQID'), response.read()
        # A long job answers 202 with a request id: ask again until it is done (up to 20 minutes).
        import time
        for _ in range(240):
            if status != 202 or not rid:
                break
            time.sleep(5)
            poll = Request(f'https://api.nvcf.nvidia.com/v2/nvcf/pexec/status/{rid}',
                           headers={'Authorization': f'Bearer {KEY}', 'Accept': 'application/json'})
            with urlopen(poll, timeout=300) as response:
                status, raw = response.status, response.read()
        return status, (json.loads(raw) if raw.strip() else {})
    except HTTPError as error:
        return error.code, error.read(1500).decode('utf-8', 'replace')


def face_in_video(video, look):
    import cv2
    from core import quality
    faces = quality._Faces()
    wanted = faces.feature(cv2.imread(str(look)))
    capture, scores, n = cv2.VideoCapture(str(video)), [], 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        if n % 12 == 0:
            found = faces.feature(frame)
            scores.append(round(faces.same(wanted, found), 3) if found is not None else None)
        n += 1
    return n, scores


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if not KEY:
        print('NVIDIA_API_KEY is not set')
        return 1
    look = ROOT / 'assets' / 'stage_master.jpg'
    image = 'data:image/jpeg;base64,' + base64.b64encode(look.read_bytes()).decode()
    # 1. TRELLIS: photo -> 3D model (docs say only its sample pictures are accepted; our photo is tried first)
    for name, value in (('our photo', image), ('sample 0', 'data:image/png;example_id,0')):
        status, reply = call('https://ai.api.nvidia.com/v1/genai/microsoft/trellis',
                             {'mode': 'image', 'image': value, 'output_format': 'glb', 'seed': 11})
        art = (reply.get('artifacts') or [{}])[0] if isinstance(reply, dict) else {}
        print(f'trellis with {name}:', status, art.get('finishReason') if art else str(reply)[:500])
        if art.get('base64'):
            (OUT / f"trellis_{name.replace(' ', '_')}.glb").write_bytes(base64.b64decode(art['base64']))
    # 2. Cosmos3 Nano: our stage avatar photo -> a moving clip
    prompt = ('The man sitting on the stool recites poetry into the vintage microphone with feeling, natural hand '
              'gestures, head and shoulders move naturally, warm stage lights, steady camera, realistic.')
    for resolution in ('480_9_16', '480'):
        status, reply = call('https://ai.api.nvidia.com/v1/cosmos/nvidia/cosmos3-nano',
                             {'model_mode': 'image2video', 'input_reference': image, 'prompt': prompt,
                              'resolution': resolution, 'num_frames': 121, 'fps': 24})
        print(f'cosmos image2video {resolution}:', status, sorted(reply) if isinstance(reply, dict) else str(reply)[:600])
        if isinstance(reply, dict) and reply.get('b64_video'):
            video = OUT / 'cosmos_stage.mp4'
            video.write_bytes(base64.b64decode(reply['b64_video']))
            frames, scores = face_in_video(video, look)
            print('cosmos frames', frames, 'face match every 12 frames:', scores)
            break
    return 0


if __name__ == '__main__':
    sys.exit(main())
