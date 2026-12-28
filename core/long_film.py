"""Long 16:9 films made of parts: films_long/<film>/part<n>/ has the same files as a Short in films/<name>/.

The drawing, the voice and the effects are those of core/film.py and vendor/cinematic; only what differs for a wide,
long film is here: 1920x1080, one-line captions, and one unbroken sound track when the parts are put together.

On the laptop:  python -m core.long_film prepare <film> <n>       voice, word times, captions, effects, music, mix
                python -m core.long_film sound <film> <n>         the same with the voice that is already there
                python -m core.long_film look <film> <n> 1.0,5.5  small frames at those seconds, side by side
Anywhere:       python -m core.long_film render <film> <n> out.mp4
                python -m core.long_film join <film> out.mp4 part1.mp4 part2.mp4 ...
Files of films_long/<film>/: script.json (all parts), wide.py (scene helpers shared by the parts), part<n>/ with
film.json, scene.py, photos.json, photos/, map.json, captions.ass, audio/{timing.json, voice.m4a, mix.m4a}.
voice.m4a is the narration alone: `join` lays one score under all of it, so the music never restarts between parts.
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from core import film

ROOT = film.ROOT
HOME = ROOT / 'films_long'
WORK = Path(os.environ.get('LONG_FILM_WORK') or ROOT / 'out' / 'long')
FPS = 30
SIZE = ('--size', '1920x1080')
PIECE = 30      # seconds filmed per engine run: core.wall stops any run after 40 minutes
TAIL = 1.4      # picture left after the last pause of a part


def part(name, number):
    return HOME / name / f'part{int(number)}'


def spec(name, number):
    return json.loads((part(name, number) / 'film.json').read_text(encoding='utf-8'))


def timing_of(name, number):
    return json.loads((part(name, number) / 'audio' / 'timing.json').read_text(encoding='utf-8'))


def project(name, number, folder, keep=False):
    """A fresh engine project for this part. keep=True keeps prepared photos and maps when their lists are unchanged."""
    home, folder = part(name, number), Path(folder).resolve()
    same = keep and (folder / 'assets' / 'prep').exists() and all(
        (home / f).exists() == (folder / f).exists() and (not (home / f).exists() or (home / f).read_bytes() == (folder / f).read_bytes())
        for f in ('photos.json', 'map.json'))
    if same:
        shutil.copy(ROOT / 'core' / 'film_kit.py', folder / 'kit.py')
        for f in ('scene.py', 'captions.ass', 'audio/timing.json'):
            if (home / f).exists():
                shutil.copy(home / f, folder / f)
    else:
        film.project(home, folder)   # an absolute path is used as it is
        film.draw_parts(folder)
    if (HOME / name / 'wide.py').exists():
        shutil.copy(HOME / name / 'wide.py', folder / 'wide.py')
    return folder


def whole_frames(timing, tail=TAIL):
    """The part ends `tail` seconds after its last pause (film.voice leaves 2.2 s) and on a whole frame, so parts add up."""
    timing['total_duration'] = round(math.ceil((timing['total_duration'] - 2.2 + tail) * FPS - 1e-6) / FPS, 6)
    return timing


def phrases(seg, letters=36):
    """The spoken words in caption lines: a line never runs over the end of a sentence, and a long sentence is cut
    into even lines at its commas if it has them, so no word is left alone and no line joins two sentences."""
    words, vo = seg['words'], seg.get('vo', '').split()
    ends = [re.search(r'[।?!.…,]*$', v).group() for v in vo] if len(vo) == len(words) else [''] * len(words)
    size = lambda a, b: sum(len(w[0]) + 1 for w in words[a:b]) - 1
    lines, first = [], 0
    for i in range(len(words)):
        if i + 1 < len(words) and not ends[i].strip(','):
            continue
        # cheapest way to cut words[first:i + 1]: few lines, even lengths, cuts at commas
        best = {first: (0, [first])}
        for b in range(first + 1, i + 2):
            cost = lambda a: 40 + (letters - size(a, b)) ** 2 / 20 + (0 if b == i + 1 or ends[b - 1] else 25)
            ways = [(best[a][0] + cost(a), best[a][1] + [b]) for a in range(first, b) if size(a, b) <= letters or b - a == 1]
            best[b] = min(ways)
        cuts = best[i + 1][1]
        lines += [words[a:b] for a, b in zip(cuts, cuts[1:])]
        first = i + 1
    return lines


def captions(timing, skip=()):
    """One line near the bottom of a wide frame; the word being spoken turns yellow."""
    clock = lambda t: f'{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}'
    out = ['[Script Info]', 'ScriptType: v4.00+', 'PlayResX: 1920', 'PlayResY: 1080', 'WrapStyle: 2', '', '[V4+ Styles]',
           'Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, '
           'Alignment, MarginL, MarginR, MarginV',
           'Style: C,Mukta,98,&H00FFFFFF,&H00101010,&H96000000,-1,1,7,2,2,60,60,34', '', '[Events]',
           'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text',
           # a soft shade under the words: they often lie over typed pages
           f'Dialogue: 0,{clock(0)},{clock(timing["total_duration"])},C,,0,0,0,,{{\\an7\\pos(0,0)\\bord0\\shad0\\blur45\\1c&H000000&\\1a&H58&\\p1}}'
           'm -200 950 l 2120 950 2120 1300 -200 1300']
    for seg in timing['segments']:
        if seg['id'] in skip:
            continue
        groups = phrases(seg)
        for n, group in enumerate(groups):
            last = groups[n + 1][0][1] if n + 1 < len(groups) else seg['end'] + 0.1
            for i, word in enumerate(group):
                end = group[i + 1][1] if i + 1 < len(group) else min(last, word[2] + 0.5)
                text = ' '.join('{\\c&H3FD2FF&}' + w[0] + '{\\c&HFFFFFF&}' if w is word else w[0] for w in group)
                out.append(f'Dialogue: 1,{clock(word[1])},{clock(end)},C,,0,0,0,,{text}')
    return '\n'.join(out) + '\n'


# ---------------------------------------------------------------- sound

def moods_of(name, number, offset=0.0):
    starts = {s['id']: s['start'] for s in timing_of(name, number)['segments']}
    return [(offset + (0 if line == 1 else starts[line]), mood) for line, mood in spec(name, number)['moods']]


def soundtrack(folder, seconds, moods):
    """Effects from sfx_cues.json, one score over `seconds`, and the mix with audio/narration.wav."""
    from core import media, sound, wall
    media.write_wav(sound.score(seconds, moods), folder / 'audio' / 'music.wav')
    wall._engine('build_sfx', folder)
    return wall._engine('mix_soundtrack', folder, '--voice', 'audio/narration.wav', '--music', 'audio/music.wav', '--lufs', -14).strip()


def fit_wav(source, target, seconds):
    """`source` as mono sound of exactly `seconds`."""
    from core import media
    media.run('-i', source, '-af', f'aresample={film.RATE},apad,atrim=0:{seconds:.6f}', '-ac', 1, '-ar', film.RATE, target)


def prepare(name, number, new_voice=True):
    from core import media, wall
    home, raw = part(name, number), WORK / f'{name}-part{number}-voice'
    data = spec(name, number)
    (home / 'audio').mkdir(exist_ok=True)
    raw.mkdir(parents=True, exist_ok=True)
    if new_voice:
        timing = whole_frames(film.voice(data, raw))
        (home / 'audio' / 'timing.json').write_text(json.dumps(timing, ensure_ascii=True, indent=1), encoding='utf-8')
        media.run('-i', raw / 'narration.wav', '-c:a', 'aac', '-b:a', '96k', home / 'audio' / 'voice.m4a')
    timing = timing_of(name, number)
    (home / 'captions.ass').write_text(captions(timing, data.get('no_captions', ())), encoding='utf-8')
    folder = project(name, number, WORK / f'{name}-part{number}', keep=True)
    fit_wav(home / 'audio' / 'voice.m4a', folder / 'audio' / 'narration.wav', timing['total_duration'])
    print(wall._engine('render', folder, *SIZE, '--cues').strip())
    print(soundtrack(folder, timing['total_duration'], moods_of(name, number)))
    shutil.copy(folder / 'audio' / 'mix.m4a', home / 'audio' / 'mix.m4a')
    print(f'{timing["total_duration"]:.1f} s')


# ---------------------------------------------------------------- picture

def pieces(seconds, piece=PIECE):
    """[(start, end)] on whole seconds; a short rest joins the piece before it."""
    cuts = list(range(0, max(1, int(seconds // piece)) * piece, piece))
    return list(zip(cuts, [*cuts[1:], seconds]))


def listing(files, path):
    path.write_text(''.join(f"file '{Path(f).resolve().as_posix()}'\n" for f in files), encoding='utf-8')
    return path


def render(name, number, output, work=None, log=print):
    """One finished part with its own sound and burned-in captions."""
    from core import media, wall
    seconds = timing_of(name, number)['total_duration']
    folder = project(name, number, work or WORK / f'{name}-part{number}')
    clips = []
    for n, (start, end) in enumerate(pieces(seconds)):
        clips.append(folder / f'raw{n:02d}.mp4')
        log(wall._engine('render', folder, *SIZE, '--crf', 16, '--t0', start, '--t1', end, '--out', clips[-1]).strip())
    listing(clips, folder / 'raw.txt')
    media.run('-f', 'concat', '-safe', 0, '-i', folder / 'raw.txt', '-i', folder / 'audio' / 'mix.m4a', '-map', '0:v', '-map', '1:a',
              '-vf', 'ass=captions.ass:fontsdir=fonts', '-c:v', 'libx264', '-crf', 20, '-maxrate', '12M', '-bufsize', '24M',
              '-preset', 'medium', '-pix_fmt', 'yuv420p', '-r', FPS, '-c:a', 'copy', '-movflags', '+faststart',
              Path(output).resolve(), cwd=folder)
    made = media.duration(output)
    if abs(made - seconds) > 0.3:
        raise RuntimeError(f'{name} part {number} is {made:.1f}s long, not {seconds:.1f}s')
    return {'seconds': made, 'credits': spec(name, number)['credits']}


def merge(timings, cues, moods):
    """Offsets, effects and moods of all parts on one clock."""
    offsets, all_cues, all_moods, at = [], [], [], 0.0
    for timing, part_cues, part_moods in zip(timings, cues, moods):
        offsets.append(at)
        all_cues += [{**c, 't': round(c['t'] + at, 3)} for c in part_cues]
        for start, mood in part_moods:
            if not all_moods or all_moods[-1][1] != mood:   # the same mood simply plays on over the join
                all_moods.append((round(start + at, 3), mood))
        at += timing['total_duration']
    return offsets, all_cues, all_moods, at


def join(name, output, videos, numbers=None, work=None, log=print):
    """The rendered parts as one film: pictures copied, sound mixed again in one piece from the parts' own voices."""
    from core import media, wall
    numbers = list(numbers or range(1, len(videos) + 1))
    if len(numbers) != len(videos):
        raise ValueError('one video for each part')
    folder = Path(work or WORK / f'{name}-join').resolve()
    shutil.rmtree(folder, ignore_errors=True)
    (folder / 'audio').mkdir(parents=True)
    timings, cues, voices = [], [], []
    for n, video in zip(numbers, videos):
        timings.append(timing_of(name, n))
        due, made = timings[-1]['total_duration'], media.duration(video)
        if abs(made - due) > 0.3:
            raise RuntimeError(f'{video} is {made:.1f}s long, part {n} is {due:.1f}s')
        room = project(name, n, folder / f'part{n}')
        wall._engine('render', room, *SIZE, '--cues')
        cues.append(json.loads((room / 'sfx_cues.json').read_text(encoding='utf-8'))['cues'])
        voices.append(folder / 'audio' / f'voice{n}.wav')
        fit_wav(part(name, n) / 'audio' / 'voice.m4a', voices[-1], due)
    _, all_cues, moods, seconds = merge(timings, cues, [moods_of(name, n) for n in numbers])
    media.run('-f', 'concat', '-safe', 0, '-i', listing(voices, folder / 'voices.txt'), '-c', 'copy', folder / 'audio' / 'narration.wav')
    (folder / 'audio' / 'timing.json').write_text(json.dumps({'total_duration': seconds, 'segments': []}), encoding='utf-8')
    (folder / 'sfx_cues.json').write_text(json.dumps({'duration': seconds, 'cues': all_cues, 'room_tone': []}), encoding='utf-8')
    log(soundtrack(folder, seconds, moods))
    media.run('-f', 'concat', '-safe', 0, '-i', listing(videos, folder / 'videos.txt'), '-i', folder / 'audio' / 'mix.m4a',
              '-map', '0:v', '-map', '1:a', '-c', 'copy', '-movflags', '+faststart', Path(output).resolve())
    made = media.duration(output)
    if abs(made - seconds) > 0.5:
        raise RuntimeError(f'the film is {made:.1f}s long, not {seconds:.1f}s')
    credits = {c['page']: c for n in numbers for c in spec(name, n)['credits']}
    return {'seconds': made, 'credits': list(credits.values())}


def look(name, number, times, sheet=None, across=4):
    """Frames with their captions, side by side, drawn small and one after another: a laptop with little memory can do it."""
    from PIL import Image, ImageDraw
    from core import wall
    folder = project(name, number, WORK / f'{name}-part{number}', keep=True)
    times = [float(t) for t in times.split(',')]
    wall._engine('render', folder, '--size', '640x360', '--probe', ','.join(map(str, times)))
    wide, high = 480, 270
    page = Image.new('RGB', (across * wide, -(-len(times) // across) * high))
    for i, t in enumerate(times):
        shot = folder / 'out' / 'probe' / f't{t:07.2f}.png'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', shot.name, '-vf', f'setpts=PTS+{t}/TB,ass=../../captions.ass:fontsdir=../../fonts',
                        '-frames:v', '1', f'c_{shot.name}'], cwd=shot.parent, check=True)
        spot = (i % across * wide, i // across * high)
        with Image.open(shot.with_name(f'c_{shot.name}')) as picture:
            page.paste(picture.convert('RGB').resize((wide - 4, high - 4)), spot)
        ImageDraw.Draw(page).text((spot[0] + 6, spot[1] + 4), f'{t:g}', fill='yellow')
    sheet = Path(sheet or WORK / 'look.png')
    page.save(sheet)
    return sheet


if __name__ == '__main__':
    action, film_name, *rest = sys.argv[1:]
    {'prepare': lambda: prepare(film_name, int(rest[0])),
     'sound': lambda: prepare(film_name, int(rest[0]), new_voice=False),
     'look': lambda: print(look(film_name, int(rest[0]), *rest[1:3])),
     'render': lambda: print(render(film_name, int(rest[0]), rest[1])),
     'join': lambda: print(join(film_name, rest[0], rest[1:]))}[action]()
