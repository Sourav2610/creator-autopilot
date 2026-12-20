"""Text-doodle reels: the poem is hand-written on paper (or a dark slate) in time with the voice, word by word,
and small hand-drawn doodles (underline, circle, heart, star, moon, arrow, spiral) are sketched around it.

No people, no AI video and no GPU: everything is drawn here, so it never stops on a quota.
Devanagari is shaped by FFmpeg's drawtext (HarfBuzz) into a white-on-black mask per row; Python reveals that
mask left to right like a pen (one word per its share of the spoken line), adds the doodles with a light
hand-drawn wobble that "boils" a little every few frames, and pipes the frames to FFmpeg with the audio.
"""
import math
import subprocess
from pathlib import Path
from urllib.request import urlopen

import numpy as np
from PIL import Image, ImageDraw

W, H, FPS = 1080, 1920, 25
FONTS = {
    'hand': 'https://github.com/google/fonts/raw/main/ofl/kalam/Kalam-Bold.ttf',
    'latin': 'https://github.com/google/fonts/raw/main/ofl/caveat/Caveat%5Bwght%5D.ttf',
}
PALETTES = {
    'paper': {'bg': (237, 228, 208), 'ink': (38, 36, 40), 'accent': (178, 38, 30), 'rule': (176, 196, 214),
              'margin': (214, 120, 120)},
    'night': {'bg': (20, 19, 24), 'ink': (241, 236, 226), 'accent': (232, 86, 76), 'rule': None, 'margin': None},
}
DOODLES = ['underline', 'circle', 'heart', 'star', 'moon', 'arrow', 'spiral', 'sparkle']


def font(work, kind, log=print):
    target = Path(work) / f'font_{kind}.ttf'
    if not target.exists():
        with urlopen(FONTS[kind], timeout=60) as response:
            target.write_bytes(response.read())
    return target.name


def _mask(text, work, font_name, size, name):
    """White-on-black picture of one row of text, cropped to the ink; FFmpeg shapes the Devanagari."""
    work = Path(work)
    (work / f'{name}.txt').write_text(text, encoding='utf-8')
    subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', '-f', 'lavfi', '-i',
                    f'color=c=black:s=2400x{int(size * 2.2)}', '-vf',
                    f'drawtext=fontfile={font_name}:textfile={name}.txt:expansion=none:fontcolor=white:'
                    f'fontsize={size}:x=40:y={int(size * 0.45)}', '-frames:v', '1', f'{name}.png'],
                   check=True, cwd=work)
    picture = Image.open(work / f'{name}.png').convert('L')
    box = picture.getbbox() or (0, 0, 1, 1)
    return picture.crop((box[0], 0, box[2], picture.height)), box


def _rows(line, work, font_name, size, width):
    """Split a line into one or two rows that fit `width`; returns the size used and per-row words."""
    words = line.split()
    while True:
        whole, _ = _mask(line, work, font_name, size, 'measure')
        if whole.width <= width:
            return size, [words]
        if size > 128:
            size = int(size * 0.94)
            continue
        best = None
        for cut in range(1, len(words)):
            a, _ = _mask(' '.join(words[:cut]), work, font_name, size, 'measure')
            b, _ = _mask(' '.join(words[cut:]), work, font_name, size, 'measure')
            widest = max(a.width, b.width)
            if best is None or widest < best[0]:
                best = (widest, cut)
        if best and best[0] <= width:
            return size, [words[:best[1]], words[best[1]:]]
        size = int(size * 0.92)
        if size < 70:
            return size, [words[:best[1]], words[best[1]:]] if best else [words]


def _paper(palette, seed):
    rng = np.random.default_rng(seed)
    base = np.ones((H, W, 3), np.float32) * np.array(palette['bg'], np.float32)
    grain = rng.normal(0, 5 if palette['rule'] else 3, (H // 4, W // 4)).astype(np.float32)
    grain = np.array(Image.fromarray(grain).resize((W, H), Image.BILINEAR))
    base += grain[..., None]
    yy, xx = np.mgrid[0:H, 0:W]
    vignette = 1 - 0.22 * (((xx - W / 2) / (W / 1.2)) ** 2 + ((yy - H / 2) / (H / 1.2)) ** 2)
    base *= vignette[..., None]
    paper = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(paper, 'RGBA')
    if palette['rule']:
        for y in range(260, H - 160, 74):
            draw.line([(0, y), (W, y)], fill=palette['rule'] + (70,), width=2)
        draw.line([(118, 0), (118, H)], fill=palette['margin'] + (90,), width=3)
    return paper


def _wobble(points, seed, amount=3.0):
    rng = np.random.default_rng(seed)
    points = np.array(points, np.float32)
    noise = rng.normal(0, amount, points.shape)
    kernel = np.ones(5) / 5
    for axis in (0, 1):
        noise[:, axis] = np.convolve(noise[:, axis], kernel, mode='same')
    return points + noise


def _shape(kind, box, rng):
    """Points of a hand-drawn doodle around/near box (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = box
    cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    t = np.linspace(0, 1, 90)
    side = 1 if rng.random() < 0.5 else -1
    near = (x1 - 60 if side > 0 else x0 + 60, y0 - 150)
    near = (min(max(near[0], 130), W - 130), max(near[1], 200))
    if kind == 'underline':
        return np.stack([x0 - 10 + (w + 20) * t, y1 + 22 + 9 * np.sin(t * 9 * math.pi)], 1)
    if kind == 'circle':
        a = 2 * math.pi * (t * 1.12) + 0.6
        return np.stack([cx + (w / 2 + 34) * np.cos(a), cy + (h / 2 + 26) * np.sin(a)], 1)
    if kind == 'heart':
        a = 2 * math.pi * t
        hx = 16 * np.sin(a) ** 3
        hy = -(13 * np.cos(a) - 5 * np.cos(2 * a) - 2 * np.cos(3 * a) - np.cos(4 * a))
        return np.stack([near[0] + hx * 5.0, near[1] + hy * 5.0], 1)
    if kind == 'star':
        a = np.linspace(-math.pi / 2, -math.pi / 2 + 4 * math.pi, 6)
        p = np.stack([near[0] + 80 * np.cos(a), near[1] + 80 * np.sin(a)], 1)
        return np.concatenate([np.linspace(p[i], p[i + 1], 15) for i in range(5)])
    if kind == 'moon':
        a = np.linspace(0.35 * math.pi, 1.65 * math.pi, 45)
        outer = np.stack([near[0] + 80 * np.cos(a), near[1] + 80 * np.sin(a)], 1)
        inner = np.stack([near[0] + 32 + 62 * np.cos(a[::-1]), near[1] + 55 * np.sin(a[::-1])], 1)
        return np.concatenate([outer, inner])
    if kind == 'arrow':
        start = np.array([x1 + 40 if side > 0 else x0 - 40, y1 + 120.0])
        end = np.array([cx + side * w * 0.25, y1 + 30.0])
        body = np.stack([np.linspace(start[0], end[0], 60), np.linspace(start[1], end[1], 60)
                         + 30 * np.sin(np.linspace(0, math.pi, 60))], 1)
        d = (end - body[-6]) / (np.linalg.norm(end - body[-6]) + 1e-6)
        n = np.array([-d[1], d[0]])
        head = [end - 32 * d + 18 * n, end, end - 32 * d - 18 * n]
        return np.concatenate([body, np.linspace(head[0], head[1], 15), np.linspace(head[1], head[2], 15)])
    if kind == 'spiral':
        a = np.linspace(0, 5 * math.pi, 90)
        return np.stack([near[0] + 5.5 * a * np.cos(a), near[1] + 5.5 * a * np.sin(a)], 1)
    # sparkle: three small crosses
    pts = []
    for i, (dx, dy) in enumerate([(0, 0), (60, 40), (-40, 60)]):
        px, py, s = near[0] + dx * 1.6, near[1] + dy * 1.6, 34 - i * 8
        pts += list(np.linspace((px - s, py), (px + s, py), 8)) + list(np.linspace((px, py - s), (px, py + s), 8))
    return np.array(pts)


def _stroke(draw, points, progress, color, width):
    count = max(2, int(len(points) * min(1.0, progress)))
    path = [tuple(p) for p in points[:count]]
    draw.line(path, fill=color, width=width, joint='curve')
    return path[-1]


def render(lines, timings, total, audio, output, work, mood='sad', title='', handle='', seed=1, log=print, icons=None,
           speakers=None, loudness=None):
    """Render the reel to `output` (MP4 with `audio`); lines[i] is spoken at timings[i] = (start, seconds)."""
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    palette = PALETTES['night' if str(mood).lower() in ('sad', 'tanhai', 'judaai', 'bewafai', 'dard') and seed % 2
                       else 'paper']
    hand = font(work, 'hand', log)
    latin = font(work, 'latin', log)
    paper = _paper(palette, seed)
    from core import doodle_icons
    pictures = doodle_icons.pick(lines, icons, mood)  # a living picture under every line, matching its words
    log(f'Doodle pictures: {", ".join(p or "-" for p in pictures)}')
    # Two friends on screen when the reel has a second voice: whoever speaks moves his mouth and hands.
    duo = bool(speakers) and 'friend' in speakers
    speakers = list(speakers or ['main'] * len(lines))
    # Per line: rows of text masks, where each word ends (for the pen), the doodle and its timing.
    plan = []
    for index, (line, (start, seconds)) in enumerate(zip(lines, timings)):
        size, rows = _rows(line, work, hand, 156, W * 0.82)
        masks, ends, y = [], [], 0
        heights = []
        for r, words in enumerate(rows):
            mask, _ = _mask(' '.join(words), work, hand, size, f'row{index}_{r}')
            edges = []
            for k in range(1, len(words) + 1):  # where each word ends, measured on the shaped text
                part, _ = _mask(' '.join(words[:k]), work, hand, size, 'measure')
                edges.append(min(part.width, mask.width))
            masks.append(mask)
            ends.append(edges)
            heights.append(mask.height)
        block = sum(heights) - (len(rows) - 1) * int(size * 0.55)
        top = int(H * 0.40 - block / 2)
        placed = []
        for r, mask in enumerate(masks):
            x = int((W - mask.width) / 2)
            placed.append((mask, x, top + y, ends[r], rows[r]))
            y += mask.height - int(size * 0.55)
        weights = [len(w) + 2 for words in rows for w in words]
        finish = timings[index + 1][0] - 0.25 if index + 1 < len(timings) else total
        kind = ('underline', 'circle')[(seed + index) % 2]  # a pen mark on the last word; the picture says the rest
        x0 = min(p[1] for p in placed)
        x1 = max(p[1] + p[0].width for p in placed)
        # the pen mark goes on the word that matters (the picture's word, else the weightiest), never on "ने"/"है"
        mark = doodle_icons.key_word(line, pictures[index])
        row_mask, row_x, row_y, row_ends, row_words = placed[0]
        for candidate in placed:
            if mark < len(candidate[4]):
                row_mask, row_x, row_y, row_ends, row_words = candidate
                break
            mark -= len(candidate[4])
        word_x0 = row_x + (row_ends[mark - 1] + 12 if mark > 0 else 0)
        word_x1 = row_x + row_ends[mark]
        ink = row_mask.getbbox() or (0, 0, row_mask.width, row_mask.height)
        target = (word_x0, row_y + ink[1], word_x1, row_y + ink[3]) if kind in ('underline', 'circle') \
            else (x0, top + int(size * 0.35), x1, top + block - int(size * 0.5))
        plan.append({'placed': placed, 'weights': weights, 'start': start, 'seconds': seconds, 'finish': finish,
                     'kind': kind, 'points': _shape(kind, target, rng), 'seed': seed * 100 + index,
                     'picture': pictures[index], 'bottom': top + block,
                     'who': 1 if index < len(speakers) and speakers[index] == 'friend' else 0})
    title_mask = None
    if title and timings and timings[0][0] > 1.5:  # the title, as large as fits inside the frame
        title_size = 230
        while True:
            title_mask = _mask(title, work, hand, title_size, 'title')[0]
            if title_mask.width <= W * 0.84 or title_size <= 90:
                break
            title_size = int(title_size * 0.9)
    handle_mask = _mask(handle, work, latin, 60, 'handle')[0] if handle else None
    frames = int(math.ceil(total * FPS))
    process = subprocess.Popen(
        ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
         '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-i', str(Path(audio).resolve()),
         '-t', f'{total:.2f}', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p',
         '-c:a', 'aac', '-b:a', '160k', '-ar', '48000', '-af', 'loudnorm=I=-14:TP=-1.5',
         '-movflags', '+faststart', '-shortest', str(Path(output).resolve())],
        stdin=subprocess.PIPE)
    ink = Image.new('RGB', (W, H), palette['ink'])
    friend_ink = Image.new('RGB', (W, H), doodle_icons.FRIENDS[1]['shirt'])  # the friend's words in his shirt colour
    try:
        for f in range(frames):
            t = f / FPS
            boil = f // 4  # stop-motion: the hand-drawn parts shift a hair every 4 frames
            jitter = ((boil * 7) % 3 - 1, (boil * 5) % 3 - 1)
            frame = paper.copy() if not jitter[0] else Image.fromarray(np.roll(np.asarray(paper), jitter, (0, 1)))
            draw = ImageDraw.Draw(frame)
            if title_mask is not None and t < timings[0][0] - 0.2:
                progress = min(1.0, t / 1.6)
                fade = min(1.0, (timings[0][0] - 0.2 - t) / 0.4)
                show = title_mask.crop((0, 0, max(1, int(title_mask.width * progress)), title_mask.height))
                alpha = show.point(lambda v: int(v * fade))
                tx, ty = int((W - title_mask.width) / 2), int(H * 0.36)
                frame.paste(Image.new('RGB', show.size, palette['accent']), (tx, ty), alpha)
                if progress >= 1:
                    ink_box = title_mask.getbbox() or (0, 0, title_mask.width, title_mask.height)
                    under = _wobble(_shape('underline', (tx, ty + ink_box[1], tx + title_mask.width, ty + ink_box[3]), rng), boil)
                    _stroke(draw, under, min(1.0, (t - 1.6) / 0.6) * fade, palette['ink'], 6)
            for item in plan:
                if not (item['start'] - 0.05 <= t < item['finish'] + 0.35):
                    continue
                fade = 1.0 if t < item['finish'] else max(0.0, 1 - (t - item['finish']) / 0.35)
                written = min(1.0, max(0.0, (t - item['start'] + 0.15) / max(0.35, item['seconds'] * 0.75)))
                # Share of each word in the line's time, by its length; the pen reaches a word's end on time.
                cumulative = np.cumsum(item['weights']) / sum(item['weights'])
                pen = None
                done_words = 0
                for mask, x, y, ends, _ in item['placed']:
                    shown = 0
                    for k, end in enumerate(ends):
                        lo = cumulative[done_words - 1] if done_words else 0.0
                        hi = cumulative[done_words]
                        begin = ends[k - 1] if k else 0
                        if written >= hi:
                            shown = end
                        elif written > lo:
                            shown = int(begin + (end - begin) * (written - lo) / (hi - lo))
                            pen = (x + shown, y + int(mask.height * 0.55))
                        done_words += 1
                    if shown <= 0:
                        continue
                    part = mask.crop((0, 0, shown, mask.height))
                    alpha = part if fade >= 1 else part.point(lambda v: int(v * fade))
                    frame.paste((friend_ink if item['who'] else ink).crop((0, 0) + part.size), (x, y), alpha)
                if pen and fade >= 1:
                    draw.ellipse([pen[0] - 7, pen[1] - 7, pen[0] + 7, pen[1] + 7], fill=palette['accent'])
                appear = t - (item['start'] + 0.25)
                if appear > 0 and item['picture']:
                    centre_y = max(item['bottom'] + 380, int(H * 0.64))
                    where, size = ((W / 2, max(item['bottom'] + 150, int(H * 0.575))), 120) if duo else \
                        ((W / 2, min(centre_y, int(H * 0.68))), 235)
                    doodle_icons.draw(frame, item['picture'], where, size, appear,
                                      appear / 1.3, fade, palette,
                                      wobble=lambda pts, k=item['seed'] + boil: _wobble(pts, k, 0.012))
                    draw = ImageDraw.Draw(frame)
                drawn = (t - (item['start'] + item['seconds'] * 0.85)) / 0.8
                if drawn > 0 and fade > 0.05:
                    color = tuple(int(c * fade + b * (1 - fade)) for c, b in zip(palette['accent'], palette['bg']))
                    end_point = _stroke(draw, _wobble(item['points'], item['seed'] + boil), drawn, color, 9)
                    if drawn < 1:
                        draw.ellipse([end_point[0] - 6, end_point[1] - 6, end_point[0] + 6, end_point[1] + 6],
                                     fill=color)
            if duo:
                level = float(loudness[min(f, len(loudness) - 1)]) if loudness is not None and len(loudness) else 0.5
                speaking = next((p['who'] for p in plan if p['start'] - 0.05 <= t < p['start'] + p['seconds'] + 0.1), None)
                for who, x in ((0, W * 0.3), (1, W * 0.7)):
                    talk = level if speaking == who else 0.0
                    doodle_icons.draw_friend(frame, who, (x, H * 0.705), 128, t, talk, speaking not in (None, who),
                                             palette)
                draw = ImageDraw.Draw(frame)
            if handle_mask is not None:
                hx, hy = int((W - handle_mask.width) / 2), int(H * 0.90)
                frame.paste(Image.new('RGB', handle_mask.size, palette['ink']), (hx, hy),
                            handle_mask.point(lambda v: int(v * 0.7)))
            if f < 12:  # fade in from the paper colour
                frame = Image.blend(Image.new('RGB', (W, H), palette['bg']), frame, f / 12)
            process.stdin.write(frame.tobytes())
    finally:
        process.stdin.close()
        process.wait()
    if process.returncode:
        raise RuntimeError(f'ffmpeg failed ({process.returncode})')
    log(f'Doodle reel rendered: {frames} frames, {palette is PALETTES["night"] and "night" or "paper"} style')
    return Path(output)
