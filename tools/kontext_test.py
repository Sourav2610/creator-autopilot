"""Test: FLUX.1 Kontext [dev] on Kaggle's free T4, so feed photos no longer wait on the Hugging Face ZeroGPU quota.

The avatar looks (assets/looks) go up with three day-scenes; Kaggle puts the same man into each scene with a 4-bit
GGUF Kontext transformer (QuantStack, not gated), OpenAI CLIP-L, T5 v1.1 XXL encoder and the FLUX VAE (Apache-2.0).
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
from huggingface_hub import hf_hub_download
from diffusers import FluxKontextPipeline, FluxTransformer2DModel, GGUFQuantizationConfig, FlowMatchEulerDiscreteScheduler
from transformers import T5EncoderModel
from PIL import Image
times = {'install': round(time.time() - t0)}
jobs = json.load(open(glob.glob('/kaggle/input/**/jobs.json', recursive=True)[0]))
inp = os.path.dirname(glob.glob('/kaggle/input/**/jobs.json', recursive=True)[0])
t = time.time()
from huggingface_hub import HfApi
name = [f for f in HfApi().list_repo_files('QuantStack/FLUX.1-Kontext-dev-GGUF') if f.endswith('Q4_K_S.gguf')][0]
gguf = hf_hub_download('QuantStack/FLUX.1-Kontext-dev-GGUF', name, local_dir='/kaggle/tmp/gguf')
# FLUX VAE (Apache-2.0): the black-forest-labs repos are gated, so read only the VAE part (first ~335 MB) of the
# open ComfyUI schnell checkpoint with HTTP range requests and save it as its own file.
import struct, urllib.request
U = 'https://huggingface.co/Comfy-Org/Flux-1-Schnell/resolve/main/flux1-schnell-fp8.safetensors'
def rng(a, b):
    return urllib.request.urlopen(urllib.request.Request(U, headers={'Range': f'bytes={a}-{b}'})).read()
n = struct.unpack('<Q', rng(0, 7))[0]
head = json.loads(rng(8, 8 + n - 1))
vae_keys = {k: v for k, v in head.items() if k.startswith('vae.')}
lo = min(v['data_offsets'][0] for v in vae_keys.values()); hi = max(v['data_offsets'][1] for v in vae_keys.values())
blob = rng(8 + n + lo, 8 + n + hi - 1)
new_head = {k[4:]: {**v, 'data_offsets': [v['data_offsets'][0] - lo, v['data_offsets'][1] - lo]} for k, v in vae_keys.items()}
hb = json.dumps(new_head).encode(); hb += b' ' * (-len(hb) % 8)
with open('/kaggle/tmp/ae.safetensors', 'wb') as f:
    f.write(struct.pack('<Q', len(hb))); f.write(hb); f.write(blob)
times['download'] = round(time.time() - t)
os.makedirs('/kaggle/tmp/cfg/vae', exist_ok=True); os.makedirs('/kaggle/tmp/cfg/transformer', exist_ok=True)
json.dump({"_class_name": "AutoencoderKL", "act_fn": "silu", "block_out_channels": [128, 256, 512, 512],
           "down_block_types": ["DownEncoderBlock2D"] * 4, "force_upcast": True, "in_channels": 3, "latent_channels": 16,
           "layers_per_block": 2, "mid_block_add_attention": True, "norm_num_groups": 32, "out_channels": 3,
           "sample_size": 1024, "scaling_factor": 0.3611, "shift_factor": 0.1159,
           "up_block_types": ["UpDecoderBlock2D"] * 4, "use_post_quant_conv": False, "use_quant_conv": False},
          open('/kaggle/tmp/cfg/vae/config.json', 'w'))
json.dump({"_class_name": "FluxTransformer2DModel", "attention_head_dim": 128, "axes_dims_rope": [16, 56, 56],
           "guidance_embeds": True, "in_channels": 64, "joint_attention_dim": 4096, "num_attention_heads": 24,
           "num_layers": 19, "num_single_layers": 38, "patch_size": 1, "pooled_projection_dim": 768, "out_channels": None},
          open('/kaggle/tmp/cfg/transformer/config.json', 'w'))
t = time.time()
from diffusers import AutoencoderKL
from transformers import CLIPTextModel, CLIPTokenizer, T5TokenizerFast
transformer = FluxTransformer2DModel.from_single_file(gguf, quantization_config=GGUFQuantizationConfig(compute_dtype=torch.bfloat16),
                                                      torch_dtype=torch.bfloat16, config='/kaggle/tmp/cfg', subfolder='transformer')  # fp16 overflowed: black pictures
vae = AutoencoderKL.from_single_file('/kaggle/tmp/ae.safetensors', config='/kaggle/tmp/cfg', subfolder='vae', torch_dtype=torch.float32)
clip = CLIPTextModel.from_pretrained('openai/clip-vit-large-patch14', torch_dtype=torch.bfloat16)
tok = CLIPTokenizer.from_pretrained('openai/clip-vit-large-patch14')
te2 = T5EncoderModel.from_pretrained('city96/t5-v1_1-xxl-encoder-bf16', torch_dtype=torch.bfloat16)  # T5 overflows in fp16
tok2 = T5TokenizerFast.from_pretrained('city96/t5-v1_1-xxl-encoder-bf16')
sched = FlowMatchEulerDiscreteScheduler(shift=3.0, use_dynamic_shifting=True, base_shift=0.5, max_shift=1.15,
                                        base_image_seq_len=256, max_image_seq_len=4096)
pipe = FluxKontextPipeline(scheduler=sched, vae=vae, text_encoder=clip, tokenizer=tok, text_encoder_2=te2,
                           tokenizer_2=tok2, transformer=transformer)
# Prompts first, on the GPU, then the 9.5 GB T5 is dropped so the 12B transformer has the card to itself.
embeds = []
pipe.text_encoder.to('cuda'); pipe.text_encoder_2.to('cuda')
with torch.no_grad():
    for job in jobs:
        pe, ppe, _ = pipe.encode_prompt(prompt=job['prompt'], prompt_2=job['prompt'], device='cuda', max_sequence_length=512)
        embeds.append((pe.to(torch.bfloat16), ppe.to(torch.bfloat16)))
pipe.text_encoder = pipe.text_encoder_2 = None
del clip, te2
import gc; gc.collect(); torch.cuda.empty_cache()
# Everything going into the bf16 transformer is bf16 (the float32 VAE hands over float32 latents).
transformer.register_forward_pre_hook(lambda m, a, k: (a, {n: (v.to(torch.bfloat16) if torch.is_tensor(v) and v.is_floating_point() else v)
                                                             for n, v in k.items()}), with_kwargs=True)
pipe.enable_model_cpu_offload()
_enc, _dec = vae.encode, vae.decode  # the VAE stays float32 (fp16 VAE can give black pictures): feed it float32
vae.encode = lambda x, *a, **k: _enc(x.float(), *a, **k)
vae.decode = lambda z, *a, **k: _dec(z.float(), *a, **k)
times['load'] = round(time.time() - t)
for n, job in enumerate(jobs):
    t = time.time()
    try:
        pe, ppe = embeds[n]
        ref = Image.open(f"{inp}/{job['look']}").convert('RGB')
        out = pipe(image=ref, prompt_embeds=pe, pooled_prompt_embeds=ppe,
                   guidance_scale=2.5, num_inference_steps=24, width=880, height=1100,
                   generator=torch.Generator('cpu').manual_seed(11), output_type='pil').images[0]
        out.save(f'/kaggle/working/kontext_{n}.jpg', quality=93)
        times[f'image_{n}'] = round(time.time() - t)
    except Exception as e:
        import traceback; traceback.print_exc()
        torch.cuda.empty_cache()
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
