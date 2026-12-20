"""Test: can Kaggle's free T4 turn scene pictures into moving film clips, and how long does each clip take?

Inside the Kaggle job: a realistic picture model draws three period-drama scenes (same woman in each), then a free
image-to-video model (LTX-Video) makes a ~4 s moving clip from each. Output: the pictures, the clips, timings.json.
Run by .github/workflows/video-test.yml; nothing here is published anywhere.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import kaggle  # noqa: E402

WOMAN = ('a 28 year old Indian village woman, oval face, long black hair in a single braid, small red bindi, '
         'mustard yellow cotton saree with a maroon border')
SCENES = [
    {'still': f'{WOMAN}, walking slowly across a mud courtyard of a 1980s north Indian village house, clothes drying '
              'on a line, clay pots, soft afternoon light, cinematic film still, period drama, 35mm, natural colours',
     'move': 'The woman walks slowly forward across the courtyard, her saree moves gently, the camera tracks with her, '
             'leaves sway in a light breeze, realistic motion'},
    {'still': f'{WOMAN}, sitting on a woven charpai cot in a village courtyard, talking with an older woman in a grey '
              'saree, warm daylight, cinematic film still, period drama, 35mm, natural colours',
     'move': 'The two women talk, the young woman turns her head and gestures softly with her hands, slow push in, '
             'realistic natural motion'},
    {'still': f'{WOMAN}, standing at a doorway at dusk holding a brass kerosene lantern, looking into the distance, '
              'blue evening sky, cinematic film still, period drama, 35mm',
     'move': 'The lantern flame flickers, the woman slowly turns her head toward the camera, her braid moves, '
             'gentle slow camera drift, realistic'},
]

SCRIPT = r'''
import json, os, subprocess, sys, time, gc
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '-U', 'diffusers', 'transformers', 'accelerate',
                'sentencepiece', 'imageio', 'imageio-ffmpeg'], check=True)
import torch
from diffusers import StableDiffusionXLPipeline
from diffusers.utils import export_to_video
import glob
SCENES = json.loads(open(glob.glob('/kaggle/input/**/scenes.json', recursive=True)[0]).read())
out = '/kaggle/working'
times = {'gpu': torch.cuda.get_device_name(0)}
t = time.time()
pipe = StableDiffusionXLPipeline.from_pretrained('SG161222/RealVisXL_V4.0', torch_dtype=torch.float16).to('cuda')
times['picture_model_load'] = round(time.time() - t)
gen = torch.Generator('cuda').manual_seed(7)
stills = []
for i, s in enumerate(SCENES):
    t = time.time()
    img = pipe(s['still'], negative_prompt='text, watermark, deformed hands, extra fingers, cartoon, blurry',
               width=1216, height=704, num_inference_steps=30, guidance_scale=5.0, generator=gen).images[0]
    img.save(f'{out}/still{i}.jpg', quality=95)
    stills.append(img)
    times[f'still{i}'] = round(time.time() - t)
    print('still', i, times[f'still{i}'], flush=True)
del pipe; gc.collect(); torch.cuda.empty_cache()

# Each clip in its own process: the picture model's memory is surely gone and a failed clip cannot poison the next.
VID = r"""
import json, sys, time, torch
from PIL import Image
from diffusers import LTXImageToVideoPipeline
from diffusers.utils import export_to_video
i, still, prompt, w, h, n, mode = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6]), sys.argv[7]
t = time.time()
video = LTXImageToVideoPipeline.from_pretrained('Lightricks/LTX-Video-0.9.5', torch_dtype=torch.bfloat16)
video.enable_sequential_cpu_offload() if mode == 'seq' else video.enable_model_cpu_offload()
video.vae.enable_tiling()
load = time.time() - t
t = time.time()
frames = video(image=Image.open(still).convert('RGB').resize((w, h)), prompt=prompt,
               negative_prompt='worst quality, inconsistent motion, blurry, jittery, distorted, deformed face',
               width=w, height=h, num_frames=n, num_inference_steps=30, guidance_scale=3.0,
               generator=torch.Generator('cpu').manual_seed(11)).frames[0]
export_to_video(frames, f'/kaggle/working/clip{i}.mp4', fps=24)
print('DONE', round(load), round(time.time() - t), flush=True)
"""
open('/kaggle/working/vid.py', 'w').write(VID)
for i, s in enumerate(SCENES):
    for mode in ('model', 'seq'):
        t = time.time()
        r = subprocess.run([sys.executable, '/kaggle/working/vid.py', str(i), f'{out}/still{i}.jpg',
                            s['move'] + ', ' + s['still'], '704', '416', '81', mode], capture_output=True, text=True)
        done = [l for l in r.stdout.splitlines() if l.startswith('DONE')]
        times[f'clip{i}'] = {'mode': mode, 'seconds': round(time.time() - t), 'load_render': done[0] if done else None,
                             'error': None if done else (r.stdout + r.stderr)[-600:]}
        print('clip', i, times[f'clip{i}'], flush=True)
        json.dump(times, open(f'{out}/timings.json', 'w'), indent=1)
        if done:
            break
json.dump(times, open(f'{out}/timings.json', 'w'), indent=1)
'''


def main():
    folder = Path(os.environ.get('OUT', 'video-test'))
    folder.mkdir(parents=True, exist_ok=True)
    scenes = folder / 'scenes.json'
    scenes.write_text(json.dumps(SCENES, ensure_ascii=False), encoding='utf-8')
    result = kaggle.run('video-test', [scenes], SCRIPT, folder, wait=4 * 3600)
    print('Result folder:', result)
    if result:
        print((Path(result) / 'timings.json').read_text() if (Path(result) / 'timings.json').exists() else 'no timings')
    return 0 if result else 1


if __name__ == '__main__':
    sys.exit(main())
