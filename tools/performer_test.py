"""Test: the stage avatar performing to speech with EchoMimicV3 (flash, 1.3B, Apache-2.0) on Kaggle's free T4.

The runner speaks a famous sher in the owner's own voice, Version C (narrator -> Chatterbox to his voice -> his RVC
model, the recipe he picked for reels), cuts it into 3.24 s pieces and uploads them with assets/stage_master.jpg.
Kaggle renders one 432x768 clip per piece (about 25 min each). Back on the runner the pieces are cut together as a
multi-camera edit (wide, close, medium), upscaled to 1080x1920, with Devanagari subtitles, the poet's credit and soft
music under the voice. Output: performer-test/reel.mp4.
Nothing here is published.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import kaggle  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LINES = ['हज़ारों ख़्वाहिशें ऐसी', 'कि हर ख़्वाहिश पे दम निकले', 'बहुत निकले मिरे अरमान', 'लेकिन फिर भी कम निकले']
POET = 'मिर्ज़ा ग़ालिब'  # 1797-1869, public domain
PIECE = 81 / 25  # one clip: 81 frames at 25 fps

SCRIPT = r'''
import glob, json, os, re, subprocess, sys, time
t0 = time.time()
times = {}
def sh(cmd):
    print('$', cmd, flush=True)
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    out = r.stdout + r.stderr
    keep = [l for l in out.splitlines() if re.search('Error|Traceback|Killed|Maximum resident|EMB OK|it/s|s/it|line [0-9]', l)]
    print('\n'.join(keep[-40:])[-6000:], '\n----\n', out[-2500:], flush=True)
    return r.returncode
inp = os.path.dirname(glob.glob('/kaggle/input/**/stage.jpg', recursive=True)[0])
pieces = sorted(glob.glob(f'{inp}/piece_*.wav'))
print('pieces', len(pieces), flush=True)
W = '/kaggle/tmp/em'
os.makedirs(W, exist_ok=True)
sh(f'git clone -q https://github.com/antgroup/echomimic_v3.git {W}/code')
req = open(f'{W}/code/requirements.txt').read().splitlines()
keep = [l for l in req if l.strip() and not l.startswith(('torch', 'tensorflow', 'retina-face', '#'))]
open(f'{W}/req.txt', 'w').write('\n'.join(keep))
sh(f'pip install -q -r {W}/req.txt pyloudnorm huggingface_hub "transformers==4.51.3"')  # 5.x leaves wav2vec hidden_states empty
# Low memory (owner's free T4 has 15 GB GPU and ~30 GB RAM): the script puts the whole pipeline (with an 11 GB text
# encoder) on the GPU at once and gets killed. Swap that for mmgp's offload profile, as the repo's own 12 GB app does,
# and free the loaded state dict right away.
src = open(f'{W}/code/infer_flash.py').read()
src = src.replace('m, u = transformer.load_state_dict(state_dict, strict=False)',
                  'm, u = transformer.load_state_dict(state_dict, strict=False); del state_dict; import gc; gc.collect()')
src = src.replace('    pipeline.to(device=device)\n',
                  '    from mmgp import offload, profile_type\n'
                  '    offload.profile(pipeline, profile_type.LowRAM_LowVRAM, budgets={"*": 9000})\n', 1)
src = src.replace('    pipeline.to(device=device)\n', '\n')
open(f'{W}/code/infer_flash.py', 'w').write(src)
# The 11 GB text encoder file was read wholly into RAM next to the model being filled: map it from disk instead.
enc = open(f'{W}/code/src/wan_text_encoder.py').read()
enc = enc.replace('torch.load(pretrained_model_path, map_location="cpu")',
                  'torch.load(pretrained_model_path, map_location="cpu", mmap=True, weights_only=False)')
open(f'{W}/code/src/wan_text_encoder.py', 'w').write(enc)
print('mmap patch', 'mmap=True' in enc, flush=True)
sh('free -g; nvidia-smi --query-gpu=name,memory.total --format=csv')
times['install'] = round(time.time() - t0)
from huggingface_hub import snapshot_download
t = time.time()
base = snapshot_download('alibaba-pai/Wan2.1-Fun-V1.1-1.3B-InP', local_dir=f'{W}/Wan2.1-Fun-V1.1-1.3B-InP')
snapshot_download('BadToBest/EchoMimicV3', local_dir=f'{W}/em3', allow_patterns=['echomimicv3-flash-pro/*'])
wav2vec = snapshot_download('TencentGameMate/chinese-wav2vec2-base', local_dir=f'{W}/chinese-wav2vec2-base')
times['download'] = round(time.time() - t)
trans = glob.glob(f'{W}/em3/**/diffusion_pytorch_model.safetensors', recursive=True)
print('transformer files', trans, flush=True)
sh(f'ffmpeg -y -loglevel error -i {inp}/stage.jpg -vf scale=432:768 {W}/stage.jpg')
PROMPT = ('A man with a moustache sits on a wooden stool on a stage and recites Urdu poetry into a vintage '
          'microphone with feeling, natural hand gestures, head and shoulders move naturally, warm stage lights')
# Step 1 alone: the 11 GB text encoder turns the prompts into numbers, saved to disk, then its process ends.
# Step 2 never loads it: together with the video model it does not fit in Kaggle's 30 GB of RAM (killed 3 times).
NEG = re.search(r'--negative_prompt", type=str, default="([^"]*)"', open(f'{W}/code/infer_flash.py').read()).group(1)
EMB = r"""
import sys, torch
sys.path.insert(0, '.')
from transformers import AutoTokenizer
from omegaconf import OmegaConf
from src.wan_text_encoder import WanT5EncoderModel
cfg = OmegaConf.load('config/config.yaml')['text_encoder_kwargs']
base, pos, neg = sys.argv[1], sys.argv[2], sys.argv[3]
tok = AutoTokenizer.from_pretrained(base + '/' + cfg.get('tokenizer_subpath', 'tokenizer'))
enc = WanT5EncoderModel.from_pretrained(base + '/' + cfg.get('text_encoder_subpath'),
    additional_kwargs=OmegaConf.to_container(cfg), low_cpu_mem_usage=True, torch_dtype=torch.bfloat16).eval()  # CPU: 11 GB does not leave room on the T4
out = {'neg_text': neg}
for key, text in (('pos', pos), ('neg', neg)):
    t = tok([text], padding='longest', max_length=512, truncation=True, add_special_tokens=True, return_tensors='pt')
    n = int(t.attention_mask.gt(0).sum())
    with torch.no_grad():
        e = enc(t.input_ids, attention_mask=t.attention_mask)[0]
    out[key] = e[0, :n].float().cpu()
torch.save(out, '/kaggle/tmp/em/embeds.pt')
print('EMB OK', tuple(out['pos'].shape), tuple(out['neg'].shape), flush=True)
"""
open(f'{W}/code/emb.py', 'w').write(EMB)
t = time.time()
import shlex
sh(f'cd {W}/code && python emb.py {base} {shlex.quote(PROMPT)} {shlex.quote(NEG)} 2>&1 | grep -E "EMB OK|Error|Maximum resident|Killed|Traceback" ')
times['prompt_embeds'] = round(time.time() - t)
STUB = """
import torch as _t
_E = _t.load('/kaggle/tmp/em/embeds.pt')
class _NoEncoder(_t.nn.Module):
    dtype = _t.bfloat16
WanT5EncoderModel.from_pretrained = classmethod(lambda cls, *a, **k: _NoEncoder())
def _saved_embeds(self, prompt=None, num_videos_per_prompt=1, max_sequence_length=512, device=None, dtype=None):
    p = prompt[0] if isinstance(prompt, list) else prompt
    x = _E['neg'] if p == _E['neg_text'] else _E['pos']
    return [x.to(device=device or 'cuda', dtype=dtype or _t.float16)]
WanFunInpaintAudioPipeline._get_t5_prompt_embeds = _saved_embeds

def main():"""
src = open(f'{W}/code/infer_flash.py').read().replace('\ndef main():', STUB, 1)
# T4: PyTorch picks the plain attention there (126 GB, then 33 GB in half precision): do it 512 queries at a time (544x960 ran out at 2048).
wt = open(f'{W}/code/src/wan_transformer3d_audio_2512.py').read()
wt = wt.replace("out = torch.nn.functional.scaled_dot_product_attention(\n            q, k, v, attn_mask=attn_mask, is_causal=causal, dropout_p=dropout_p)",
                "_dt = q.dtype; out = torch.cat([torch.nn.functional.scaled_dot_product_attention("
                "q[:, :, _i:_i + 512].half(), k.half(), v.half(), attn_mask=attn_mask, is_causal=causal, dropout_p=dropout_p) "
                "for _i in range(0, q.shape[2], 512)], dim=2).to(_dt)")
open(f'{W}/code/src/wan_transformer3d_audio_2512.py', 'w').write(wt)
print('half attention patch', 'q.half()' in wt, flush=True)
open(f'{W}/code/infer_flash.py', 'w').write(src)
for n, piece in enumerate(pieces):
    t = time.time()
    sh(f'cd {W}/code && PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True python infer_flash.py --image_path {W}/stage.jpg '
       f'--audio_path {piece} --prompt "{PROMPT}" '
       f'--num_inference_steps 8 --config_path config/config.yaml --model_name {base} '
       f'--transformer_path {trans[0]} --save_path {W}/out_{n:02d} --wav2vec_model_dir {wav2vec} '
       f'--sampler_name Flow_Unipc --video_length 81 --guidance_scale 6.0 --audio_guidance_scale 3.0 '
       f'--num_skip_start_steps 5 --weight_dtype float16 --sample_size 768 432 --fps 25 --shift 5.0')
    made = glob.glob(f'{W}/out_{n:02d}/*.mp4')
    times[f'piece_{n:02d}'] = [round(time.time() - t), bool(made)]
    if made:
        sh(f'cp {made[0]} /kaggle/working/piece_{n:02d}.mp4')
    json.dump(times, open('/kaggle/working/timings.json', 'w'), indent=1)
times['total'] = round(time.time() - t0)
json.dump(times, open('/kaggle/working/timings.json', 'w'), indent=1)
'''


ANGLES = [(1.0, 0.0), (1.7, 0.10), (1.3, 0.04)]  # zoom, how far the crop sits above centre: wide, close, medium


def main():
    import numpy as np
    from core import media, owner_voice, rvc, sound
    folder = Path(os.environ.get('OUT', 'performer-test'))
    folder.mkdir(parents=True, exist_ok=True)
    spoken = owner_voice.speak_lines(LINES, folder)
    if not spoken:
        print('His voice could not be made (Version B step): stopping, a narrator voice is no use for this test.')
        return 1
    parts, timings, cursor = [np.zeros(int(media.RATE * 0.4), np.float32)], [], 0.4
    for n, audio in enumerate(spoken):
        timings.append((cursor, cursor + len(audio) / media.RATE))
        gap = 1.0 if n == 1 else 0.45  # a breath between the two halves of the sher
        parts += [audio, np.zeros(int(media.RATE * gap), np.float32)]
        cursor += len(audio) / media.RATE + gap
    voice = np.concatenate(parts)
    media.write_wav(voice, folder / 'voice_b.wav')
    own = rvc.convert(folder / 'voice_b.wav', folder / 'voice_c.wav', folder)
    if not own:
        print('His RVC model was not reachable (Version C step): stopping.')
        return 1
    count = int(np.ceil(len(voice) / media.RATE / PIECE))
    total = count * PIECE
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(own), '-af', owner_voice.POLISH + ',apad',
                    '-t', f'{total:.3f}', '-ac', '1', '-ar', str(media.RATE), '-c:a', 'pcm_s16le',
                    str(folder / 'voice.wav')], check=True)
    for n in range(count):
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-ss', f'{n * PIECE:.3f}', '-t', f'{PIECE:.3f}', '-i',
                        str(folder / 'voice.wav'), '-ac', '1', '-ar', '16000', str(folder / f'piece_{n:02d}.wav')],
                       check=True)
    print('timings', timings, 'pieces', count, flush=True)
    (folder / 'stage.jpg').write_bytes((ROOT / 'assets' / 'stage_master.jpg').read_bytes())
    inputs = [folder / 'stage.jpg'] + [folder / f'piece_{n:02d}.wav' for n in range(count)]
    result = kaggle.run('performer-test', inputs, SCRIPT, folder, wait=int(count * 40 * 60 + 1800))
    print('Result folder:', result)
    if not result:
        return 1
    result = Path(result)
    if (result / 'timings.json').exists():
        print((result / 'timings.json').read_text())
    clips = [result / f'piece_{n:02d}.mp4' for n in range(count)]
    if not all(c.exists() for c in clips):
        print('Some pieces did not render:', [c.name for c in clips if not c.exists()])
        return 1
    # Multi-camera edit: each piece seen from its own angle, cut on the piece boundary.
    graph, labels = [], []
    for n in range(count):
        zoom, lift = ANGLES[n % len(ANGLES)]
        graph.append(f'[{n}:v]crop=iw/{zoom}:ih/{zoom}:(iw-iw/{zoom})/2:max(0\\,(ih-ih/{zoom})/2-ih*{lift}),'
                     f'scale=1080:1920:flags=lanczos,setsar=1,fps=25[v{n}]')
        labels.append(f'[v{n}]')
    graph.append(''.join(labels) + f'concat=n={count}:v=1:a=0[cut]')
    text = '[cut]'
    for n, (line, (start, end)) in enumerate(zip(LINES, timings)):
        (folder / f'line{n}.txt').write_text(line, encoding='utf-8')
        hold = timings[n + 1][0] if n + 1 < len(timings) else total
        text += (f"drawtext=fontfile={media.FONT}:textfile={folder / f'line{n}.txt'}:fontsize=74:fontcolor=white:"
                 f"borderw=5:bordercolor=black@0.85:x=(w-tw)/2:y=h*0.76:enable='between(t,{start:.2f},{hold:.2f})',")
    (folder / 'poet.txt').write_text('— ' + POET, encoding='utf-8')
    text += (f"drawtext=fontfile={media.FONT}:textfile={folder / 'poet.txt'}:fontsize=44:fontcolor=0xF2D9A0:"
             f"borderw=3:bordercolor=black@0.8:x=(w-tw)/2:y=h*0.84[v]")
    graph.append(text)
    voice_c = media.read_wav(folder / 'voice.wav')
    music = sound.duck(sound.cinematic(total, 'sad', seed=7), voice_c, depth=0.65)[:len(voice_c)]
    music = np.pad(music, (0, len(voice_c) - len(music)))
    media.write_wav(voice_c * 0.95 + music, folder / 'mix.wav')
    args = []
    for clip in clips:
        args += ['-i', str(clip)]
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', *args, '-i', str(folder / 'mix.wav'),
                    '-filter_complex', ';'.join(graph), '-map', '[v]', '-map', f'{count}:a', '-c:v', 'libx264',
                    '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-shortest',
                    str(folder / 'reel.mp4')], check=True)
    print('REEL', folder / 'reel.mp4', flush=True)
    return 0

if __name__ == '__main__':
    sys.exit(main())
