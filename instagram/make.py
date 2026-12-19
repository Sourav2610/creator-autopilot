"""Produce one Instagram item from a Worker job: a daily photo post or a shayari reel.

photo: AI image for the day's theme (with the owner's face once reference photos are
       set up), caption, hashtags and a matching story frame.
reel:  original Hindi/Urdu shayari, slow narration, kinetic word-by-word lyric typography
       over a moody AI background with a soft synthesised pad.
Nothing is posted here; the preview goes to Telegram and publish.yml posts after approval.
"""
import json
import os
from pathlib import Path
import sys
import time

import numpy as np

from core import ai, media, telegram, worker_api

ROOT = Path(__file__).resolve().parent.parent
SETTINGS = json.loads((ROOT / 'config' / 'settings.json').read_text(encoding='utf-8'))
OUT = Path(os.environ.get('OUT_DIR', 'out'))
SYSTEM = ('You write for the Instagram account of Sourav Mahadev, a young Indian man: confident, warm, '
          'spiritual (Mahadev devotee), loves bikes, his Thar, travel and nature. Hinglish captions, no cringe, '
          'no fake claims, no brand names.')


def log(text):
    print(f'[{time.strftime("%H:%M:%S")}] {text}', flush=True)


# ---------------- photo ----------------
def photo(job):
    theme = job.get('theme') or job.get('topic') or 'nature'
    brief = f' Owner feedback for this version: {job["brief"]}' if job.get('brief') else ''
    plan = ai.ask(
        f'Plan today\'s Instagram photo post. Theme: {theme}.{brief}\n'
        'Return JSON {"scene": detailed English photo prompt of one Indian man in his twenties (describe outfit, pose, '
        'place, light, lens; photorealistic, candid, no text), "caption": Hinglish caption of two to four lines with one '
        'emoji at most per line, "hashtags": 12 to 18 relevant hashtags without spaces, '
        '"story": short Hinglish line for a matching story frame}', SYSTEM, json_mode=True,
        check=lambda a: [] if a.get('scene') and a.get('caption') and len(a.get('hashtags') or []) >= 8 else
        ['Give scene, caption and at least eight hashtags.'])
    OUT.mkdir(exist_ok=True)
    picture = OUT / 'photo.jpg'
    source = media.image(plan['scene'], picture, vertical=False,
                         style='photorealistic, natural skin texture, shot on 50mm, golden hour, Instagram aesthetic')
    # Instagram feed: 4:5 portrait.
    media.run('-i', picture.resolve(), '-vf', 'scale=1080:1350:force_original_aspect_ratio=increase,crop=1080:1350',
              '-q:v', 2, (OUT / 'post.jpg').resolve())
    story_text = OUT / 'story.txt'
    story_text.write_text(plan.get('story', ''), encoding='utf-8')
    font = media._local(OUT, media.FONT)
    media.run('-i', picture.resolve(), '-vf',
              'scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=2:1,'
              'drawbox=x=0:y=ih*0.72:w=iw:h=ih*0.16:color=black@0.45:t=fill,'
              f'drawtext=fontfile={font}:textfile=story.txt:expansion=none:fontcolor=white:fontsize=58:'
              'x=(w-tw)/2:y=h*0.78:borderw=2:bordercolor=black@0.6', '-q:v', 2, 'story.jpg', cwd=OUT)
    hashtags = ' '.join('#' + h.lstrip('#').replace(' ', '') for h in plan['hashtags'][:18])
    caption = f'{plan["caption"]}\n\n{hashtags}'
    meta = {'type': 'photo', 'theme': theme, 'caption': caption[:2200], 'story': plan.get('story', ''),
            'image_source': source, 'face': 'generic (reference photos not set up yet)'}
    try:
        telegram.photo(OUT / 'post.jpg', f'📸 Insta post preview ({theme})\n\n{caption}'[:1000])
        telegram.photo(OUT / 'story.jpg', '📱 Story preview')
    except Exception as error:
        log(f'Telegram preview failed: {error}')
    return meta


# ---------------- shayari reel ----------------
def write_shayari(topic, brief=''):
    def check(answer):
        lines = answer.get('lines') or []
        problems = []
        if not 4 <= len(lines) <= 6:
            problems.append('Write four to six lines.')
        for n, line in enumerate(lines, 1):
            if not media_devanagari(line) or not 3 <= len(line.split()) <= 11:
                problems.append(f'Line {n} must be Devanagari with three to eleven words.')
        return problems
    return ai.ask(
        f'Write a completely ORIGINAL Hindi-Urdu shayari (nazm style, four to six lines, Devanagari) on: {topic}.'
        f'{(" Owner feedback: " + brief) if brief else ""}\n'
        'It must not copy or paraphrase any existing poet (no Jaun Elia, Rahat Indori, Ghalib, Gulzar lines). '
        'Simple everyday words, strong imagery, an emotional turn in the last line. '
        'Return JSON {"title": short Hinglish title, "lines": the lines, "mood": one of sad, romantic, hopeful, spiritual, '
        '"visual": English description of a moody cinematic background scene without people\'s faces, '
        '"caption": two-line Hinglish caption, "hashtags": 12 to 16 hashtags}',
        'You are a modern Hindi-Urdu poet writing original verse for a young audience.', json_mode=True, check=check)


def media_devanagari(text):
    return any('\u0900' <= ch <= '\u097f' for ch in text or '')


def pad(seconds, mood):
    t = np.arange(int(media.RATE * seconds)) / media.RATE
    roots = {'sad': [220.0, 261.63, 329.63], 'romantic': [246.94, 311.13, 369.99],
             'hopeful': [261.63, 329.63, 392.0], 'spiritual': [146.83, 220.0, 293.66]}.get(mood, [220.0, 261.63, 329.63])
    chord = sum(np.sin(2 * np.pi * f * t) * (0.5 + 0.5 * np.sin(2 * np.pi * t / (7 + i))) for i, f in enumerate(roots))
    swell = np.minimum(1, t / 2.5) * np.minimum(1, (seconds - t) / 2.5)
    return (0.035 * chord * swell).astype(np.float32)


def reel(job):
    topic = job.get('topic') or 'adhoori mohabbat'
    poem = write_shayari(topic, job.get('brief', ''))
    lines = poem['lines']
    log(f'Shayari: {poem["title"]}')
    OUT.mkdir(exist_ok=True)
    background = OUT / 'bg.jpg'
    media.image(poem['visual'], background, vertical=True,
                style='cinematic, moody, soft bokeh, rain or dusk light, film grain, dark tones')
    # Voice each line separately so every word gets a known on-screen time.
    speech, timings, cursor = [], [], 1.2
    gap = np.zeros(int(media.RATE * 0.9), np.float32)
    speech.append(np.zeros(int(media.RATE * cursor), np.float32))
    for line in lines:
        audio = media.speak(line, speed=0.86)
        seconds = len(audio) / media.RATE
        timings.append((cursor, seconds))
        speech += [audio, gap]
        cursor += seconds + len(gap) / media.RATE
    voice = np.concatenate(speech + [np.zeros(int(media.RATE * 1.5), np.float32)])
    total = len(voice) / media.RATE
    mix = voice * 0.95 + pad(total, poem.get('mood', 'sad'))[:len(voice)]
    media.write_wav(mix, OUT / 'mix.wav')

    font = media._local(OUT, media.FONT)
    filters = ['scale=1350:2400:force_original_aspect_ratio=increase,crop=1350:2400',
               f"zoompan=z='1+0.1*on/{round(total * media.FPS)}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
               f":d={round(total * media.FPS)}:s=1080x1920:fps={media.FPS}",
               'eq=contrast=1.08:saturation=0.75:brightness=-0.08', 'vignette=PI/3.8', 'noise=alls=4:allf=t']
    rows = len(lines)
    for row, (line, (start, seconds)) in enumerate(zip(lines, timings)):
        words = line.split()
        y = f'h*{0.30 + row * (0.4 / max(1, rows - 1)):.3f}'
        # Each word fades in at its turn; earlier words stay; the line dims once the next begins.
        built = ''
        end = timings[row + 1][0] if row + 1 < rows else total
        for index, word in enumerate(words):
            built = f'{built} {word}'.strip()
            at = start + seconds * index / len(words)
            until = start + seconds * (index + 1) / len(words) if index + 1 < len(words) else end
            name = f'w{row}_{index}.txt'
            (OUT / name).write_text(built, encoding='utf-8')
            color = '0xFFD23F' if index == len(words) - 1 else 'white'
            filters.append(f"drawtext=fontfile={font}:textfile={name}:expansion=none:fontcolor={color}:fontsize=66:"
                           f"x=(w-tw)/2:y={y}:borderw=3:bordercolor=black@0.7:enable='between(t,{at:.2f},{until:.2f})'")
        # After the line is complete it stays on screen in a softer colour.
        (OUT / f'l{row}.txt').write_text(line, encoding='utf-8')
        filters.append(f"drawtext=fontfile={font}:textfile=l{row}.txt:expansion=none:fontcolor=white@0.8:fontsize=66:"
                       f"x=(w-tw)/2:y={y}:borderw=3:bordercolor=black@0.7:enable='gte(t,{end:.2f})'")
    (OUT / 'handle.txt').write_text('@' + SETTINGS['instagram']['handle'], encoding='utf-8')
    latin = media._local(OUT, media.FONT_LATIN)
    filters.append(f'drawtext=fontfile={latin}:textfile=handle.txt:expansion=none:fontcolor=white@0.7:fontsize=34:'
                   'x=(w-tw)/2:y=h*0.9')
    filters.append('fade=in:0:20')
    media.run('-loop', 1, '-i', background.resolve(), '-i', 'mix.wav', '-vf', ','.join(filters),
              '-t', f'{total:.2f}', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', 23, '-pix_fmt', 'yuv420p',
              '-c:a', 'aac', '-b:a', '160k', '-ar', '48000', '-af', 'loudnorm=I=-14:TP=-1.5',
              '-movflags', '+faststart', '-shortest', 'reel.mp4', cwd=OUT)
    hashtags = ' '.join('#' + h.lstrip('#').replace(' ', '') for h in poem.get('hashtags', [])[:16])
    caption = f'{poem.get("caption", "")}\n\n' + '\n'.join(lines) + f'\n\n{hashtags}'
    meta = {'type': 'reel', 'title': poem['title'], 'caption': caption[:2200], 'seconds': round(total, 1),
            'lines': lines}
    try:
        telegram.video(OUT / 'reel.mp4', f'🎙️ Shayari reel preview: {poem["title"]}\n\n' + '\n'.join(lines))
    except Exception as error:
        log(f'Telegram preview failed: {error}')
    return meta


def main():
    job = json.loads(os.environ.get('PAYLOAD') or '{}')
    job['id'] = os.environ.get('JOB') or job.get('id') or f'ig-local-{int(time.time())}'
    try:
        meta = reel(job) if job.get('kind') == 'reel' else photo(job)
        (OUT / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
        worker_api.report(job['id'], 'ready', meta.get('title') or meta.get('theme', ''),
                          title=meta.get('title') or f'{meta.get("theme")} photo',
                          platform='instagram', kind=job.get('kind', 'photo'),
                          run_id=os.environ.get('GITHUB_RUN_ID', ''), artifact=f'instagram-{job["id"]}')
    except Exception as error:
        log(f'FAILED: {error!r}')
        try:
            worker_api.report(job['id'], 'failed', f'{type(error).__name__}: {error}'[:500])
        finally:
            sys.exit(1)


if __name__ == '__main__':
    main()
