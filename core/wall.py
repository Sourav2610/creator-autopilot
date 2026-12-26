"""Evidence-wall Shorts (owner, 2026-12-24: "monalisa wali acchi bani he"): real archive photos, maps and notes pinned
on a cork board. The film engine is vendor/cinematic; this module decides what hangs on the wall.

Two promises to the viewer: a picture made by AI always carries the words "AI चित्रण", and a real photo is only used
when its licence is free for a monetised video (public domain, CC0 or CC BY with credit).
"""
import html
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from urllib.parse import unquote, urlencode
from urllib.request import Request, urlopen

import numpy as np

from core import media

ROOT = Path(__file__).resolve().parent.parent
ENGINE, KIT = ROOT / 'vendor' / 'cinematic', ROOT / 'core' / 'wall_kit'
COMMONS = 'https://commons.wikimedia.org/w/api.php'
WORLD = 'https://cdn.jsdelivr.net/npm/world-atlas@2/countries-50m.json'
AI_LABEL = 'AI चित्रण'
PRINT_STYLE = ('vintage archive photograph, one obvious subject filling the frame, bright even daylight, sharp and clear, '
               'soft natural colours, plain background')
# No share-alike: it could be read as putting the whole video under the same licence.
FREE = re.compile(r'^(public domain|pd\b.*|cc0.*|cc[- ]by[- ]\d.*|no restrictions)$', re.I)
# Free map data draws India's northern border as others claim it; a map of that area is never shown.
INDIA = (67.0, 5.0, 98.5, 38.0)


def _api(url, **params):
    request = Request(url + '?' + urlencode({**params, 'format': 'json', 'formatversion': 2}),
                      headers={'User-Agent': 'creator-autopilot/1.0 (documentary picture research)'})
    for attempt in range(4):
        try:
            with urlopen(request, timeout=40) as response:
                return json.load(response)
        except Exception:
            if attempt == 3:
                raise
            time.sleep(4 * (attempt + 1))


def _plain(value):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', str(value or ''))).split())


def _photo(page):
    """One Commons file as a candidate, or None when it is unusable or not free enough."""
    info = (page.get('imageinfo') or [{}])[0]
    meta = {k: _plain(v.get('value')) for k, v in (info.get('extmetadata') or {}).items()}
    if info.get('mime') not in ('image/jpeg', 'image/png') or min(info.get('width', 0), info.get('height', 0)) < 450:
        return None
    if not FREE.match(meta.get('LicenseShortName', '')) or not 0.4 < info['width'] / info['height'] < 2.2:
        return None
    return {'title': page['title'][5:].rsplit('.', 1)[0], 'date': re.sub(r'\s*date QS:.*', '', meta.get('DateTimeOriginal', ''))[:30],
            'about': meta.get('ImageDescription', '')[:220], 'url': info.get('thumburl') or info['url'],
            'page': info.get('descriptionurl', ''), 'licence': meta['LicenseShortName'],
            'credit': re.sub(r'^(Unknown author\s*)+$', 'Unknown author', meta.get('Artist') or meta.get('Credit') or 'Unknown author')[:80]}


def candidates(topic, facts, sources, log=print, most=36):
    """Free photos that may belong to this story: those in its Wikipedia articles first, then Commons searches."""
    info = dict(prop='imageinfo', iiprop='url|size|mime|extmetadata', iiurlwidth=1600)
    found = {}

    def keep(reply):
        for page in (reply.get('query') or {}).get('pages', []):
            photo = _photo(page)
            if photo and photo['url'] not in found:
                found[photo['url']] = photo

    for source in sources:
        match = re.match(r'https://(\w+)\.wikipedia\.org/wiki/([^?#]+)', source.get('url', ''))
        if match and len(found) < most:
            try:
                keep(_api(f'https://{match[1]}.wikipedia.org/w/api.php', action='query', generator='images', gimlimit=40,
                          titles=unquote(match[2]).replace('_', ' '), redirects=1, **info))
            except Exception as error:
                log(f'Article pictures unavailable: {error}')
    names = [p.get('name', '') for p in facts.get('people', [])[:4]] + [p.get('name', '') for p in facts.get('places', [])[:3]]
    for query in names:
        if query and len(found) < most:
            try:
                keep(_api(COMMONS, action='query', generator='search', gsrsearch=f'{query} filetype:bitmap',
                          gsrnamespace=6, gsrlimit=6, **info))
            except Exception as error:
                log(f'Commons search unavailable: {error}')
    log(f'Free photos to choose from: {len(found)}')
    return list(found.values())[:most]


def _hindi(text, most):
    return isinstance(text, str) and bool(re.search('[\u0900-\u097f]', text)) and len(text.strip()) <= most


def choose(topic, beats, facts, photos, log=print):
    """What hangs on the wall besides the AI pictures. Without an answer the wall simply has fewer real things on it."""
    from core import ai
    spoken = [(n, b) for n, b in enumerate(beats, 1) if b.get('narration')]
    # Only real names: a fact sheet also lists "Guard on the train".
    people = {p.get('name_hi', '').strip() for p in facts.get('people', [])
              if re.fullmatch(r'([A-Z][\w.\'’-]*|de|da|di|von|van|bin|al|el|la)( ([A-Z][\w.\'’-]*|de|da|di|von|van|bin|al|el|la))+',
                              p.get('name', '').strip())} - {''}

    def check(answer):
        problems, used = [], set()
        scenes = answer.get('scenes')
        if not isinstance(scenes, list) or any(
                not any(isinstance(s, dict) and s.get('beat') == n and all(
                    isinstance(s.get(k), str) and len(s[k]) >= 15 and not re.search('[\u0900-\u097f]', s[k])
                    for k in ('first', 'second')) for s in scenes) for n, _ in spoken):
            problems.append('"scenes" needs "beat", "first" and "second" (English descriptions) for every beat.')
        for pick in answer.get('photos') or []:
            if not isinstance(pick, dict) or pick.get('beat') not in range(1, len(beats) + 1) \
                    or pick.get('photo') not in range(1, len(photos) + 1):
                problems.append('Each item of "photos" needs a valid "beat" and "photo" number.')
            elif pick['photo'] in used:
                problems.append(f'Photo {pick["photo"]} is used twice.')
            elif not _hindi(pick.get('label'), 28):
                problems.append('Each photo needs a Hindi "label" of at most 28 characters.')
            else:
                used.add(pick['photo'])
        count = answer.get('count')
        if count and not (isinstance(count, dict) and isinstance(count.get('value'), int) and 10 <= count['value']
                          and count.get('beat') in range(1, len(beats) + 1) and _hindi(count.get('label'), 22)
                          and str(count['value']) in re.sub(r'\D+', ' ', beats[count['beat'] - 1]['narration'].replace(',', '')).split()
                          and not 1000 <= count['value'] <= 2100):
            problems.append('"count" must be a number (not a year) written in digits in that beat; otherwise null.')
        paper = answer.get('paper')
        if paper and not (isinstance(paper, dict) and paper.get('beat') in range(1, len(beats) + 1)
                          and _hindi(paper.get('heading'), 16) and str(paper.get('name', '')).strip() in people):
            problems.append('"paper" needs "beat", a Hindi "heading" and a "name" copied exactly from the people list; otherwise null.')
        place = answer.get('map')
        if place and not (isinstance(place, dict) and place.get('beat') in range(1, len(beats) + 1)
                          and isinstance(place.get('places'), list) and 1 <= len(place['places']) <= 2
                          and all(isinstance(p, dict) and p.get('name') and _hindi(p.get('label'), 18)
                                  and all(isinstance(p.get(k), (int, float)) for k in ('lat', 'lon')) for p in place['places'])):
            problems.append('"map" needs "beat" and one or two "places" with "name", "label", "lat", "lon"; otherwise null.')
        return problems[:6]

    listing = '\n'.join(f'{n}. {p["title"]} | {p["date"]} | {p["about"]}' for n, p in enumerate(photos, 1)) or '(none)'
    try:
        return ai.ask(
            f'A Hindi documentary Short about "{topic}" is shown as an evidence board. Decide what is pinned on it.\n'
            'Return JSON {"photos": [{"beat": number, "photo": number, "label": Hindi, at most 28 characters, exactly who or '
            'what the photo shows according to its description, "portrait": true if it is a portrait of one person of the story}], '
            '"count": {"beat", "value", "label"} for the one most striking number spoken in digits in a beat (never a year), '
            'or null, "paper": {"beat", "heading", "name"} for one beat where a person of the story is questioned, accused, '
            'charged or named in a document (heading like "पूछताछ"; name from the people list), or null, '
            '"scenes": for EVERY beat {"beat", "first", "second"}: two different pictures in English, at most 30 words each, for '
            'an AI image generator. Each shows ONE concrete thing a viewer recognises in half a second on a phone and that '
            'belongs to exactly that beat (a steam train at a platform, a signal lamp, a torn ticket), large in the frame, in '
            'bright daylight, right for the year and country; never fog, darkness, silhouettes, empty rooms, blood, bodies or '
            'readable text; no recognisable face of a real person, '
            '"map": {"beat", "places": [{"name": English name for Wikipedia, "label": Hindi, "lat", "lon"}]} for the beat '
            'that says where it happens, or a journey between two places, or null}.\n'
            'Rules for photos: use a photo only when its title or description clearly says that it shows this very person, '
            'place, object or event. Another person of the same name, a statue, a grave, a modern street, a logo, a chart or a '
            'loosely related picture is wrong: leave it out. At most one photo per beat; an empty list is a good answer.\n\n'
            'Beats:\n' + '\n'.join(f'{n}. {b["narration"]}' for n, b in spoken)
            + f'\n\nPeople: {", ".join(sorted(people)) or "none"}\n\nPhotos (title | date | description):\n{listing[:9000]}',
            json_mode=True, check=check)
    except Exception as error:
        log(f'Wall choices skipped, only AI pictures will hang there: {str(error)[:200]}')
        return {}


def _inside(point, rings):
    x, y = point
    odd = False
    for ring in rings:
        for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
            if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
                odd = not odd
    return odd


def map_spec(places, world, coordinates, log=print):
    """map.json for the engine, or None. Every place must be where both the AI and Wikipedia say it is."""
    for place in places:
        real = coordinates(place['name'])
        if not real or abs(real[0] - place['lat']) > 1.5 or abs(real[1] - place['lon']) > 2:
            log(f'No map: {place["name"]} could not be confirmed')
            return None
        place['lat'], place['lon'] = real
    lats, lons = [p['lat'] for p in places], [p['lon'] for p in places]
    lat0, lon0 = (min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2
    squeeze = math.cos(math.radians(lat0))
    half = max(4.5, (max(lats) - min(lats)) * 0.85, (max(lons) - min(lons)) * squeeze * 0.85)
    if half > 28 or abs(lat0) + half > 78:
        log('No map: the places are too far apart')
        return None
    frame = [lon0 - half / squeeze, lat0 - half * 0.9, lon0 + half / squeeze, lat0 + half * 0.9]
    if frame[0] < INDIA[2] and frame[2] > INDIA[0] and frame[1] < INDIA[3] and frame[3] > INDIA[1]:
        log('No map: India would be on it')
        return None
    if len(places) == 2:  # neighbours would print their names over each other
        apart = max(abs(lats[0] - lats[1]) / (0.9 * half), abs(lons[0] - lons[1]) * squeeze / half)
        if apart < 0.35:
            places.pop()
    home = [name for name, rings in world if any(_inside((p['lon'], p['lat']), rings) for p in places)]
    if not home:
        log('No map: the place is not on land')
        return None
    clip = [max(-179, frame[0] - 3), frame[1] - 3, min(179, frame[2] + 3), frame[3] + 3]
    edge = 0.02 * (frame[3] - frame[1])
    inner = [frame[0] + edge, frame[1] + edge, frame[2] - edge, frame[3] - edge]  # the coloured country stays on its sheet
    return {'maps': [{'name': 'story', 'source': WORLD, 'object': 'countries', 'keep': home, 'clip': inner, 'frame': frame,
                      'projection': {'type': 'equirect', 'lon0': lon0, 'lat0': lat0},
                      'neighbors': {'source': WORLD, 'object': 'countries', 'clip': clip,
                                    'keep': [name for name, _ in world if name not in home]},
                      'places': {p['name']: [p['lat'], p['lon']] for p in places}}]}


def coordinates(name):
    reply = _api('https://en.wikipedia.org/w/api.php', action='query', titles=name, redirects=1, prop='coordinates')
    page = ((reply.get('query') or {}).get('pages') or [{}])[0]
    spot = (page.get('coordinates') or [None])[0]
    return (spot['lat'], spot['lon']) if spot else None


def cells_for(beats, picks):
    """The order of things on the wall: one or two per spoken beat, never two maps, counts or papers."""
    photos = {p['beat']: p for p in picks.get('photos') or []}
    scenes = {s['beat']: s for s in picks.get('scenes') or []}
    cells = []
    for n, beat in enumerate(beats, 1):
        if not beat.get('narration'):
            continue
        extra = next(({'kind': kind, **{k: v for k, v in picks[kind].items() if k != 'beat'}}
                      for kind in ('map', 'paper', 'count') if (picks.get(kind) or {}).get('beat') == n), None)
        real = photos.get(n)
        wide, close = (scenes[n]['first'], scenes[n]['second']) if n in scenes else (beat['visual'], beat.get('visual2'))
        first = ({'kind': 'photo', 'photo': real['photo'], 'label': real['label'].strip(), 'ring': bool(real.get('portrait'))}
                 if real else {'kind': 'ai', 'prompt': wide, 'label': AI_LABEL})
        second = extra
        if not second and close and len(beat['narration'].split()) >= (16 if real else 11):
            second = {'kind': 'ai', 'prompt': close, 'label': AI_LABEL}
        group = [first] + ([second] if second else [])
        note, tag = (beat.get('line') or '').strip(), (beat.get('big_word') or '').strip()
        if note and len(note) <= 24 and len(group) > 1 and not set(note.split()) & set(tag.split()):
            group[0]['note'] = note
        if tag != group[-1].get('label'):
            group[-1]['tag'] = tag
        for k, cell in enumerate(group):
            cell['beat'], cell['share'] = n, k / len(group)
            cells.append(cell)
    return cells


def brighten(path):
    """Lift a dark AI picture: on the brown board a black print says nothing."""
    from PIL import Image, ImageOps
    with Image.open(path) as opened:
        picture = ImageOps.autocontrast(opened.convert('RGB'), cutoff=1, preserve_tone=True)
    mean = float(np.asarray(picture.convert('L')).mean()) / 255
    if 0.02 < mean < 0.42:
        power = max(0.5, math.log(0.42) / math.log(mean))
        picture = picture.point([round(255 * (v / 255) ** power) for v in range(256)] * 3)
    picture.save(path, 'JPEG', quality=93)


def phrases(text, most=4):
    """Caption groups: break at punctuation first, then into even groups of at most `most` words."""
    for part in re.split(r'(?<=[,।?!…])\s*|\.{2,}\s*', text):
        words = [w for w in part.split() if re.search(r'\w', w)]
        groups = -(-len(words) // most)
        for i in range(groups):
            yield ' '.join(words[round(i * len(words) / groups):round((i + 1) * len(words) / groups)])


def captions(segments):
    clock = lambda t: f'{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}'
    out = ['[Script Info]', 'ScriptType: v4.00+', 'PlayResX: 1080', 'PlayResY: 1920', '', '[V4+ Styles]',
           'Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, '
           'Alignment, MarginL, MarginR, MarginV',
           'Style: C,Mukta,92,&H00FFFFFF,&H00101010,&H80000000,-1,1,7,2,2,60,60,320', '', '[Events]',
           'Format: Layer, Start, End, Style, Text']
    for seg in segments:
        parts = list(phrases(seg['vo']))
        total, t = sum(map(len, parts)) or 1, seg['start']
        for part in parts:
            end = t + (seg['end'] - seg['start']) * len(part) / total
            out.append(f'Dialogue: 0,{clock(t)},{clock(end)},C,{part.rstrip(",।")}')
            t = end
    return '\n'.join(out) + '\n'


def _engine(script, project, *args):
    """Run one engine script. It is other people's code, so it sees none of our keys."""
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'LANG', 'SYSTEMROOT', 'TEMP', 'TMPDIR', 'LD_LIBRARY_PATH', 'PYTHONPATH') if k in os.environ}
    done = subprocess.run([sys.executable, str(ENGINE / f'{script}.py'), '--project', str(project), *map(str, args)],
                          env={**env, 'PYTHONUTF8': '1'}, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=2400)
    if done.returncode:
        raise RuntimeError(f'{script} failed: {(done.stderr or done.stdout)[-1200:]}')
    return done.stdout


def _world(project):
    import importlib.util
    spec = importlib.util.spec_from_file_location('wall_make_map', ENGINE / 'make_map.py')
    maker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(maker)
    return maker.features(maker.load(WORLD, Path(project) / 'assets' / 'data'), 'countries')


def assemble(work, beats, output, topic, facts, sources, log=print, speed=1.08):
    """Spoken beats -> finished vertical MP4. Returns {seconds, credits, used}; raises when it cannot be made."""
    project = Path(work).resolve()
    shutil.rmtree(project, ignore_errors=True)
    for folder in ('assets/photos', 'audio'):
        (project / folder).mkdir(parents=True)
    shutil.copytree(KIT / 'fonts', project / 'fonts')
    shutil.copy(project / 'fonts' / 'label.ttf', project / 'fonts' / 'mono.ttf')
    for name in ('scene.py', 'hindi.py'):
        shutil.copy(KIT / name, project / name)

    photos = candidates(topic, facts, sources, log)
    picks = choose(topic, beats, facts, photos, log)
    if picks.get('map'):
        try:
            spec = map_spec(picks['map']['places'], _world(project), coordinates, log)
            if spec:
                (project / 'map.json').write_text(json.dumps(spec), encoding='utf-8')
                _engine('make_map', project)
                picks['map']['map'] = 'story'
            else:
                picks['map'] = None
        except Exception as error:
            log(f'Map skipped: {str(error)[:200]}')
            picks['map'] = None

    cells, listed, credits, used = cells_for(beats, picks), [], [], {}
    for n, cell in enumerate(cells):
        if cell['kind'] == 'photo':
            photo = photos[cell['photo'] - 1]
            try:
                request = Request(photo['url'], headers={'User-Agent': 'creator-autopilot/1.0 (documentary picture research)'})
                with urlopen(request, timeout=90) as response:
                    (project / 'assets' / 'photos' / f'{n}.jpg').write_bytes(response.read())
                credits.append({k: photo[k] for k in ('title', 'credit', 'licence', 'page')})
                used['archive'] = used.get('archive', 0) + 1
            except Exception as error:
                log(f'Photo {photo["title"][:50]} not downloaded ({error}); an AI picture takes its place')
                cell.update(kind='ai', prompt=beats[cell['beat'] - 1]['visual'], label=AI_LABEL, ring=False)
        if cell['kind'] == 'ai':
            maker = media.image(cell['prompt'], project / 'assets' / 'photos' / f'{n}.jpg', vertical=True, style=PRINT_STYLE)
            brighten(project / 'assets' / 'photos' / f'{n}.jpg')
            used[maker] = used.get(maker, 0) + 1
        if cell['kind'] in ('photo', 'ai'):
            cell['id'] = f'P{n:02d}'
            listed.append({'id': cell['id'], 'file': f'{n}.jpg', 'kind': 'photo' if cell['kind'] == 'photo' else 'color',
                           **({'crop': [0, 0.1, 1, 0.82]} if cell['kind'] == 'ai' else {})})
    log(f'On the wall: {len(cells)} things; pictures {used}; map {bool(picks.get("map"))}')
    (project / 'photos.json').write_text(json.dumps({'grade': 'bw', 'photos': listed}), encoding='utf-8')

    rate, cursor, track, segments, moods = media.RATE, 0.3, [np.zeros(int(media.RATE * 0.3), np.float32)], [], []
    for n, beat in enumerate(beats, 1):
        if not beat.get('narration'):
            continue
        voice, start = media.speak(beat['narration'], speed), cursor
        beat['start'] = start
        if not moods or moods[-1][1] != (beat.get('mood') or 'tension'):
            moods.append((start, beat.get('mood') or 'tension'))
        track += [voice, np.zeros(int(rate * 0.22), np.float32)]
        segments.append({'id': n, 'start': round(start, 3), 'end': round(start + len(voice) / rate, 3), 'vo': beat['narration']})
        cursor += len(voice) / rate + int(rate * 0.22) / rate
    ending = next(([b['big_word'], b.get('line') or ''] for b in beats if b.get('card')), None)
    total = segments[-1]['end'] + (3.4 if ending else 2.4)
    narration = np.concatenate(track)
    narration = np.pad(narration, (0, max(0, int(total * rate) - narration.size)))
    media.write_wav(narration, project / 'audio' / 'narration.wav')
    from core import sound
    media.write_wav(sound.score(total, moods), project / 'audio' / 'music.wav')
    (project / 'audio' / 'timing.json').write_text(json.dumps({'total_duration': round(total, 3), 'segments': segments}), encoding='utf-8')
    spans = {s['id']: s for s in segments}
    for cell in cells:
        span = spans[cell['beat']]
        cell['t'] = round(span['start'] + (span['end'] - span['start']) * cell['share'], 3)
        rest = span['end'] - cell['t']
        cell['tag_t'] = round(cell['t'] + min(1.0, rest * 0.35), 3)
    (project / 'plan.json').write_text(json.dumps({'cells': cells, 'speech_end': segments[-1]['end'], 'ending': ending},
                                                  ensure_ascii=False), encoding='utf-8')
    (project / 'captions.ass').write_text(captions(segments), encoding='utf-8')

    _engine('prep_assets', project)
    size = ('--size', '1080x1920')
    _engine('render', project, *size, '--cues')
    _engine('build_sfx', project)
    _engine('mix_soundtrack', project, '--voice', 'audio/narration.wav', '--music', 'audio/music.wav', '--lufs', -14)
    log('Filming the wall')
    _engine('render', project, *size, '--crf', 16, '--out', project / 'raw.mp4', '--audio', project / 'audio' / 'mix.m4a')
    media.run('-i', project / 'raw.mp4', '-vf', 'ass=captions.ass:fontsdir=fonts', '-c:v', 'libx264', '-crf', 21,
              '-maxrate', '9M', '-bufsize', '16M', '-preset', 'medium', '-c:a', 'copy', '-movflags', '+faststart',
              Path(output).resolve(), cwd=project)
    return {'seconds': media.duration(output), 'credits': credits, 'used': used}
