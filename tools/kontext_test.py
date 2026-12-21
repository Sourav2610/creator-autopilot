"""Test: FLUX.1 Kontext [dev] on Kaggle's free T4, so feed photos no longer wait on the Hugging Face ZeroGPU quota.

The avatar looks (assets/looks) go up with three day-scenes; Kaggle puts the same man into each scene with a 4-bit
GGUF Kontext transformer (QuantStack, not gated) and the FLUX.1 [schnell] text encoders and VAE (Apache-2.0).
Output: kontext_<n>.jpg and timings.json. Face match is checked afterwards with core.quality. Nothing is published.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import kaggle  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
JOBS = [
    ('look_01.jpg', 'a quiet mountain road at sunrise, pine trees, mist', 'a grey hoodie with dark jeans',
     'He stands by the roadside with hands in his pockets, looking slightly away from the camera.'),
    ('look_04.jpg', 'a cosy old bookshop with wooden shelves', 'a cream linen shirt',
     'He reads a book while leaning on a shelf, a soft smile.'),
    ('look_11.jpg', 'a riverside ghat in the evening with diyas floating on the water', 'a white kurta',
     'He sits on the steps, folding his hands, calm expression.'),
]
PROMPT = ('Photo of this exact same man (keep his face, moustache, hairstyle, skin tone and build exactly as in the '
          'reference). He is now in {place}, wearing {outfit}. {pose} Remove the stage, microphone and neon sign '
          'completely. Candid Instagram photo, natural light, photorealistic, 50mm lens, sharp focus on his face, no '
          'text, no watermark.')

SCRIPT = r'''
import glob, json, os, subprocess, sys, time
t0 = time.time()
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '-U', 'diffusers', 'transformers', 'accelerate',
                'sentencepiece', 'gguf', 'protobuf'], check=True)
import torch
from huggingface_hub import hf_hub_download, snapshot_download
from diffusers import FluxKontextPipeline, FluxTransformer2DModel, GGUFQuantizationConfig, FlowMatchEulerDiscreteScheduler
from transformers import T5EncoderModel
from PIL import Image
times = {'install': round(time.time() - t0)}
jobs = json.load(open(glob.glob('/kaggle/input/**/jobs.json', recursive=True)[0]))
inp = os.path.dirname(glob.glob('/kaggle/input/**/jobs.json', recursive=True)[0])
t = time.time()
S = snapshot_download('black-forest-labs/FLUX.1-schnell', allow_patterns=['*.json', '*.txt', 'tokenizer*/*', 'text_encoder/*',
                      'text_encoder_2/*', 'vae/*', 'scheduler/*'], local_dir='/kaggle/tmp/schnell')
from huggingface_hub import HfApi
name = [f for f in HfApi().list_repo_files('QuantStack/FLUX.1-Kontext-dev-GGUF') if f.endswith('Q4_K_S.gguf')][0]
print('gguf', name, flush=True)
gguf = hf_hub_download('QuantStack/FLUX.1-Kontext-dev-GGUF', name, local_dir='/kaggle/tmp/gguf')
times['download'] = round(time.time() - t)
# Transformer config: the schnell one with the guidance input that dev/Kontext has.
cfg = json.load(open(f'{S}/transformer/config.json')) if os.path.exists(f'{S}/transformer/config.json') else None
if cfg is None:
    cfg = json.load(open(hf_hub_download('black-forest-labs/FLUX.1-schnell', 'transformer/config.json', local_dir='/kaggle/tmp/schnell')))
cfg['guidance_embeds'] = True
os.makedirs('/kaggle/tmp/tcfg/transformer', exist_ok=True)
json.dump(cfg, open('/kaggle/tmp/tcfg/transformer/config.json', 'w'))
t = time.time()
transformer = FluxTransformer2DModel.from_single_file(gguf, quantization_config=GGUFQuantizationConfig(compute_dtype=torch.float16),
                                                      torch_dtype=torch.float16, config='/kaggle/tmp/tcfg', subfolder='transformer')
te2 = T5EncoderModel.from_pretrained(S, subfolder='text_encoder_2', torch_dtype=torch.bfloat16)  # T5 overflows in fp16
sched = FlowMatchEulerDiscreteScheduler(shift=3.0, use_dynamic_shifting=True, base_shift=0.5, max_shift=1.15,
                                        base_image_seq_len=256, max_image_seq_len=4096)
pipe = FluxKontextPipeline.from_pretrained(S, transformer=transformer, text_encoder_2=te2, scheduler=sched, torch_dtype=torch.float16)
pipe.vae.to(torch.float32)  # fp16 VAE decode can give black pictures
pipe.enable_model_cpu_offload()
times['load'] = round(time.time() - t)
for n, job in enumerate(jobs):
    t = time.time()
    try:
        with torch.no_grad():
            pe, ppe, _ = pipe.encode_prompt(prompt=job['prompt'], prompt_2=job['prompt'], device='cuda', max_sequence_length=512)
        ref = Image.open(f"{inp}/{job['look']}").convert('RGB')
        out = pipe(image=ref, prompt_embeds=pe.to(torch.float16), pooled_prompt_embeds=ppe.to(torch.float16),
                   guidance_scale=2.5, num_inference_steps=24, width=880, height=1100,
                   generator=torch.Generator('cpu').manual_seed(11), output_type='pil').images[0]
        out.save(f'/kaggle/working/kontext_{n}.jpg', quality=93)
        times[f'image_{n}'] = round(time.time() - t)
    except Exception as e:
        import traceback; traceback.print_exc()
        times[f'image_{n}'] = 'error: ' + str(e)[:300]
    json.dump(times, open('/kaggle/working/timings.json', 'w'), indent=1)
    print(times, flush=True)
times['total'] = round(time.time() - t0)
json.dump(times, open('/kaggle/working/timings.json', 'w'), indent=1)
'''


def main():
    folder = Path(os.environ.get('OUT', 'kontext-test'))
    folder.mkdir(parents=True, exist_ok=True)
    jobs, files = [], []
    for look, place, outfit, pose in JOBS:
        (folder / look).write_bytes((ROOT / 'assets' / 'looks' / look).read_bytes())
        files.append(folder / look)
        jobs.append({'look': look, 'prompt': PROMPT.format(place=place, outfit=outfit, pose=pose)})
    (folder / 'jobs.json').write_text(json.dumps(jobs, ensure_ascii=False), encoding='utf-8')
    result = kaggle.run('kontext-test', files + [folder / 'jobs.json'], SCRIPT, folder, wait=3 * 3600)
    print('Result folder:', result)
    if result and (Path(result) / 'timings.json').exists():
        print((Path(result) / 'timings.json').read_text())
    return 0 if result else 1


if __name__ == '__main__':
    sys.exit(main())
