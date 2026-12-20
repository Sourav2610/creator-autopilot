"""Voice, images, sound design and rendering for every video the system makes.

All tools are free: Kokoro (open Hindi voice) on the runner, AI images from a fallback
chain (Cloudflare Workers AI -> Hugging Face -> Pollinations -> generated backdrop),
synthesised sound effects and FFmpeg for the edit.
"""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import time
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
import wave

import numpy as np

RATE, FPS = 24000, 30
FONT = os.environ.get('FONT_HINDI', '/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf')
FONT_LATIN = os.environ.get('FONT_LATIN', '/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf')
ACCENTS = ['0xFFD23F', '0xFF4040', '0xFFFFFF', '0x4FC3F7']


def run(*args, cwd=None):
    subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', *map(str, args)],
                   check=True, cwd=cwd)


def duration(path):
    out = subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                   '-of', 'default=nw=1:nk=1', str(path)])
    return float(out)


# ---------------- voice ----------------
_VOICE = None


def narrator():
    global _VOICE
    if _VOICE is None:
        import torch
        from huggingface_hub import hf_hub_download
        from kokoro import KModel, KPipeline
        repo, revision = 'hexgrad/Kokoro-82M', 'f3ff3571791e39611d31c381e3a41a3af07b4987'
        files = {name: hf_hub_download(repo, name, revision=revision)
                 for name in ('config.json', 'kokoro-v1_0.pth', 'voices/hm_omega.pt')}
        torch.set_num_threads(4)
        model = KModel(repo_id=repo, config=files['config.json'], model=files['kokoro-v1_0.pth']).eval()
        pack = torch.load(files['voices/hm_omega.pt'], map_location='cpu', weights_only=True)
        _VOICE = (KPipeline(lang_code='h', repo_id=repo, model=model, device='cpu'), pack)
    return _VOICE


EDGE_VOICE = os.environ.get('NARRATOR_VOICE', 'hi-IN-MadhurNeural')
# A deeper, warmer, slightly compressed narrator: the documentary "trailer" voice.
VOICE_COLOUR = ('highpass=f=70,bass=g=4:f=120,treble=g=1.5:f=6000,'
                'acompressor=threshold=0.1:ratio=3:attack=5:release=150:makeup=2')


def _edge(text, speed):
    """Microsoft's free neural Hindi narrator: fluent, no stumbling, reads digits like 1971 correctly."""
    import asyncio
    import tempfile
    import edge_tts
    with tempfile.TemporaryDirectory() as folder:
        mp3, wav = Path(folder) / 'v.mp3', Path(folder) / 'v.wav'
        rate = f'{round((speed - 1) * 100):+d}%'
        for attempt in range(3):
            try:
                asyncio.run(edge_tts.Communicate(text, EDGE_VOICE, rate=rate, pitch='-6Hz').save(str(mp3)))
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(3 * (attempt + 1))
        run('-i', mp3, '-af', VOICE_COLOUR, '-ac', 1, '-ar', RATE, '-c:a', 'pcm_s16le', wav)
        with wave.open(str(wav)) as handle:
            return np.frombuffer(handle.readframes(handle.getnframes()), np.int16).astype(np.float32) / 32768


def _kokoro(text, speed):
    from core.hindi_numbers import spell
    pipeline, pack = narrator()
    return np.concatenate([result.audio.numpy() for result in pipeline(spell(text), voice=pack, speed=speed)])


_EDGE_DOWN = False


def speak(text, speed=1.05):
    """Hindi narration; the Edge voice first, the open Kokoro voice if Edge is unreachable."""
    global _EDGE_DOWN
    audio = None
    if not _EDGE_DOWN:
        try:
            audio = _edge(text, speed)
        except Exception as error:
            _EDGE_DOWN = True
            print(f'Edge voice unavailable ({error!r}); using Kokoro', flush=True)
    if audio is None or not audio.size:
        audio = _kokoro(text, speed)
    active = np.flatnonzero(np.abs(audio) > 0.006)
    if active.size:
        audio = audio[max(0, active[0] - 300):active[-1] + 900]
    return (audio / max(1e-6, np.max(np.abs(audio))) * 0.9).astype(np.float32)


# ---------------- images ----------------
def _http(request, timeout):
    """Fetch bytes; on an HTTP error keep the server's explanation for the log."""
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.read()
    except HTTPError as error:
        raise RuntimeError(f'HTTP {error.code}: {error.read(300).decode("utf-8", "replace")}') from None


def _worker(prompt, seed):
    """Workers AI through our own Worker (FLUX schnell, then SDXL lightning)."""
    url, secret = os.environ.get('WORKER_URL', '').strip().rstrip('/'), os.environ.get('WORKER_SECRET', '').strip()
    if not url or not secret:
        raise RuntimeError('no Worker address')
    return _http(Request(f'{url}/image', data=json.dumps({'prompt': prompt[:2000], 'seed': seed}).encode(), method='POST',
                         headers={'Authorization': f'Bearer {secret}', 'Content-Type': 'application/json',
                                  'User-Agent': 'creator-autopilot/1.0'}), 90)


def _gemini(prompt, seed):
    key = os.environ.get('GEMINI_API_KEY', '').strip()
    if not key:
        raise RuntimeError('no Gemini key')
    body = {'contents': [{'parts': [{'text': prompt}]}], 'generationConfig': {'responseModalities': ['IMAGE']}}
    reply = json.loads(_http(Request(
        'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-image:generateContent',
        data=json.dumps(body).encode(), method='POST',
        headers={'x-goog-api-key': key, 'Content-Type': 'application/json'}), 90))
    for part in ((reply.get('candidates') or [{}])[0].get('content') or {}).get('parts') or []:
        if part.get('inlineData', {}).get('data'):
            return base64.b64decode(part['inlineData']['data'])
    raise RuntimeError('Gemini returned no image')


def _cloudflare(prompt, seed):
    account, token = os.environ.get('CLOUDFLARE_ACCOUNT_ID', '').strip(), os.environ.get('CLOUDFLARE_AI_TOKEN', '').strip()
    if not account or not token:
        raise RuntimeError('no Cloudflare AI credentials')
    raw = _http(Request(f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/black-forest-labs/flux-1-schnell',
                        data=json.dumps({'prompt': prompt[:2000], 'steps': 8}).encode(), method='POST',
                        headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}), 60)
    return base64.b64decode(json.loads(raw)['result']['image'])


_LAST_POLLINATIONS = [0.0]


def _pollinations(prompt, seed, width=768, height=1344):
    wait = 47 - (time.time() - _LAST_POLLINATIONS[0])  # free tier: one picture per 45 s per network
    if wait > 0:
        time.sleep(wait)
    _LAST_POLLINATIONS[0] = time.time()
    url = (f'https://image.pollinations.ai/prompt/{quote(prompt[:900])}'
           f'?width={width}&height={height}&nologo=true&seed={seed}&model=flux&referrer=creator-autopilot')
    return _http(Request(url, headers={'User-Agent': 'creator-autopilot/1.0'}), 120)


IMAGE_CHAIN = [_worker, _cloudflare, _gemini, _pollinations]
_IMAGE_POOL = ThreadPoolExecutor(max_workers=3)
IMAGE_DEADLINE = 170  # seconds for one picture, whatever the provider does
_BROKEN = {}  # provider -> failures this run; after two in a row it is skipped (circuit breaker)


def image(prompt, path, vertical=True, style='cinematic film still, dramatic lighting, high detail, 35mm, moody color grade'):
    """Create one image at `path`; never fails (falls back to a generated backdrop)."""
    path = Path(path)
    full = f'{prompt}. {style}. {"vertical 9:16 composition" if vertical else "wide 16:9 composition"}, no text, no watermark'
    seed = int(hashlib.sha1(full.encode()).hexdigest()[:8], 16) % 2_000_000
    for maker in IMAGE_CHAIN:
        name = maker.__name__.strip('_')
        if _BROKEN.get(name, 0) >= 2:
            continue
        for attempt in range(2):
            started = time.time()
            try:
                args = (full, seed) if maker is not _pollinations else (
                    full, seed, *((768, 1440) if vertical else (1344, 824)))
                data = _IMAGE_POOL.submit(maker, *args).result(timeout=IMAGE_DEADLINE)
                if len(data) < 8000 or data[:2] not in (b'\xff\xd8', b'\x89P', b'RI'):
                    raise RuntimeError('not an image')
                path.write_bytes(data)
                if maker is _pollinations:  # the free tier stamps a logo in the bottom-right corner: cut it off
                    from PIL import Image
                    with Image.open(path) as picture:
                        w, h = picture.size
                        picture.convert('RGB').crop((0, 0, w, int(h * 0.93))).save(path.with_suffix('.jpg'), quality=95)
                    if path.suffix.lower() != '.jpg':
                        path.with_suffix('.jpg').replace(path)
                _BROKEN[name] = 0
                print(f'image {path.name}: {name} in {time.time() - started:.0f}s', flush=True)
                return name
            except Exception as error:
                _BROKEN[name] = _BROKEN.get(name, 0) + 1
                print(f'image {name} attempt {attempt + 1} failed after {time.time() - started:.0f}s: {str(error)[:150]}',
                      flush=True)
                if _BROKEN[name] >= 2:
                    break
                time.sleep(3)
    w, h = (1080, 1920) if vertical else (1920, 1080)
    run('-f', 'lavfi', '-i', f'gradients=s={w}x{h}:c0=0x0b0f1a:c1=0x3a0d0d:x0=0:y0=0:x1={w}:y1={h}:seed={seed}',
        '-frames:v', 1, str(path.with_suffix('.png')))
    path.with_suffix('.png').replace(path)
    return 'backdrop'


# ---------------- sound ----------------
def sfx(kind, seconds=1.6):
    t = np.arange(int(RATE * seconds)) / RATE
    noise = np.random.default_rng(len(kind)).standard_normal(t.size)
    if kind == 'whoosh':
        env = np.exp(-((t - 0.35) ** 2) / 0.02)
        return 0.22 * env * np.convolve(noise, np.ones(30) / 30, 'same')
    if kind == 'impact':
        return (0.55 * np.sin(2 * np.pi * (60 * t - 25 * t * t)) * np.exp(-t * 6)
                + 0.12 * noise * np.exp(-t * 30))
    if kind == 'riser':
        env = np.clip(t / seconds, 0, 1) ** 2
        return 0.16 * env * (np.sin(2 * np.pi * (200 + 600 * t / seconds) * t) * 0.5
                             + np.convolve(noise, np.ones(8) / 8, 'same'))
    if kind == 'heartbeat':
        beat = lambda start: np.where(t > start, np.sin(2 * np.pi * 48 * (t - start)) * np.exp(-(t - start) * 14), 0)
        return 0.5 * (beat(0.0) + 0.7 * beat(0.28) + beat(0.85) + 0.7 * beat(1.13))
    return np.zeros(t.size)


def drone(seconds, seed=7):
    t = np.arange(int(RATE * seconds)) / RATE
    rng = np.random.default_rng(seed)
    base = rng.choice([43.65, 49.0, 55.0])
    pad = (np.sin(2 * np.pi * base * t) + 0.5 * np.sin(2 * np.pi * base * 1.5 * t + 1)
           + 0.3 * np.sin(2 * np.pi * base * 2.01 * t)) * (0.6 + 0.4 * np.sin(2 * np.pi * t / 9))
    hiss = np.convolve(rng.standard_normal(t.size), np.ones(200) / 200, 'same')
    return (0.045 * pad + 0.02 * hiss).astype(np.float32)


def write_wav(samples, path):
    samples = np.clip(samples / max(1.0, np.max(np.abs(samples)) / 0.95), -1, 1)
    with wave.open(str(path), 'wb') as handle:
        handle.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
        handle.writeframes((samples * 32767).astype('<i2').tobytes())



def read_wav(path):
    """Mono 16-bit wav (as write_wav makes, or ffmpeg with -ac 1) as float32 samples."""
    with wave.open(str(path), 'rb') as handle:
        data = np.frombuffer(handle.readframes(handle.getnframes()), '<i2').astype(np.float32) / 32767
    return data


# ---------------- edit ----------------
MOTIONS = [
    ("1+0.13*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),           # slow push in
    ("1.13-0.13*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),        # pull out
    ("1.14", "(iw-iw/zoom)*on/{n}", "ih/2-(ih/zoom/2)"),                  # pan left to right
    ("1.14", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*(1-on/{n})"),              # tilt up
    ("1+0.08*on/{n}", "(iw-iw/zoom)*(1-on/{n})", "(ih-ih/zoom)*0.3"),     # drift
    # Film camera moves, eased in and out like a real rig (no sudden start or stop):
    ("1+0.18*(0.5-0.5*cos(PI*on/{n}))", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*0.42"),                     # dolly in
    ("1.06+0.1*on/{n}", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*(0.5+0.5*cos(PI*on/{n}))"),                # crane up
    ("1.18-0.1*(0.5-0.5*cos(PI*on/{n}))", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*(0.5-0.5*cos(PI*on/{n}))"),  # crane down reveal
    ("1.1+0.05*on/{n}", "(iw-iw/zoom)*(0.5-0.5*cos(PI*on/{n}))", "ih/2-(ih/zoom/2)"),                # truck sideways
]


def camera(frames, size, index, moves=None):
    """A zoompan filter for one of the camera moves, chosen by index (from `moves`, a list of MOTIONS positions)."""
    pick = MOTIONS[moves[index % len(moves)]] if moves else MOTIONS[index % len(MOTIONS)]
    z, x, y = (m.format(n=max(1, frames)) for m in pick)
    return f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={size}:fps={FPS}"


def _local(work, source):
    """drawtext reads files relative to the work folder, so filter strings never hold drive colons."""
    source = Path(source)
    target = work / f'font_{source.name}'
    if not target.exists():
        shutil.copyfile(source, target)
    return target.name


def text_width(text, font_path, size):
    """Pixel width of one line; Pillow when present, else a safe per-character estimate."""
    try:
        from PIL import ImageFont
        return ImageFont.truetype(str(font_path), int(size)).getlength(text)
    except Exception:
        return len(text) * size * 0.62


def fit_text(text, font_path, max_width, size, min_size, max_lines=1):
    """Wrap and shrink text until every line fits max_width. Returns (lines, size)."""
    words = text.split()
    size = int(size)
    while True:
        lines, current = [], ''
        for word in words:
            trial = f'{current} {word}'.strip()
            if current and text_width(trial, font_path, size) > max_width:
                lines.append(current)
                current = word
            else:
                current = trial
        if current:
            lines.append(current)
        if len(lines) > max_lines and size <= min_size:
            lines = lines[:max_lines - 1] + [' '.join(lines[max_lines - 1:])]
        widest = max((text_width(line, font_path, size) for line in lines), default=0)
        if len(lines) <= max_lines and (widest <= max_width or size <= min_size):
            if widest > max_width:  # still too wide at the smallest size: shrink until it fits
                size = max(10, int(size * max_width / widest))
            return lines, size
        size = max(min_size, int(size * 0.92))


def _text_file(work, name, text):
    (work / name).write_text(text, encoding='utf-8')
    return name


def text_layers(work, index, big, line, vertical=True, card=False, brand='', show_big=True, fade_line=True):
    """drawtext filters for one shot: kinetic big word, caption and channel name, always inside the frame."""
    work = Path(work)
    font, font_latin = _local(work, FONT), _local(work, FONT_LATIN)
    w, h = (1080, 1920) if vertical else (1920, 1080)
    accent = ACCENTS[index % len(ACCENTS)]
    safe = w * (0.82 if vertical else 0.86)
    big_lines, big_size = fit_text(big or '', work / font, safe, round(h / (8.5 if vertical else 7.5)),
                                   round(h / 22), max_lines=2)
    line_lines, line_size = fit_text(line or '', work / font, safe, round(h / (30 if vertical else 24)),
                                     round(h / 48), max_lines=2)
    filters = []

    def lines_at(lines, size, centre, style, name, scale='1'):
        """One drawtext per line at a fixed pitch, so lines never collide whatever the font."""
        pitch = round(size * 1.3)
        first = centre - pitch * (len(lines) - 1) / 2
        out = []
        for row, text in enumerate(lines):
            if not text:
                continue
            file = _text_file(work, f'{name}{index}_{row}.txt', text)
            out.append(f"drawtext=fontfile={font}:textfile={file}:expansion=none:fontsize='{size}*{scale}':"
                       f"x=(w-tw)/2:y={round(first + row * pitch)}-th/2:{style}")
        return out

    if card:
        size = min(big_size, round(h / 12))
        filters += lines_at(big_lines, size, h / 2, f"fontcolor={accent}:borderw=4:bordercolor=black@0.7:"
                            f"alpha='min(1,t/0.35)'", 'big')
        filters += lines_at(line_lines, line_size, h * 0.62, "fontcolor=white:borderw=3:bordercolor=black@0.8:"
                            "alpha='if(lt(t,0.3),0,min(1,(t-0.3)/0.3))'", 'line')
    else:
        if show_big:
            filters += lines_at(big_lines, big_size, h * (0.27 if vertical else 0.2),
                                f"fontcolor={accent}:borderw=5:bordercolor=black@0.75:shadowcolor=black@0.6:"
                                f"shadowx=6:shadowy=6:alpha='min(1,t/0.18)'", 'big', scale='min(1,0.55+t*2.6)')
        line_alpha = "alpha='if(lt(t,0.25),0,min(1,(t-0.25)/0.3))'" if fade_line else 'alpha=1'
        filters += lines_at(line_lines, line_size, h * (0.73 if vertical else 0.84),
                            f"fontcolor=white:borderw=3:bordercolor=black@0.8:{line_alpha}", 'line')
    if brand:
        brand_file = _text_file(work, 'brand.txt', brand)
        filters.append(f'drawtext=fontfile={font_latin}:textfile={brand_file}:expansion=none:fontcolor=white@0.75:'
                       f'fontsize={round(h / 60)}:x=w*0.05:y=h*0.04')
    return filters


def clip(work, index, picture, seconds, big, line, vertical=True, brand='', card=False):
    """Render one beat: moving picture, colour grade, grain, kinetic big word and caption."""
    font, font_latin = _local(work, FONT), _local(work, FONT_LATIN)
    w, h = (1080, 1920) if vertical else (1920, 1080)
    frames = max(1, round(seconds * FPS))
    accent = ACCENTS[index % len(ACCENTS)]
    safe = w * (0.82 if vertical else 0.86)  # keep every letter inside the frame, with room for the outline and shadow
    big_lines, big_size = fit_text(big, Path(work) / font, safe, round(h / (8.5 if vertical else 7.5)),
                                   round(h / 22), max_lines=2)
    line_lines, line_size = fit_text(line, Path(work) / font, safe, round(h / (30 if vertical else 24)),
                                     round(h / 48), max_lines=2)
    filters = [
        'crop=iw:ih*0.94:0:0',  # drop the bottom strip where free generators put a watermark
        f'scale={round(w * 1.25)}:{round(h * 1.25)}:force_original_aspect_ratio=increase',
        f'crop={round(w * 1.25)}:{round(h * 1.25)}',
        camera(frames, f'{w}x{h}', index),
        'eq=contrast=1.12:saturation=0.82:brightness=-0.04',
        'colorbalance=rs=0.03:bs=0.06:rh=0.04',
        'vignette=PI/4.2',
        'noise=alls=4:allf=t',
        f'drawbox=x=0:y=ih*0.62:w=iw:h=ih*0.38:color=black@0.45:t=fill',
    ]
    filters += (['boxblur=8:2'] if card else []) + text_layers(work, index, big, line, vertical, card, brand)
    filters.append(f"fade=in:0:{4 if index % 3 else 6}:color={'white' if index % 4 == 2 else 'black'}")
    out = work / f'clip{index:03d}.mp4'
    run('-i', Path(picture).resolve(), '-vf', ','.join(filters), '-frames:v', frames, '-an',
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', 24, '-maxrate', '6M', '-bufsize', '12M', '-pix_fmt', 'yuv420p', '-r', FPS, out.name, cwd=work)
    return out


def assemble(work, beats, output, vertical=True, brand='', speed=1.05, log=print):
    """beats: [{narration, big_word, line, picture, sfx, card?}] -> finished MP4 with mixed audio."""
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    voice_track, cues, clips, cursor = [], [], [], 0.0
    for index, beat in enumerate(beats):
        if beat.get('card'):
            speech = np.zeros(int(RATE * 2.2), dtype=np.float32)
            lead, tail = 0, 0
        else:
            speech = speak(beat['narration'], speed)
            lead, tail = int(RATE * 0.18), int(RATE * 0.32)
        segment = np.concatenate([np.zeros(lead, np.float32), speech, np.zeros(tail, np.float32)])
        seconds = len(segment) / RATE
        # Round each clip to whole frames and pad audio to match, so picture and sound never drift.
        frames = max(1, round(seconds * FPS))
        segment = np.pad(segment, (0, max(0, round(frames / FPS * RATE) - len(segment))))[:round(frames / FPS * RATE)]
        voice_track.append(segment)
        cues.append((cursor, beat.get('sfx') or ('whoosh' if beat.get('card') else 'none')))
        clips.append(clip(work, index, beat['picture'], frames / FPS, beat.get('big_word', ''), beat.get('line', ''),
                          vertical, brand, bool(beat.get('card'))))
        cursor += frames / FPS
        if index % 10 == 9:
            log(f'Rendered {index + 1}/{len(beats)} beats')
    voice = np.concatenate(voice_track)
    mix = voice * 0.95 + drone(len(voice) / RATE)[:len(voice)]
    for start, kind in cues:
        effect = sfx(kind)
        at = int(start * RATE)
        end = min(len(mix), at + len(effect))
        mix[at:end] += effect[:end - at]
        if kind == 'none' and start > 0:  # a soft whoosh on every cut keeps the pace
            soft = 0.5 * sfx('whoosh')
            end = min(len(mix), at + len(soft))
            mix[at:end] += soft[:end - at]
    audio = work / 'mix.wav'
    write_wav(mix, audio)
    listing = work / 'clips.txt'
    listing.write_text(''.join(f"file '{c.name}'\n" for c in clips), encoding='utf-8')
    run('-f', 'concat', '-safe', 0, '-i', listing, '-i', audio, '-map', '0:v', '-map', '1:a',
        '-c:v', 'copy', '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-c:a', 'aac', '-b:a', '160k',
        '-ar', '48000', '-movflags', '+faststart', '-shortest', output)
    run('-xerror', '-v', 'error', '-i', output, '-f', 'null', '-')
    return duration(output)


def fit_for_telegram(source, target, limit=48_000_000):
    """A smaller copy for the Telegram preview when the master is over the bot upload limit."""
    if Path(source).stat().st_size <= limit:
        return source
    seconds = duration(source)
    kbps = max(300, int(limit * 8 / seconds / 1000) - 160)
    run('-i', source, '-c:v', 'libx264', '-preset', 'veryfast', '-b:v', f'{kbps}k', '-maxrate', f'{kbps}k',
        '-bufsize', f'{2 * kbps}k', '-vf', 'scale=-2:720', '-c:a', 'aac', '-b:a', '96k', target)
    return target
