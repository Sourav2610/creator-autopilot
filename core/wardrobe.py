"""The stage wardrobe grows by itself: one step a day on free Hugging Face GPUs.

Each day: if a look has no moving clip yet, make its clip (Wan 2.2, calm breathing and small movements);
otherwise dress the owner's stage avatar in a new everyday outfit (FLUX.1 Kontext edit of an existing look:
same face, stage and neon; only the clothes change) and make that look's clip. Everyday clothes only:
kurta-pajama, simple shirts, jeans, casual wear, coat-suit, jackets; never wedding or festive wear.
New files land in assets/looks/ and the workflow commits them, so every later reel can use them.
"""
import json
import os
import random
import shutil
import time
from pathlib import Path

from core import media

LOOKS = Path(__file__).resolve().parent.parent / 'assets' / 'looks'
USED = LOOKS / 'outfits.json'
OUTFITS = [
    'a plain white cotton kurta with white pajama',
    'a sky blue cotton kurta with off-white pajama',
    'a mustard yellow cotton kurta with white pajama',
    'a black cotton kurta with black pajama and a grey woollen shawl',
    'a light grey linen kurta with white pajama',
    'a dark blue denim shirt with black jeans',
    'a plain white t-shirt with blue jeans and a light blue denim jacket',
    'a black t-shirt with dark jeans and a brown leather jacket',
    'a navy blue hoodie with grey jeans',
    'an olive green casual shirt, sleeves rolled up, with beige chinos',
    'a white formal shirt with black trousers, top button open',
    'a charcoal grey two-piece coat suit with a white shirt and no tie',
    'a navy blue blazer over a white t-shirt with dark jeans',
    'a black bomber jacket over a grey t-shirt with black jeans',
    'a checked flannel shirt in red and black with blue jeans',
    'a beige knitted sweater with dark trousers',
    'a maroon polo t-shirt with black jeans',
    'a camel brown overcoat over a black turtleneck with dark trousers',
    'a simple light pink cotton shirt with grey trousers',
    'a dark green kurta with a black Nehru jacket and white pajama',
]
# Camera shots, rotated so two days in a row never share one.
ANGLES = [
    'Close-up shot: frame only his face, shoulders and the microphone, the neon sign softly blurred behind him.',
    'Medium shot: frame him from the waist up, straight on, the neon sign readable above him.',
    'Wide shot: show the whole small stage from further back, his full body, the stool, string lights and curtains.',
    'Three-quarter side angle from his left: he is turned slightly, the neon sign behind him in soft bokeh.',
    'Three-quarter side angle from his right: he is turned slightly, warm rim light on his face, neon in bokeh.',
    'Low angle medium shot from slightly below the microphone, looking up at him, lights glowing above.',
]
NO = ('No wedding or festive clothes: no sherwani, no turban, no garland, no heavy embroidery, no jewellery other '
      'than his small earring and red thread on the wrist.')
CALM = ('A poet at the microphone on a small stage, a quiet moment between lines: he breathes slowly and calmly, '
        'his chest rises and falls gently, he blinks naturally, his head moves only a little, his hands stay '
        'mostly still with at most one small slow gesture, his clothes move very slightly. Mouth closed. '
        'Calm, natural, realistic, fixed camera, same face, same clothes, same identity.')
CALM_NO = ('big gestures, waving hands, raising hands, talking, open mouth, frozen, blurry, '
           'distorted face, extra limbs, gloves, text, watermark, zoom')
# 'gentle' looks: a light, natural reciting movement (one slow hand gesture, breathing shoulders) with a serious
# face; the lips are re-drawn later by lip-sync, so only the body and hands come from this clip.
GENTLE = ('A poet reciting a sad poem into a stage microphone. Serious, sorrowful, thoughtful face, no smile. '
          'While speaking he slowly raises one open hand a little to chest height and lowers it again, a soft '
          'natural gesture; his shoulders and chest move gently as he breathes; his head stays almost still, '
          'facing the camera. Fixed camera, same face, same clothes, same identity, realistic.')
GENTLE_NO = ('smile, smiling, laughing, big gestures, waving, fast motion, head turning, looking away, zoom, '
             'camera move, distorted face, face change, extra fingers, extra limbs, blurry, text, watermark')
GENTLE_SEEDS = (11, 23)  # two tries a day fit the free GPU quota
TRIED = LOOKS / 'gentle.json'


def _client(space):
    from gradio_client import Client
    token = os.environ.get('HF_TOKEN') or None
    try:
        return Client(space, token=token, verbose=False)
    except TypeError:  # older gradio_client names it hf_token
        return Client(space, hf_token=token, verbose=False)


def _path(result):
    first = result[0] if isinstance(result, (list, tuple)) else result
    if isinstance(first, dict):
        first = first.get('video') or first.get('path')
    return first


def clip(picture, output, log=print, prompt=CALM, negative=CALM_NO, seed=7):
    """A 5 s moving clip of one look (Wan 2.2 on a free GPU); the path, or None."""
    from gradio_client import handle_file
    frame = Path(output).with_name(Path(output).stem + '_frame.jpg')
    media.run('-i', Path(picture).resolve(), '-vf', 'crop=iw:ih*0.95:0:0,scale=720:1280:force_original_aspect_ratio='
              'increase,crop=720:1280', frame)
    try:
        result = _client('zerogpu-aoti/wan2-2-fp8da-aoti-faster').predict(
            input_image=handle_file(str(frame)), prompt=prompt, steps=6, duration_seconds=5.0,
            negative_prompt=negative, guidance_scale=1, guidance_scale_2=1, seed=seed, randomize_seed=False,
            api_name='/generate_video')
        shutil.copyfile(_path(result), output)
        log(f'Moving clip made for {Path(picture).name}')
        return Path(output)
    except Exception as error:
        log(f'look clip failed for {Path(picture).name}: {str(error)[:200]}')
        return None
    finally:
        frame.unlink(missing_ok=True)


def dress(outfit, output, log=print, angle=ANGLES[1]):
    """A new look: an existing stage look with only the clothes changed (FLUX.1 Kontext); the path, or None."""
    from gradio_client import handle_file
    bases = sorted(LOOKS.glob('look_*.jpg'))[:2] or []
    if not bases:
        return None
    base = random.choice(bases)
    prompt = (f'Dress him in {outfit}. {angle} Keep exactly the same man: same face, moustache, hair, '
              'earring and red thread on the wrist, the same stage, brick wall, neon sign "SOURAV MAHADEV SHAYARI", '
              f'vintage microphone and warm lighting. Vertical 9:16 photo, photorealistic. {NO}')
    try:
        result = _client('black-forest-labs/FLUX.1-Kontext-Dev').predict(
            handle_file(str(base)), prompt, 0, True, 2.5, 28, api_name='/infer')
        shutil.copyfile(_path(result), output)
        log(f'New look: {outfit}')
        return Path(output)
    except Exception as error:
        log(f'new look failed ({outfit}): {str(error)[:200]}')
        return None


def gentle(picture, log=print):
    """Make and test a light-movement clip for one look; keeps only its stable start as look_XX_gentle.mp4.

    A clip is kept only when its first seconds still show the same face (no drift), no smile, and the hands
    and body really move a little; otherwise nothing is kept and the look stays a still photo."""
    from core import quality
    picture = Path(picture)
    output = picture.with_name(picture.stem + '_gentle.mp4')
    tried = json.loads(TRIED.read_text(encoding='utf-8')) if TRIED.exists() else {}
    for seed in GENTLE_SEEDS:
        raw = picture.with_name(picture.stem + '_raw.mp4')
        if not clip(picture, raw, log, GENTLE, GENTLE_NO, seed):
            return None  # GPU quota or Space down: try again another day
        try:
            found = quality.clip_check(raw, picture, log=log)
        except Exception as error:
            found = {'seconds': 0, 'error': str(error)[:120]}
        good = found.get('seconds', 0) >= 2.5 and found.get('smile', 1) <= 0.15 and 0.6 <= found.get('motion', 0) <= 8
        tried[picture.name] = {'seed': seed, **found, 'kept': good}
        TRIED.write_text(json.dumps(tried, indent=1), encoding='utf-8')
        if good:
            media.run('-i', raw, '-t', f"{found['seconds']:.2f}", '-an', '-c:v', 'libx264', '-crf', 16,
                      '-pix_fmt', 'yuv420p', output)
            raw.unlink(missing_ok=True)
            log(f'Gentle clip kept for {picture.name}: {found["seconds"]} s')
            return output
        raw.unlink(missing_ok=True)
        log(f'Gentle clip rejected for {picture.name} (seed {seed}): {found}')
    return None


def _calm_looks():
    """Looks without a smile (measured in expressions.json), the ones a sad poem may use."""
    known = LOOKS / 'expressions.json'
    saved = json.loads(known.read_text(encoding='utf-8')) if known.exists() else {}
    return [p for p in sorted(LOOKS.glob('look_*.jpg')) if saved.get(p.name, {}).get('smile', 1) < 0.15]


def daily(log=print):
    """Do one wardrobe step; returns the new files (to be committed)."""
    LOOKS.mkdir(parents=True, exist_ok=True)
    settings = json.loads((LOOKS.parent.parent / 'config' / 'settings.json').read_text(encoding='utf-8'))
    motion = settings['instagram']['shayari'].get('motion', 'still')
    still = motion in ('still', 'gentle')  # neither needs the old calm clip
    if motion == 'gentle':  # first give every calm look a tested light-movement clip (two tries per look)
        tried = json.loads(TRIED.read_text(encoding='utf-8')) if TRIED.exists() else {}
        waiting = [p for p in _calm_looks() if not p.with_name(p.stem + '_gentle.mp4').exists() and p.name not in tried]
        everyone = sorted(LOOKS.glob('look_*.jpg'))
        soon = (int(time.strftime('%j')) + 1) % max(len(everyone), 1)  # the looks the next reels will wear go first
        rank = {p.name: (i - soon) % len(everyone) for i, p in enumerate(everyone)}
        waiting.sort(key=lambda p: rank.get(p.name, 0))
        if waiting:
            made = gentle(waiting[0], log)
            return [p for p in (made, TRIED) if p and Path(p).exists()]
    missing = [p for p in sorted(LOOKS.glob('look_*.jpg')) if not p.with_suffix('.mp4').exists()]
    if missing and not still:
        made = clip(missing[0], missing[0].with_suffix('.mp4'), log)
        return [made] if made else []
    used = json.loads(USED.read_text(encoding='utf-8')) if USED.exists() else []
    worn = [entry.get('outfit') for entry in used]
    fresh = [o for o in OUTFITS if o not in worn] or OUTFITS
    outfit = random.choice(fresh)
    last = used[-1].get('angle') if used else None
    angle = random.choice([a for a in ANGLES if a != last])
    number = len(list(LOOKS.glob('look_*.jpg'))) + 1
    picture = dress(outfit, LOOKS / f'look_{number:02d}.jpg', log, angle=angle)
    if not picture:
        return []
    USED.write_text(json.dumps(used + [{'look': picture.name, 'outfit': outfit, 'angle': angle}],
                               ensure_ascii=False, indent=1), encoding='utf-8')
    made = None if still else clip(picture, picture.with_suffix('.mp4'), log)
    return [p for p in (picture, USED, made) if p]
