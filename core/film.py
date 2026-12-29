"""Hand-made Shorts (owner, 2026-12-26: "Haan, yahi style"): each folder films/<name>/ is one finished film as code.

Story, facts, photos, voice, sound and captions are made and checked beforehand and kept in the folder, so on its day
the cloud only draws the frames: no AI, no search and no voice service can hold the Short up.

On the laptop:  python -m core.film prepare <name>        voice, word times, captions, effects, music, mix
                python -m core.film look <name> 1.0,5.5   small frames at those seconds, side by side (out/look.png)
Anywhere:       python -m core.film render <name> out.mp4
films/schedule.json says which film belongs to which date. Files of films/<name>/:
  film.json  topic, lines [[Hindi text, pause after it]], moods, title, description, tags, sources, credits
  scene.py   the wall, written with core/film_kit.py;  photos.json, photos/, map.json  what hangs on it
  audio/, captions.ass  written by `prepare`
"""
import asyncio
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
FILMS, KIT = ROOT / 'films', ROOT / 'core' / 'wall_kit'
RATE = 24000
SIZE = ('--size', '1080x1920')


def spec(name):
    return json.loads((FILMS / name / 'film.json').read_text(encoding='utf-8'))


def scheduled(job):
    """The film planned for this job's day, or None. Only the first Short of a day can be one."""
    if job.get('film'):
        return job['film'] if (FILMS / Path(job['film']).name / 'film.json').exists() else None
    if job.get('platform', 'youtube') != 'youtube' or job.get('kind', 'short') != 'short' or job.get('topic') and not job.get('story'):
        return None
    if not re.fullmatch(r'yt-\d{4}-\d\d-\d\d-0', job.get('id', '')):
        return None
    name = json.loads((FILMS / 'schedule.json').read_text(encoding='utf-8')).get(job['id'][3:13])
    return name if name and (FILMS / name / 'film.json').exists() else None


def pack(name):
    """The film's words for YouTube, in the shape youtube/make.py keeps every script in."""
    film = spec(name)
    return {'topic': film['topic'], 'kind': 'short', 'beats': [], 'packed': film['packed'], 'facts': film['facts'],
            'sources': film['sources'], 'summary': film.get('summary', ''), 'written_at': 'hand-made film'}


def project(name, folder):
    """A fresh engine project for this film."""
    source, folder = FILMS / name, Path(folder).resolve()
    shutil.rmtree(folder, ignore_errors=True)
    shutil.copytree(source, folder, ignore=shutil.ignore_patterns('photos', 'film.json'))
    (folder / 'assets').mkdir()
    shutil.copytree(source / 'photos', folder / 'assets' / 'photos')
    shutil.copytree(KIT / 'fonts', folder / 'fonts')
    shutil.copy(folder / 'fonts' / 'label.ttf', folder / 'fonts' / 'mono.ttf')
    shutil.copy(KIT / 'hindi.py', folder / 'hindi.py')
    shutil.copy(ROOT / 'core' / 'film_kit.py', folder / 'kit.py')
    return folder


def draw_parts(folder):
    from core import wall
    wall._engine('prep_assets', folder)
    if (folder / 'map.json').exists():
        wall._engine('make_map', folder)


def render(name, output, work, log=print):
    from core import media, own_film, wall
    folder = project(name, work)
    own_film.fetch(name, folder, log)
    draw_parts(folder)
    log(f'Filming {name}')
    log(wall._engine('render', folder, *SIZE, '--crf', 16, '--out', folder / 'raw.mp4', '--audio', folder / 'audio' / 'mix.m4a').strip())
    media.run('-i', folder / 'raw.mp4', '-vf', 'ass=captions.ass:fontsdir=fonts', '-c:v', 'libx264', '-crf', 21,
              '-maxrate', '10M', '-bufsize', '20M', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-c:a', 'copy',
              '-movflags', '+faststart', Path(output).resolve(), cwd=folder)
    seconds, due = media.duration(output), json.loads((folder / 'audio' / 'timing.json').read_text(encoding='utf-8'))['total_duration']
    if abs(seconds - due) > 0.5:
        raise RuntimeError(f'{name} is {seconds:.1f}s long, not {due:.1f}s')
    credits = spec(name)['credits']
    return {'seconds': seconds, 'credits': credits, 'used': {'archive': len(credits)}}


# ---------------------------------------------------------------- made once, on the laptop

async def _say(text, path, rate):
    import edge_tts
    sound, words = b'', []
    async for part in edge_tts.Communicate(text, 'hi-IN-MadhurNeural', rate=rate, pitch='-6Hz', boundary='WordBoundary').stream():
        if part['type'] == 'audio':
            sound += part['data']
        elif part['type'] == 'WordBoundary':
            words.append((part['text'], part['offset'] / 1e7, (part['offset'] + part['duration']) / 1e7))
    path.write_bytes(sound)
    return words


def tighten(audio, words, longest=0.36):
    """Trim the ends and cut long silences inside a line; the word times move with the sound."""
    loud = np.flatnonzero(abs(audio) > 0.006)
    start, end = max(0, loud[0] - 300), loud[-1] + 1200
    audio = audio[start:end] / abs(audio).max() * 0.9
    quiet = np.convolve(abs(audio), np.ones(480) / 480, 'same') < 0.012
    cuts, i = [], 0
    while i < len(audio):
        j = i
        while j < len(audio) and quiet[j]:
            j += 1
        if j - i > RATE * longest and j < len(audio):
            cuts.append((i + int(RATE * longest / 2), j - int(RATE * longest / 2)))
        i = max(j, i + 1)
    keep = np.ones(len(audio), bool)
    for a, b in cuts:
        keep[a:b] = False

    def moved(t):
        t -= start / RATE
        return t - sum(max(0, min(t * RATE, b) - a) for a, b in cuts) / RATE
    return audio[keep], [(w, moved(a), moved(b)) for w, a, b in words]


def voice(film, folder):
    import wave
    lines = film['lines']

    async def everything():  # one line at a time, and a line already spoken is kept: the free voice dislikes bursts
        spoken = []
        for n, (text, _) in enumerate(lines, 1):
            path, rate = folder / f'{n}.mp3', film.get('rate', '+14%')
            note = folder / f'{n}.json'
            if note.exists() and path.exists():
                saved = json.loads(note.read_text(encoding='utf-8'))
                if saved['text'] == [text, rate]:
                    spoken.append(saved['words'])
                    continue
            for wait in (5, 15, 30, 60, None):
                try:
                    words = await asyncio.wait_for(_say(text, path, rate), 40)
                    break
                except Exception:
                    if wait is None:
                        raise
                    await asyncio.sleep(wait)
            note.write_text(json.dumps({'text': [text, rate], 'words': words}), encoding='utf-8')
            spoken.append(words)
            await asyncio.sleep(1)
        return spoken
    spoken = asyncio.run(everything())
    cursor, track, segments = 0.25, [np.zeros(int(RATE * 0.25), np.float32)], []
    for n, ((text, gap), words) in enumerate(zip(lines, spoken), 1):
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(folder / f'{n}.mp3'), '-af',
                              'highpass=f=70,bass=g=4:f=120,treble=g=1.5:f=6000,acompressor=threshold=0.1:ratio=3:attack=5:release=150:makeup=2',
                              '-ac', '1', '-ar', str(RATE), '-f', 'f32le', '-'], capture_output=True, check=True).stdout
        audio, words = tighten(np.frombuffer(raw, np.float32), words)
        segments.append({'id': n, 'start': round(cursor, 3), 'end': round(cursor + len(audio) / RATE, 3), 'vo': text,
                         'words': [(w, round(cursor + a, 3), round(cursor + b, 3)) for w, a, b in words]})
        pause = np.zeros(int(RATE * (gap + 0.12)), np.float32)
        track += [audio, pause]
        cursor += (len(audio) + len(pause)) / RATE
    total = cursor + 2.2
    sound = np.concatenate(track)
    sound = np.pad(sound, (0, int(total * RATE) - len(sound)))
    with wave.open(str(folder / 'narration.wav'), 'wb') as out:
        out.setnchannels(1), out.setsampwidth(2), out.setframerate(RATE)
        out.writeframes((sound * 32767).astype(np.int16).tobytes())
    return {'total_duration': round(total, 3), 'segments': segments}


def captions(timing, lift=None, skip=()):
    """Phrases of up to four words; the word being spoken turns yellow. `lift` moves a line's captions away from writing."""
    clock = lambda t: f'{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}'
    out = ['[Script Info]', 'ScriptType: v4.00+', 'PlayResX: 1080', 'PlayResY: 1920', 'WrapStyle: 2', '', '[V4+ Styles]',
           'Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, '
           'Alignment, MarginL, MarginR, MarginV',
           'Style: C,Mukta,122,&H00FFFFFF,&H00101010,&H96000000,-1,1,9,3,2,40,40,390', '', '[Events]',
           'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
    for seg in timing['segments']:
        if seg['id'] in skip:
            continue
        groups, group = [], []
        for word in seg['words']:
            if group and (len(group) == 4 or word[1] - group[-1][2] > 0.22 or sum(len(w[0]) for w in group) + len(word[0]) > 17):
                groups.append(group)
                group = []
            group.append(word)
        groups.append(group)
        for n, group in enumerate(groups):
            last = groups[n + 1][0][1] if n + 1 < len(groups) else seg['end'] + 0.1
            for i, word in enumerate(group):
                end = group[i + 1][1] if i + 1 < len(group) else min(last, word[2] + 0.5)
                text = ' '.join('{\\c&H3FD2FF&}' + w[0] + '{\\c&HFFFFFF&}' if w is word else w[0] for w in group)
                out.append(f'Dialogue: 0,{clock(word[1])},{clock(end)},C,,0,0,{(lift or {}).get(str(seg["id"]), 0)},,{text}')
    return '\n'.join(out) + '\n'


def prepare(name, new_voice=True):
    """Everything heard and written under the picture. Run again after changing lines; `sound` keeps the voice."""
    from core import sound, wall
    film, home, work = spec(name), FILMS / name, ROOT / 'out' / 'film' / name
    audio = home / 'audio'
    audio.mkdir(exist_ok=True)
    raw = ROOT / 'out' / 'film' / f'{name}-voice'
    raw.mkdir(parents=True, exist_ok=True)
    if new_voice:
        (audio / 'timing.json').write_text(json.dumps(voice(film, raw), ensure_ascii=True, indent=1), encoding='utf-8')
    timing = json.loads((audio / 'timing.json').read_text(encoding='utf-8'))
    (home / 'captions.ass').write_text(captions(timing, film.get('lift'), film.get('no_captions', ())), encoding='utf-8')
    folder = project(name, work)
    draw_parts(folder)
    shutil.copy(raw / 'narration.wav', folder / 'audio' / 'narration.wav')
    starts = {s['id']: s['start'] for s in timing['segments']}
    from core import media
    media.write_wav(sound.score(timing['total_duration'], [(starts[line], mood) for line, mood in film['moods']]), folder / 'audio' / 'music.wav')
    print(wall._engine('render', folder, *SIZE, '--cues').strip())
    wall._engine('build_sfx', folder)
    print(wall._engine('mix_soundtrack', folder, '--voice', 'audio/narration.wav', '--music', 'audio/music.wav', '--lufs', -14).strip())
    shutil.copy(folder / 'audio' / 'mix.m4a', audio / 'mix.m4a')
    print(f'{timing["total_duration"]:.1f} s')


def look(name, times):
    """Frames with their captions, side by side: the check before a film is kept."""
    from concurrent.futures import ThreadPoolExecutor
    from PIL import Image, ImageDraw
    from core import wall
    folder = project(name, ROOT / 'out' / 'film' / name)
    draw_parts(folder)
    times = [float(t) for t in times.split(',')]
    parts = [times[i::3] for i in range(3) if times[i::3]]
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda p: wall._engine('render', folder, '--size', '540x960', '--probe', ','.join(map(str, p))), parts))
    names = [folder / 'out' / 'probe' / f't{t:07.2f}.png' for t in times]

    def caption(pair):
        t, path = pair
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', path.name, '-vf',
                        f'setpts=PTS+{t}/TB,ass=../../captions.ass:fontsdir=../../fonts', '-frames:v', '1', f'c_{path.name}'],
                       cwd=path.parent, check=True)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(caption, zip(times, names)))
    wide, high, across = 270, 480, 9
    sheet = Image.new('RGB', (across * wide, -(-len(times) // across) * high))
    for i, (t, path) in enumerate(zip(times, names)):
        sheet.paste(Image.open(path.with_name(f'c_{path.name}')).convert('RGB').resize((wide - 4, high - 4)), (i % across * wide, i // across * high))
        ImageDraw.Draw(sheet).text((i % across * wide + 6, i // across * high + 4), f'{t:g}', fill='yellow')
    sheet.save(ROOT / 'out' / 'look.png')


if __name__ == '__main__':
    action, film_name, *rest = sys.argv[1:]
    {'prepare': lambda: prepare(film_name), 'sound': lambda: prepare(film_name, new_voice=False),
     'look': lambda: look(film_name, rest[0]),
     'render': lambda: print(render(film_name, rest[0], ROOT / 'out' / 'film' / film_name))}[action]()
