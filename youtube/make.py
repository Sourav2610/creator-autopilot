"""Produce one YouTube item (short, long or documentary) from a Worker job.

Usage (GitHub Actions): python -m youtube.make  with JOB and PAYLOAD in the environment.
Writes out/video.mp4, out/meta.json and (for long films) out/thumbnail.jpg, sends a preview
to Telegram and reports `ready` to the Worker. Uploading happens later in publish.yml.
"""
import datetime as dt
import json
import os
from pathlib import Path
import sys
import time

from core import ai, cinema, host, media, telegram, worker_api
from youtube import research, script

ROOT = Path(__file__).resolve().parent.parent
SETTINGS = json.loads((ROOT / 'config' / 'settings.json').read_text(encoding='utf-8'))
OUT = Path(os.environ.get('OUT_DIR', 'out'))
STORY_INDEX = {'A': 0, 'B': 1, 'C': 2}


def log(text):
    print(f'[{time.strftime("%H:%M:%S")}] {text}', flush=True)


def story_key(job):
    date = dt.date.fromisoformat(job.get('date') or dt.date.today().isoformat())
    year, week, _ = date.isocalendar()
    return f'{year}-w{week:02d}-{job.get("story", "X")}', week


def pick_topic(job):
    """Scheduled slots carry no topic: rotate through evergreen topics, or use a fresh trend."""
    if job.get('topic'):
        return job['topic']
    key, week = story_key(job)
    saved = worker_api.memory_get(f'story:{key}')
    if saved and saved.get('topic'):
        return saved['topic']
    topics = SETTINGS['youtube']['evergreen_topics']
    topic = topics[(week * 3 + STORY_INDEX.get(job.get('story'), 0)) % len(topics)]
    if job.get('story') == 'B':  # one story a week follows the news when there is a strong one
        try:
            headlines = research.trending()
            choice = ai.ask(
                'From these Indian news headlines, pick one story that would make a gripping, factual, '
                'non-hateful Hindi suspense documentary for a general audience (crime mystery, investigation, '
                'espionage, disaster, history). Avoid ongoing elections, communal conflict and personal tragedy '
                'of private people. Return JSON {"topic": short Hinglish topic or "" if none is suitable}.\n'
                + '\n'.join(f'- {h}' for h in headlines), json_mode=True)
            topic = choice.get('topic') or topic
        except Exception as error:
            log(f'Trend pick skipped: {error}')
    worker_api.memory_put(f'story:{key}', {'topic': topic, 'parts': {}})
    return topic


def previous_parts(job):
    if job.get('kind') == 'short' and job.get('story'):
        key, _ = story_key(job)
        saved = worker_api.memory_get(f'story:{key}') or {}
        return saved, ' | '.join(saved.get('parts', {}).get(str(n), '') for n in range(1, int(job.get('part', 1))))
    if job.get('story'):
        key, _ = story_key(job)
        saved = worker_api.memory_get(f'story:{key}') or {}
        return saved, ' | '.join(saved.get('parts', {}).values())
    return {}, ''


DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
DAYS_HI = ['सोमवार', 'मंगलवार', 'बुधवार', 'गुरुवार', 'शुक्रवार', 'शनिवार', 'रविवार']


def full_film_slot(job):
    """When this story's full film goes live (same week, from the schedule): Hindi and English labels."""
    if not job.get('story'):
        return None
    date = dt.date.fromisoformat(job.get('date') or dt.date.today().isoformat())
    monday = date - dt.timedelta(days=date.weekday())
    for index, day in enumerate(DAYS):
        for slot in SETTINGS['youtube']['week'].get(day, []):
            if slot['kind'] != 'short' and slot.get('story') == job['story']:
                when = monday + dt.timedelta(days=index)
                hour, minute = map(int, slot['time'].split(':'))
                part = 'सुबह' if hour < 12 else 'दोपहर' if hour < 16 else 'शाम' if hour < 19 else 'रात'
                clock = f'{hour % 12 or 12}' + (f':{minute:02d}' if minute else '')
                return {'hi': f'{DAYS_HI[index]} {part} {clock} बजे',
                        'en': f'{when.strftime("%A %d %b")}, {slot["time"]} IST'}
    return None


def pictures(beats, folder, vertical, both=True):
    """One picture per visual. Shorts use both visuals of a beat; long films the second on every third beat."""
    folder.mkdir(parents=True, exist_ok=True)
    used, count = {}, 0
    for index, beat in enumerate(beats):
        if beat.get('source_card'):
            continue
        prompts = [beat['visual']] + ([beat['visual2']] if beat.get('visual2') and (both or index % 3 == 1) else [])
        beat['pictures'] = []
        for prompt in prompts:
            path = folder / f'img{count:03d}.jpg'
            count += 1
            source = media.image(prompt, path, vertical=vertical)
            used[source] = used.get(source, 0) + 1
            beat['pictures'].append(path)
        beat['picture'] = beat['pictures'][0]
    for index, beat in enumerate(beats):  # a source card sits on a blurred copy of the next picture
        if beat.get('source_card'):
            following = next((b for b in beats[index + 1:] if b.get('pictures')), None) or \
                next(b for b in reversed(beats[:index]) if b.get('pictures'))
            beat['pictures'] = following['pictures'][:1]
    log(f'Images: {used}')
    return used


def add_host(beats, vertical):
    """Sourav's own face: it introduces every long film and sits behind the Short's closing card."""
    photos = host.host_photos(OUT / 'host', log=log)
    if not photos:
        log('No host photos yet: send clear face photos to the bot')
        return
    face = host.portrait(*photos[0], vertical=vertical)
    if vertical:
        for beat in beats:
            if beat.get('card') and beat is beats[-1]:
                beat['pictures'] = [face]
                beat['mood'] = 'warm'
    else:
        beats.insert(1, {'narration': 'नमस्कार, मैं हूँ सौरव महादेव, और आप देख रहे हैं कहानी का सबूत।',
                         'big_word': 'सौरव महादेव', 'line': 'कहानी का सबूत', 'pictures': [face],
                         'mood': 'warm', 'sfx': 'impact'})


def add_source_cards(beats, found, facts, limit):
    """Before the first beat that relies on a source, show that source on screen with the sentence it gave."""
    shown, out = set(), []
    for beat in beats:
        ref = str(beat.get('source') or '').split(',')[0].strip()
        if ref.startswith('S') and ref[1:].isdigit() and ref not in shown and len(shown) < limit:
            number = int(ref[1:]) - 1
            if 0 <= number < len(found['sources']):
                claims = ' '.join(f.get('fact', '') for f in facts.get('facts', [])
                                  if ref in [x.strip() for x in str(f.get('source', '')).split(',')])
                quote = cinema.find_quote(found['texts'][number], claims)
                if not quote:
                    quote = next((s for s in found['texts'][number].split('. ') if 60 < len(s) < 300), '')
                if quote:
                    out.append({'source_card': {'source': found['sources'][number], 'quote': quote.strip()},
                                'mood': 'news', 'narration': '', 'big_word': '', 'line': ''})
                    shown.add(ref)
        out.append(beat)
    return out


def thumbnail(picture, title, path):
    words = title.split()
    text = ' '.join(words[:5]) if len(' '.join(words[:5])) <= 32 else ' '.join(words[:3])
    work = path.parent
    (work / 'thumb.txt').write_text(text, encoding='utf-8')
    font = media._local(work, media.FONT)
    media.run('-i', Path(picture).resolve(), '-vf',
              'scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,eq=contrast=1.2:saturation=1.1,'
              'vignette=PI/3.5,drawbox=x=0:y=ih*0.58:w=iw:h=ih*0.42:color=black@0.55:t=fill,'
              f'drawtext=fontfile={font}:textfile=thumb.txt:expansion=none:fontcolor=0xFFD23F:fontsize=92:'
              'x=(w-tw)/2:y=h*0.7:borderw=6:bordercolor=black',
              '-frames:v', 1, '-q:v', 3, path.name, cwd=work)


def make(job):
    kind = job.get('kind', 'short')
    vertical = kind == 'short'
    topic = pick_topic(job)
    job['topic'] = topic
    log(f'{job["id"]}: {kind} on "{topic}"')
    worker_api.report(job['id'], 'progress', f'Research: {topic}', topic=topic)
    plan = script.search_plan(topic)
    found = research.collect(topic, plan, plan.get('keys'), extra_urls=job.get('sources'))
    log(f'Sources found: {len(found["sources"])}')
    facts = script.fact_sheet(topic, found['material']) if found['sources'] else {'enough': False}
    if not facts.get('enough') or len(found['sources']) < 2:
        raise RuntimeError(f'Not enough reliable sources for "{topic}" ({len(found["sources"])} found). '
                           'Nothing was invented; send source links with /banao or pick another topic.')
    names = ', '.join(p.get('name', '') for p in facts.get('people', [])[:6])
    log(f'Fact sheet: {len(facts.get("facts", []))} facts; people: {names}')
    worker_api.report(job['id'], 'progress', f'{len(found["sources"])} sources, {len(facts["facts"])} facts. '
                      f'Log: {names}', topic=topic)
    try:
        learned = worker_api.memory_get('learnings') or {}
        if learned.get('rules'):
            found['material'] = ('Channel rules learned from last week\'s analytics (follow them): '
                                 + '; '.join(learned['rules']) + '\n\n' + found['material'])
    except Exception as error:
        log(f'Learnings unavailable: {error}')
    if job.get('brief'):
        found['material'] = f'Owner feedback for this version (follow it): {job["brief"]}\n\n' + found['material']
    saved, previous = previous_parts(job)

    if kind == 'short':
        parts = 3 if job.get('story') else 1
        written = script.short(topic, found['material'], int(job.get('part', 1)), parts, previous, facts)
        beats = written['beats']
        full = full_film_slot(job)
        part = int(job.get('part', 1))
        if parts > 1 and part < parts:
            beats.append({'narration': '', 'big_word': f'भाग {part + 1} कल…',
                          'line': f'पूरी कहानी: {full["hi"]}' if full else '', 'card': True,
                          'visual': beats[-1]['visual'], 'sfx': 'whoosh'})
        elif full:
            beats.append({'narration': '', 'big_word': 'पूरी कहानी', 'line': full['hi'], 'card': True,
                          'visual': beats[-1]['visual'], 'sfx': 'whoosh'})
        title, description, tags = written['title'], written['description'], written.get('tags', [])
    else:
        film = script.long_film(topic, found['material'], kind, previous, facts)
        beats = []
        for number, chapter in enumerate(film['chapters'], 1):
            beats.append({'narration': '', 'big_word': chapter['heading'][:40], 'line': f'अध्याय {number}',
                          'card': True, 'visual': chapter['beats'][0]['visual'], 'sfx': 'impact'})
            beats.extend(chapter['beats'])
        title, description, tags = film['title'], film['description'], film.get('tags', [])
    worker_api.report(job['id'], 'progress', f'Script ready: {title} ({len(beats)} beats)', title=title)

    cinematic = SETTINGS['youtube'].get('style', 'cinematic') == 'cinematic'
    if cinematic:
        beats = add_source_cards(beats, found, facts, 1 if vertical else 6)
    log('Generating pictures')
    sources = pictures(beats, OUT / 'images', vertical, both=vertical)
    if cinematic:
        add_host(beats, vertical)
    log('Recording voice and rendering')
    OUT.mkdir(exist_ok=True)
    video = OUT / 'video.mp4'
    render = cinema.assemble if cinematic else media.assemble
    seconds = render(OUT / 'work', beats, video, vertical=vertical, brand=SETTINGS['youtube']['channel_name'], log=log)
    log(f'Rendered {seconds:.1f}s, {video.stat().st_size / 1e6:.1f} MB')
    if not vertical:
        thumbnail(next(b['picture'] for b in beats if not b.get('card') and b.get('picture')), title, OUT / 'thumbnail.jpg')

    hashtags = ' '.join('#' + t.replace(' ', '') for t in (tags[:3] if vertical else []))
    full = full_film_slot(job) if vertical else None
    source_list = '\n'.join(f'{n}. {s["title"][:90]}\n   {s["url"]}' for n, s in enumerate(found['sources'], 1))
    full_description = (
        f'{description}\n\n'
        + (f'🎬 Poori kahani (full video): {full["en"]} — isi channel par.\n\n' if full else '')
        + f'{SETTINGS["youtube"]["series_name"]} | {SETTINGS["youtube"]["channel_name"]}\n\n'
        + f'📚 Sources (is video ki har baat inhi public sources par aadharit hai):\n{source_list}\n\n'
        + 'Kahani kehne ka andaaz hamara hai; tathya upar diye sources se liye gaye hain. Jo baatein sources mein '
          'daave ya aarop ke roop mein hain, unhe daave ki tarah hi bataya gaya hai. Visuals AI se bane '
          'illustrations hain, asli tasveerein nahi; aawaz synthetic hai.\n'
        + (f'\n#Shorts {hashtags}' if vertical else ''))
    meta = {'title': title[:100], 'description': full_description[:4900], 'tags': tags[:15],
            'sources': found['sources'], 'facts': facts,
            'vertical': vertical, 'seconds': round(seconds, 1), 'images': sources,
            'summary': written.get('summary', '') if kind == 'short' else ''}
    (OUT / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')

    if kind == 'short' and job.get('story'):
        key, _ = story_key(job)
        saved.setdefault('parts', {})[str(job.get('part', 1))] = meta['summary'] or title
        saved['topic'] = topic
        worker_api.memory_put(f'story:{key}', saved)

    minutes = f'{int(seconds // 60)}:{int(seconds % 60):02d}'
    caption = (f'▶️ {kind.upper()} preview ({minutes}) — exactly what goes on YouTube\n{title}\n'
               f'Version {job.get("attempt", 1)} | ID {job["id"]}')
    people = ', '.join(f'{p.get("name_hi") or p.get("name")} ({p.get("role", "")[:40]})' for p in facts.get('people', [])[:8])
    check_note = (f'🔎 Fact check: {title}\nLog (sources ke mutabik): {people or "—"}\n\n'
                  f'Sources ({len(found["sources"])}):\n' + '\n'.join(f'{n}. {s["url"]}' for n, s in enumerate(found['sources'], 1)))
    try:
        telegram.video(media.fit_for_telegram(video, OUT / 'preview.mp4'), caption)
        telegram.message(check_note[:4000])
        if not vertical:
            telegram.photo(OUT / 'thumbnail.jpg', 'Thumbnail')
    except Exception as error:
        log(f'Telegram preview failed: {error}')
    return meta


def main():
    job = json.loads(os.environ.get('PAYLOAD') or '{}')
    job['id'] = os.environ.get('JOB') or job.get('id') or f'yt-local-{int(time.time())}'
    try:
        meta = make(job)
        worker_api.report(job['id'], 'ready', f'{meta["title"]} ({meta["seconds"]}s)', title=meta['title'],
                          topic=job.get('topic'), run_id=os.environ.get('GITHUB_RUN_ID', ''),
                          platform='youtube', kind=job.get('kind', 'short'),
                          artifact=f'youtube-{job["id"]}')
    except Exception as error:
        log(f'FAILED: {error!r}')
        try:
            worker_api.report(job['id'], 'failed', f'{type(error).__name__}: {error}'[:500])
        finally:
            sys.exit(1)


if __name__ == '__main__':
    main()
