"""Cinematic edit: every picture becomes several moving 2.5D shots of about three seconds.

What the reference documentaries do, rebuilt with free tools on the runner:
- 2.5D camera: a depth map splits the picture into near and far layers, and the camera pushes,
  pans or rises through them (OpenCV remap), so a still looks filmed.
- Mood grades (black and white for the past, red for horror, blue for grief, teal-orange for tension,
  magenta for news), floating dust, light leaks and grain.
- Transitions on the cut: white flash, dip to black, glitch, whip blur, film burn.
- Source cards: the real source and the sentence a fact came from, highlighted, pushed in on screen.
Text (big word, caption, channel name) is drawn by FFmpeg so Hindi letters are shaped correctly.
"""
import os
import re
from pathlib import Path
import subprocess
import textwrap
from urllib.parse import urlparse

import numpy as np

from core import media

FPS = media.FPS
MOVES = ['push', 'pull', 'truck_left', 'truck_right', 'rise', 'push_left', 'drift']
TRANSITION_BY_MOOD = {
    'horror': ['glitch', 'flash', 'whip'], 'tension': ['whip', 'flash', 'glitch'], 'past': ['dip', 'burn', 'flash'],
    'grief': ['dip', 'burn'], 'news': ['glitch', 'whip'], 'warm': ['burn', 'dip', 'whip'],
}
_DEPTH = {'model': None}


def _cv2():
    import cv2
    return cv2


# ---------------- depth ----------------
def depth_map(rgb):
    """0 = far, 1 = near. Depth Anything V2 on the runner; a simple layout guess when it is not installed."""
    cv2 = _cv2()
    h, w = rgb.shape[:2]
    if _DEPTH['model'] is None:
        try:
            from transformers import pipeline
            _DEPTH['model'] = pipeline('depth-estimation', model='depth-anything/Depth-Anything-V2-Small-hf', device='cpu')
        except Exception as error:  # local machines without torch
            print(f'depth model unavailable ({str(error)[:80]}); using layout guess', flush=True)
            _DEPTH['model'] = False
    if _DEPTH['model']:
        from PIL import Image
        result = _DEPTH['model'](Image.fromarray(rgb))
        depth = np.asarray(result['depth'], dtype=np.float32)
        depth = cv2.resize(depth, (w, h), interpolation=cv2.INTER_CUBIC)
    else:
        grey = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
        rows = np.linspace(0, 1, h, dtype=np.float32)[:, None] * np.ones((1, w), np.float32)
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        centre = 1 - np.hypot((xx - w / 2) / w, (yy - h * 0.55) / h) * 1.6
        depth = 0.55 * rows + 0.3 * centre + 0.15 * cv2.GaussianBlur(grey, (0, 0), 25)
    depth = cv2.GaussianBlur(depth, (0, 0), max(3, w / 180))
    low, high = np.percentile(depth, 2), np.percentile(depth, 98)
    return np.clip((depth - low) / max(1e-6, high - low), 0, 1).astype(np.float32)


# ---------------- grade ----------------
def grade(rgb, mood):
    if mood == 'none':
        return rgb
    img = rgb.astype(np.float32) / 255
    lum = (img @ np.array([0.299, 0.587, 0.114], np.float32))[..., None]
    if mood == 'past':
        img = np.clip((lum - 0.5) * 1.35 + 0.5, 0, 1) * np.array([1.0, 0.96, 0.88], np.float32)
    elif mood == 'horror':
        img = np.clip(lum * np.array([1.25, 0.28, 0.24], np.float32) + img * 0.18, 0, 1) ** 1.15
    elif mood == 'grief':
        img = (0.55 * img + 0.45 * lum) * np.array([0.82, 0.93, 1.12], np.float32)
    elif mood == 'news':
        img = lum * np.array([0.95, 0.55, 0.85], np.float32) + 0.05
    elif mood == 'warm':
        img = (0.8 * img + 0.2 * lum) * np.array([1.12, 1.0, 0.82], np.float32)
    else:  # tension: teal shadows, orange highlights
        img = 0.75 * img + 0.25 * lum
        img = img + (lum - 0.5) * np.array([0.12, 0.02, -0.12], np.float32)
        img = np.clip((img - 0.5) * 1.18 + 0.5, 0, 1)
    img = np.clip(img, 0, 1)
    return (img * 255).astype(np.uint8) if img.dtype != np.uint8 else img


def film_grade(rgb):
    """Natural colour like a period drama: keep the real colours, a touch warmer, gentle contrast, soft blacks."""
    img = rgb.astype(np.float32) / 255
    img = img * np.array([1.04, 1.0, 0.94], np.float32)
    img = np.clip((img - 0.5) * 1.08 + 0.5, 0, 1) * 0.96 + 0.02
    return (np.clip(img, 0, 1) * 255).astype(np.uint8)


# ---------------- overlays ----------------
class Dust:
    """Slow floating specks of dust or embers, drawn at half resolution."""

    def __init__(self, w, h, rng, embers=False):
        self.w, self.h, self.embers = w, h, embers
        n = 70 if embers else 55
        self.pos = rng.random((n, 2)) * [w / 2, h / 2]
        self.vel = (rng.random((n, 2)) - [0.5, 0.75 if embers else 0.4]) * [0.6, 0.9]
        self.size = rng.integers(1, 4, n)
        self.alpha = rng.random(n) * 0.6 + 0.2

    def frame(self):
        cv2 = _cv2()
        layer = np.zeros((self.h // 2, self.w // 2), np.float32)
        self.pos = (self.pos + self.vel) % [self.w / 2, self.h / 2]
        for (x, y), s, a in zip(self.pos, self.size, self.alpha):
            cv2.circle(layer, (int(x), int(y)), int(s), float(a), -1, lineType=cv2.LINE_AA)
        layer = cv2.GaussianBlur(layer, (0, 0), 1.2)
        return cv2.resize(layer, (self.w, self.h))


def light_leak(w, h, t, rng_seed):
    rng = np.random.default_rng(rng_seed)
    cx, cy = rng.random() * w, rng.random() * h * 0.6
    yy, xx = np.mgrid[0:h // 8, 0:w // 8].astype(np.float32) * 8
    cx += np.sin(t * 2.1) * w * 0.15
    blob = np.exp(-(((xx - cx) / (w * 0.45)) ** 2 + ((yy - cy) / (h * 0.35)) ** 2))
    return _cv2().resize(blob, (w, h))


# ---------------- camera ----------------
def _ease(t):
    return t * t * (3 - 2 * t)


def _framing(rgb, depth, w, h, framing, rng):
    """Crop the picture to wide, close or detail framing before the camera moves."""
    cv2 = _cv2()
    sh, sw = rgb.shape[:2]
    keep = {'wide': 1.0, 'close': 0.78, 'detail': 0.64}[framing]
    cw, ch = sw * keep, sh * keep
    aspect = w / h
    if cw / ch > aspect:
        cw = ch * aspect
    else:
        ch = cw / aspect
    if framing == 'wide':
        x0, y0 = (sw - cw) / 2, (sh - ch) / 2
    else:  # lean towards the nearest (most interesting) part of the picture
        weights = cv2.resize(depth, (32, 32)) ** 3
        ys, xs = np.unravel_index(np.argmax(cv2.GaussianBlur(weights, (0, 0), 3)), weights.shape)
        fx, fy = (xs + 0.5) / 32 * sw, (ys + 0.5) / 32 * sh
        fx += (rng.random() - 0.5) * cw * 0.2
        x0 = float(np.clip(fx - cw / 2, 0, sw - cw))
        y0 = float(np.clip(fy - ch / 2, 0, sh - ch))
    margin = 1.16  # room for the camera to move without showing edges
    out_w, out_h = int(w * margin), int(h * margin)
    crop = rgb[int(y0):int(y0 + ch), int(x0):int(x0 + cw)]
    dcrop = depth[int(y0):int(y0 + ch), int(x0):int(x0 + cw)]
    return (cv2.resize(crop, (out_w, out_h), interpolation=cv2.INTER_LANCZOS4),
            cv2.resize(dcrop, (out_w, out_h), interpolation=cv2.INTER_LINEAR))


def _move(kind, t):
    """zoom, x shift, y shift (fractions of the frame) and parallax strength at time t (0..1)."""
    e = _ease(t)
    return {
        'push': (1 + 0.07 * e, 0, 0, 1.0), 'pull': (1.07 - 0.07 * e, 0, 0, 1.0),
        'truck_left': (1.03, 0.035 - 0.07 * e, 0, 1.3), 'truck_right': (1.03, -0.035 + 0.07 * e, 0, 1.3),
        'rise': (1.04 + 0.02 * e, 0, 0.03 - 0.06 * e, 1.1), 'push_left': (1 + 0.06 * e, 0.025 - 0.05 * e, 0, 1.1),
        'drift': (1.02 + 0.03 * e, -0.015 + 0.03 * e, 0.01 - 0.02 * e, 0.9),
    }[kind]


def _transition(frame, kind, index, count):
    cv2 = _cv2()
    if kind in (None, 'cut') or index >= count:
        return frame
    k = 1 - index / count
    img = frame.astype(np.float32)
    if kind == 'flash':
        img = img + (255 - img) * k
    elif kind == 'dip':
        img = img * (1 - k)
    elif kind == 'burn':
        img = img + np.array([255, 150, 60], np.float32) * k * 0.9
    elif kind == 'whip':
        size = int(5 + 90 * k)
        img = cv2.blur(img, (size, 1))
    elif kind == 'glitch':
        shift = int(30 * k) + 4
        img[..., 0] = np.roll(img[..., 0], shift, axis=1)
        img[..., 2] = np.roll(img[..., 2], -shift, axis=1)
        rng = np.random.default_rng(index)
        for _ in range(6):
            y = int(rng.integers(0, img.shape[0] - 60))
            band = int(rng.integers(10, 60))
            img[y:y + band] = np.roll(img[y:y + band], int(rng.integers(-80, 80)), axis=1)
    return np.clip(img, 0, 255).astype(np.uint8)


TRANSITION_FRAMES = {'flash': 6, 'dip': 7, 'burn': 8, 'whip': 5, 'glitch': 5}


def shot(work, index, picture, seconds, vertical=True, mood='tension', framing='wide', move='push',
         transition='cut', text_filters=(), depth=None, seed=0, embers=False, leak=True, film=False):
    """Render one shot to work/shotNNNN.mp4 and return its path."""
    cv2 = _cv2()
    work = Path(work)
    w, h = (1080, 1920) if vertical else (1920, 1080)
    rng = np.random.default_rng(seed)
    rgb = picture if isinstance(picture, np.ndarray) else cv2.cvtColor(cv2.imread(str(picture)), cv2.COLOR_BGR2RGB)
    rgb = rgb[: int(rgb.shape[0] * 0.94)] if not isinstance(picture, np.ndarray) else rgb  # watermark strip
    if depth is None:
        depth = depth_map(rgb)
    elif depth.shape[:2] != rgb.shape[:2]:
        depth = cv2.resize(depth, (rgb.shape[1], rgb.shape[0]))
    src, dsrc = _framing(film_grade(rgb) if film and mood != 'none' else grade(rgb, mood), depth, w, h, framing, rng)
    leak = leak and not film
    sh, sw = src.shape[:2]
    frames = max(1, round(seconds * FPS))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dust = Dust(w, h, rng, embers or mood == 'horror')
    vignette = (1 - 0.55 * np.clip(np.hypot((xx - w / 2) / (w * 0.75), (yy - h / 2) / (h * 0.75)), 0, 1) ** 2)[..., None]
    leak_seed = int(rng.integers(1 << 30))
    warm = np.array([255, 170, 90], np.float32)
    out = work / f'shot{index:04d}.mp4'
    vf = ','.join(['noise=alls=5:allf=t', *text_filters]) if text_filters else 'noise=alls=5:allf=t'
    encoder = subprocess.Popen(
        ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
         '-s', f'{w}x{h}', '-r', str(FPS), '-i', '-', '-vf', vf, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '22',
         '-pix_fmt', 'yuv420p', out.name], stdin=subprocess.PIPE, cwd=work)
    try:
        for n in range(frames):
            t = n / max(1, frames - 1)
            zoom, dx, dy, strength = _move(move, t)
            # Backward map: where in the (larger) source each output pixel comes from.
            bx = (xx - w / 2) / zoom + sw / 2 - dx * w
            by = (yy - h / 2) / zoom + sh / 2 - dy * h
            d = cv2.remap(dsrc, bx, by, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT) - 0.5
            # Near layers move more than far ones: that difference is what reads as depth.
            px = strength * (dx * w * 0.9 + (zoom - 1) * (xx - w / 2) * 0.9) * d
            py = strength * (dy * h * 0.9 + (zoom - 1) * (yy - h / 2) * 0.9) * d
            frame = cv2.remap(src, bx - px, by - py, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            img = frame.astype(np.float32) * vignette
            specks = dust.frame()[..., None] * (0 if film else 1)
            img = img + specks * (np.array([255, 140, 60], np.float32) if (embers or mood == 'horror') else 200)
            if leak:
                img = img + light_leak(w, h, t, leak_seed)[..., None] * warm * (0.10 + 0.05 * np.sin(t * 6))
            frame = _transition(np.clip(img, 0, 255).astype(np.uint8), transition, n,
                                TRANSITION_FRAMES.get(transition, 0))
            encoder.stdin.write(frame.tobytes())
    finally:
        encoder.stdin.close()
        if encoder.wait() != 0:
            raise RuntimeError(f'shot {index} failed to encode')
    return out


# ---------------- source card ----------------
def source_card(background, source, quote, vertical=True):
    """Picture of a 'paper clipping': SOURCE line, headline and the sentence used, highlighted."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    cv2 = _cv2()
    w, h = (1080, 1920) if vertical else (1920, 1080)
    bg = background if isinstance(background, np.ndarray) else cv2.cvtColor(cv2.imread(str(background)), cv2.COLOR_BGR2RGB)
    bg = cv2.resize(bg, (w, h))
    canvas = Image.fromarray((grade(bg, 'news') * 0.4).astype(np.uint8)).filter(ImageFilter.GaussianBlur(18))
    serif = _font(['/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf', 'C:/Windows/Fonts/georgiab.ttf'])
    body = _font(['/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf', 'C:/Windows/Fonts/georgia.ttf'])
    sans = _font(['/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf', 'C:/Windows/Fonts/arialbd.ttf'])
    cw = int(w * (0.84 if vertical else 0.56))
    domain = urlparse(source.get('url', '')).netloc.replace('www.', '') or source.get('title', '')[:40]
    title_lines = textwrap.wrap(source.get('title', '')[:160], 34 if vertical else 44)[:3]
    quote_lines = textwrap.wrap(quote[:420], 40 if vertical else 52)[:7]
    pad, title_size, body_size = 44, 46 if vertical else 40, 36 if vertical else 31
    ch = pad * 2 + 70 + len(title_lines) * int(title_size * 1.25) + 30 + len(quote_lines) * int(body_size * 1.5)
    card = Image.new('RGB', (cw, ch), (246, 242, 232))
    draw = ImageDraw.Draw(card)
    draw.rectangle([0, 0, cw, 58], fill=(190, 25, 35))
    draw.text((pad, 12), f'SOURCE: {domain.upper()}', font=sans.font_variant(size=30), fill='white')
    y = 58 + pad
    for line in title_lines:
        draw.text((pad, y), line, font=serif.font_variant(size=title_size), fill=(20, 20, 20))
        y += int(title_size * 1.25)
    y += 30
    for line in quote_lines:
        width = draw.textlength(line, font=body.font_variant(size=body_size))
        draw.rectangle([pad - 6, y - 4, pad + width + 6, y + body_size + 8], fill=(255, 221, 64))
        draw.text((pad, y), line, font=body.font_variant(size=body_size), fill=(15, 15, 15))
        y += int(body_size * 1.5)
    card = card.rotate(-2.2, expand=True, resample=Image.BICUBIC, fillcolor=(0, 0, 0))
    mask = card.convert('L').point(lambda v: 255 if v > 8 else 0)
    shadow = Image.new('RGBA', card.size, (0, 0, 0, 0))
    shadow.putalpha(mask.filter(ImageFilter.GaussianBlur(14)))
    x0, y0 = (w - card.width) // 2, (h - card.height) // 2 - (h // 12 if vertical else 0)
    canvas.paste((0, 0, 0), (x0 + 18, y0 + 22), shadow.getchannel('A').point(lambda v: v * 0.7))
    canvas.paste(card, (x0, y0), mask)
    rgb = np.asarray(canvas)
    depth = np.zeros((h, w), np.float32)
    depth[y0:y0 + card.height, x0:x0 + card.width] = np.asarray(mask, np.float32) / 255
    return rgb, depth


def _font(paths):
    from PIL import ImageFont
    for path in paths:
        if Path(path).exists():
            return ImageFont.truetype(path, 30)
    return ImageFont.load_default()


def find_quote(text, fact):
    """The sentence of a source that best supports a fact (word overlap), or ''."""
    import re
    words = {w for w in re.findall(r'[a-z]{4,}', fact.lower())}
    best, score = '', 0
    for sentence in re.split(r'(?<=[.!?])\s+', text):
        if 40 <= len(sentence) <= 400:
            hits = len(words & set(re.findall(r'[a-z]{4,}', sentence.lower())))
            if hits > score:
                best, score = sentence.strip(), hits
    return best if score >= 3 else ''


# ---------------- whole film ----------------
SFX_FOR_TRANSITION = {'flash': 'hit', 'glitch': 'glitch', 'whip': 'whoosh', 'dip': 'swell', 'burn': 'boom', 'cut': 'whoosh'}
SFX_FOR_BEAT = {'impact': ['boom', 'braam', 'hit'], 'riser': ['riser'], 'heartbeat': ['heartbeat'],
                'whoosh': ['whoosh'], 'tick': ['tick']}


def assemble(work, beats, output, vertical=True, brand='', speed=1.05, log=print, seed=11, shot_seconds=3.0,
             film=False, title=''):
    """beats: [{narration, big_word, line, pictures|picture, mood, sfx, card?, source_card?}] -> finished MP4."""
    from core import sound
    cv2 = _cv2()
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    depth_cache, voice, cues, moods, shots = {}, [], [], [], []
    cursor, last_move = 0.0, None
    final_vertical = vertical
    if film:  # a calm film: 16:9 frames throughout, longer shots, cuts and dissolves only, no flashes or whooshes
        vertical, shot_seconds = False, max(shot_seconds, 5.0)

    def depth_for(picture):
        if isinstance(picture, np.ndarray):  # the host's own photo
            key = id(picture)
            if key not in depth_cache:
                depth_cache[key] = depth_map(picture)
            return depth_cache[key]
        key = str(picture)
        if key not in depth_cache:
            rgb = cv2.cvtColor(cv2.imread(key), cv2.COLOR_BGR2RGB)
            depth_cache[key] = depth_map(rgb[: int(rgb.shape[0] * 0.94)])
        return depth_cache[key]

    for b, beat in enumerate(beats):
        mood = beat.get('mood') or 'tension'
        beat['start'] = cursor
        if not moods or moods[-1][1] != mood:
            moods.append((cursor, mood))
        if beat.get('card') or beat.get('source_card'):
            speech = np.zeros(int(media.RATE * (beat.get('seconds') or (2.6 if beat.get('source_card') else 2.2))), np.float32)
        else:
            speech = np.concatenate([np.zeros(int(media.RATE * 0.15), np.float32), media.speak(beat['narration'], speed),
                                     np.zeros(int(media.RATE * 0.25), np.float32)])
        frames = max(1, round(len(speech) / media.RATE * FPS))
        speech = np.pad(speech, (0, max(0, round(frames / FPS * media.RATE) - len(speech))))[: round(frames / FPS * media.RATE)]
        voice.append(speech)
        pictures = beat.get('pictures') or [beat['picture']]
        transition = ('dip' if film else rng.choice(TRANSITION_BY_MOOD.get(mood, ['flash', 'whip', 'dip']))) if b else 'dip'
        if b == 0 and not film:
            cues.append((0.0, 'braam'))
        for kind in SFX_FOR_BEAT.get(beat.get('sfx') or '', []) if not film else []:
            cues.append((cursor, rng.choice(SFX_FOR_BEAT[beat['sfx']])))
            break
        if film and beat.get('card'):
            from core import graphics  # HyperFrames motion graphic; the plain ffmpeg card when it cannot be made
            moving = graphics.render(work, b, beat['graphic'], frames / FPS, log) if beat.get('graphic') else None
            if moving:
                shots.append(moving)
            else:
                rgb = film_card(work, b, beat.get('line', ''), beat.get('big_word', ''), beat.get('sub', ''))
                shots.append(shot(work, len(shots), rgb, frames / FPS, False, 'none', 'wide', 'drift', 'dip',
                                  depth=np.full(rgb.shape[:2], 0.5, np.float32), seed=int(rng.integers(1 << 30)), film=True))
            cues.append((cursor, 'swell'))
        elif beat.get('source_card'):
            card = beat['source_card']
            bg = cv2.cvtColor(cv2.imread(str(pictures[0])), cv2.COLOR_BGR2RGB)
            rgb, depth = source_card(bg, card['source'], card['quote'], vertical)
            shots.append(shot(work, len(shots), rgb, frames / FPS, vertical, 'none', 'wide', 'push', 'flash',
                              depth=depth, seed=int(rng.integers(1 << 30)), leak=False))
            cues.append((cursor, 'hit'))
        elif beat.get('card'):
            shots.append(shot(work, len(shots), pictures[0], frames / FPS, vertical, mood, 'wide', 'push', 'dip',
                              media.text_layers(work, b, beat.get('big_word', ''), beat.get('line', ''), vertical, True, brand),
                              depth=depth_for(pictures[0]), seed=int(rng.integers(1 << 30))))
            cues.append((cursor, rng.choice(['boom', 'braam', 'subdrop'])))
        else:
            count = max(1, round(frames / FPS / shot_seconds))
            edges = np.linspace(0, frames, count + 1).round().astype(int)
            for i in range(count):
                picture = pictures[i % len(pictures)]
                framing = 'wide' if i < len(pictures) else ['close', 'detail', 'close', 'wide'][i % 4]
                move = rng.choice([m for m in (FILM_MOVES if film else MOVES) if m != last_move])
                last_move = move
                cut = transition if i == 0 else (rng.choice(['cut', 'cut', 'dip']) if film else
                                                 rng.choice(['cut', 'cut', 'whip', 'flash'] if mood != 'grief' else ['cut', 'dip']))
                text = () if film else media.text_layers(work, b, beat.get('big_word', ''), beat.get('line', ''), vertical,
                                                        False, brand, show_big=(i == 0), fade_line=(i == 0))
                shots.append(shot(work, len(shots), picture, (edges[i + 1] - edges[i]) / FPS, vertical, mood, framing,
                                  move, cut, text, depth=depth_for(picture), seed=int(rng.integers(1 << 30)), film=film))
                if cut != 'cut':  # plain cuts stay silent; only whips, flashes and dips get a sound
                    cues.append((cursor + edges[i] / FPS, SFX_FOR_TRANSITION.get(cut, 'whoosh')))
        cursor += frames / FPS
        if b % 5 == 4:
            log(f'Rendered {b + 1}/{len(beats)} beats ({len(shots)} shots)')
    narration = np.concatenate(voice)
    cues = sound.space_out(sorted(cues), rng)
    audio = work / 'mix.wav'
    media.write_wav(sound.mix(narration, cues, moods, seed), audio)
    listing = work / 'shots.txt'
    listing.write_text(''.join(f"file '{s.name}'\n" for s in shots), encoding='utf-8')
    media.run('-f', 'concat', '-safe', 0, '-i', listing, '-i', audio, '-map', '0:v', '-map', '1:a',
              '-c:v', 'copy', '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-c:a', 'aac', '-b:a', '160k',
              '-ar', '48000', '-movflags', '+faststart', '-shortest', output)
    if film:
        raw = Path(output).with_name('film_raw.mp4')
        Path(output).replace(raw)
        film_finish(work, raw, output, final_vertical, title)
    media.run('-xerror', '-v', 'error', '-i', output, '-f', 'null', '-')
    log(f'{len(shots)} shots, {len(cues)} sound cues, moods: {[m for _, m in moods]}')
    return media.duration(output)


# ---------------- film look (owner, 2026-12-20: like his movie-style documentaries) ----------------
GOLD, CARD_BG = '0xC9A46A', '0x14110F'
FILM_MOVES = ['push', 'pull', 'drift', 'truck_left', 'truck_right']


def film_card(work, index, label, title, sub=''):
    """A chapter card as in his reference films: near-black, a small gold label, a large title, a grey line of
    detail, a thin gold rule with a dot. Text is drawn by ffmpeg, which shapes Devanagari correctly."""
    work = Path(work)
    font = media._local(work, media.FONT)
    regular = media._local(work, os.environ.get('FONT_HINDI_REGULAR', '/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf'))
    regular = regular if (work / regular).exists() else font
    parts = []
    for name, text in (('label', label), ('title', title), ('sub', sub)):
        (work / f'card{index}_{name}.txt').write_text(text or ' ', encoding='utf-8')
    dot = 0.25 + 0.6 * ((index * 37) % 100) / 100
    parts += [f"drawtext=fontfile={regular}:textfile=card{index}_label.txt:expansion=none:fontcolor={GOLD}:fontsize=34:x=300:y=h*0.36",
              f"drawtext=fontfile={regular}:textfile=card{index}_title.txt:expansion=none:fontcolor=0xF2EEE6:fontsize=96:x=296:y=h*0.36+60",
              f"drawtext=fontfile={regular}:textfile=card{index}_sub.txt:expansion=none:fontcolor=0xA49C92:fontsize=36:x=300:y=h*0.36+215",
              f'drawbox=x=300:y=ih*0.36+330:w=iw*0.42:h=2:color={GOLD}@0.7:t=fill',
              f'drawbox=x=300+iw*0.42*{dot:.2f}-6:y=ih*0.36+318:w=12:h=12:color={GOLD}:t=fill',
              'vignette=PI/3.2']
    out = work / f'card{index:04d}.png'
    media.run('-f', 'lavfi', '-i', f'color=c={CARD_BG}:s=1920x1080:d=1', '-frames:v', 1, '-vf', ','.join(parts),
              out.name, cwd=work)
    cv2 = _cv2()
    return cv2.cvtColor(cv2.imread(str(out)), cv2.COLOR_BGR2RGB)


def title_script(title, top=480, font='Noto Sans Devanagari'):
    """The Short's title as a subtitle file: it wraps inside the frame and, unlike drawtext, takes Latin letters
    from another installed font when the Hindi one lacks them (titles mix both scripts)."""
    text = ' '.join(re.sub(r'[{}\\]', '', title or '').split())
    size = 64 if len(text) <= 45 else 56 if len(text) <= 75 else 48
    return ('[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 0\n\n[V4+ Styles]\n'
            'Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, '
            'Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n'
            f'Style: T,{font},{size},&H00FFFFFF,&H64000000,&H64000000,-1,1,3,0,5,80,80,0,1\n\n[Events]\n'
            'Format: Layer, Start, End, Style, Text\n'
            f'Dialogue: 0,0:00:00.00,9:00:00.00,T,{{\\pos(540,{top})}}{text}\n')


def film_finish(work, video, output, vertical, title='', tag='नाट्य रूपांतरण'):
    """Letterbox bars and the dramatisation tag (16:9); for a Short, the 16:9 film in the middle of a blurred copy
    of itself with the title above, the way his reference Shorts look."""
    work = Path(work)
    font = media._local(work, media.FONT)
    (work / 'film_tag.txt').write_text(tag, encoding='utf-8')
    (work / 'film_title.ass').write_text(title_script(title), encoding='utf-8')
    bars = 'drawbox=x=0:y=0:w=iw:h=ih*0.115:color=black:t=fill,drawbox=x=0:y=ih*0.885:w=iw:h=ih*0.115:color=black:t=fill'
    tag_text = (f"drawtext=fontfile={font}:textfile=film_tag.txt:expansion=none:fontcolor=white@0.85:fontsize=26:"
                "x=w-tw-40:y=h*0.115+24:box=1:boxcolor=black@0.45:boxborderw=8")
    if not vertical:
        vf = f'{bars},{tag_text}'
    else:
        vf = (f'split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=30:2,'
              f'eq=brightness=-0.18[bg];[b]scale=1080:-2,{bars},{tag_text}[fg];[bg][fg]overlay=0:(H-h)/2,'
              'ass=film_title.ass')
    media.run('-i', Path(video).resolve(), '-filter_complex', vf + '[v]', '-map', '[v]', '-map', '0:a',
              '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-pix_fmt', 'yuv420p', '-c:a', 'copy',
              '-movflags', '+faststart', Path(output).resolve(), cwd=work)
    return output
