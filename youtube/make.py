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

from core import ai, cinema, film as handmade, host, media, telegram, wall, worker_api
from youtube import radar, research, script, seo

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
    """Scheduled slots carry no topic: the radar finds a fresh one (owner queue first, never a repeat)."""
    if job.get('topic'):
        return job['topic']
    key, _ = story_key(job)
    saved = worker_api.memory_get(f'story:{key}')
    if saved and saved.get('topic'):
        return saved['topic']
    topic = radar.choose(job.get('story', 'A'), SETTINGS['youtube']['evergreen_topics'], log=log)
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
    if not job.get('story') or SETTINGS['youtube'].get('only_films'):  # never promise a film that is not made
        return None
    date = dt.date.fromisoformat(job.get('date') or dt.date.today().isoformat())
    monday = date - dt.timedelta(days=date.weekday())
    for index, day in enumerate(DAYS):
        for slot in SETTINGS['youtube']['week'].get(day, []):
            when = monday + dt.timedelta(days=index)
            if slot['kind'] != 'short' and slot.get('story') == job['story'] and slot.get('from', '') <= when.isoformat():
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
        if beat.get('source_card') or beat.get('graphic'):  # cards drawn over nothing need no picture of their own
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
        if beat.get('source_card') or beat.get('graphic'):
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
        return None
    face = host.portrait(*photos[0], vertical=vertical)
    thumb_face = host.portrait(*photos[0], vertical=True)
    if vertical:
        for beat in beats:
            if beat.get('card') and beat is beats[-1]:
                beat['pictures'] = [face]
                beat['mood'] = 'warm'
    else:
        beats.insert(1, {'narration': 'नमस्कार, मैं हूँ सौरव महादेव, और आप देख रहे हैं कहानी का सबूत।',
                         'big_word': 'सौरव महादेव', 'line': 'कहानी का सबूत', 'pictures': [face],
                         'mood': 'warm', 'sfx': 'impact'})
    return thumb_face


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


def pictures_note(credits, drawn=False):
    """What the viewer sees, honestly: `credits` is None for all-AI pictures, else the archive photos on the wall.
    `drawn`: a hand-made film, with real photos and our own drawings but no AI pictures."""
    if credits is None:
        return 'Visuals AI se bane illustrations hain, asli tasveerein nahi; aawaz synthetic hai.\n'
    note = ('Tasveerein asli archive se hain; naksha aur jahan "चित्रण" likha hai wo hamari drawing hai; aawaz synthetic hai.\n'
            if drawn else 'Jin tasveeron par "AI चित्रण" likha hai wo AI se bani hain, asli nahi; aawaz synthetic hai.\n')
    if credits:
        note += '\n🖼️ Photos:\n' + '\n'.join(f'{c["title"][:70]} — {c["credit"]} ({c["licence"]}) {c["page"]}' for c in credits) + '\n'
    return note


def progress(job, message, **extra):
    """Progress to the Worker; never while banking ahead (a report would create the job before its day)."""
    if not job.get('banking'):
        worker_api.report(job['id'], 'progress', message, **extra)


def write(job):
    """Research, fact sheet, script and SEO: every AI step of one item, returned as a pack (no rendering).

    The pack is kept in Worker memory as pack:<job id>, so the bank can write days ahead while the free AI quota
    is open and the day's job only renders."""
    kind = job.get('kind', 'short')
    vertical = kind == 'short'
    topic = pick_topic(job)
    job['topic'] = topic
    log(f'{job["id"]}: {kind} on "{topic}"')
    try:
        radar.remember(topic, kind)
    except Exception as error:
        log(f'Topic memory skipped: {error}')
    progress(job, f'Research: {topic}', topic=topic)
    # A film's script is written over several runs: its research and finished chapters wait in Worker memory.
    part = (worker_api.memory_get(f'film:{job["id"]}') or {}) if job.get('banking') and not vertical else {}
    if part.get('found'):
        plan, found, facts = part['plan'], part['found'], part['facts']
        log(f'Going on with the film script: {len((part.get("film") or {}).get("chapters", []))} chapters done')
    else:
        plan = script.search_plan(topic)
        found = research.collect(topic, plan, plan.get('keys'), extra_urls=job.get('sources'))
        log(f'Sources found: {len(found["sources"])}')
        facts = script.fact_sheet(topic, found['material']) if found['sources'] else {'enough': False}
    if not facts.get('enough') or len(found['sources']) < 2:
        raise RuntimeError(f'Not enough reliable sources for "{topic}" ({len(found["sources"])} found). '
                           'Nothing was invented; send source links with /banao or pick another topic.')
    names = ', '.join(p.get('name', '') for p in facts.get('people', [])[:6])
    log(f'Fact sheet: {len(facts.get("facts", []))} facts; people: {names}')
    progress(job, f'{len(found["sources"])} sources, {len(facts["facts"])} facts. '
                      f'Log: {names}', topic=topic)
    if job.get('banking') and not vertical and not part:
        part = {'plan': plan, 'facts': facts, 'found': {**found, 'material': found['material'][:16000]}}
        worker_api.memory_put(f'film:{job["id"]}', part, days=21)
    rules = worker_api.guidance()
    if rules:
        found['material'] = rules + '\n\n' + found['material']
    if job.get('brief'):
        found['material'] = f'Owner feedback for this version (follow it): {job["brief"]}\n\n' + found['material']
    saved, previous = previous_parts(job)

    summary = ''
    if kind == 'short':
        parts = int(job.get('parts', 3)) if job.get('story') else 1  # Sunday's Short is a one-part teaser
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
        summary = written.get('summary', '')
    else:
        film = script.long_film(topic, found['material'], kind, previous, facts, done=part.get('film'),
                                save=(lambda f: worker_api.memory_put(f'film:{job["id"]}', {**part, 'film': f}, days=21))
                                if job.get('banking') else None, limit=2 if job.get('banking') else 99)
        beats = []
        timeline, numbers = film.get('timeline') or [], film.get('numbers') or {}
        for number, chapter in enumerate(film['chapters'], 1):
            first = (chapter['beats'][0].get('narration') or '').split('।')[0]
            sub = first[:70] + ('…' if len(first) > 70 else '')
            # motion graphics by HyperFrames (core/graphics.py); the fields above them are the plain-card fallback
            beats.append({'narration': '', 'big_word': chapter['heading'][:40], 'line': f'अध्याय {number}', 'sub': sub,
                          'card': True, 'seconds': 3.2, 'visual': chapter['beats'][0]['visual'], 'sfx': 'impact',
                          'graphic': {'kind': 'chapter', 'label': f'अध्याय {number}', 'title': chapter['heading'][:60],
                                      'sub': sub}})
            count = numbers.get(str(number - 1))
            if count and len(chapter['beats']) > 2:  # the figure lands right after the beat that sets it up
                chapter['beats'].insert(2, {
                    'narration': '', 'big_word': f"{count['value']:,}", 'line': count['label'], 'card': True,
                    'seconds': 3.4, 'visual': chapter['beats'][1]['visual'], 'mood': chapter['beats'][1].get('mood'),
                    'graphic': {'kind': 'number', 'value': count['value'], 'label': count['label']}})
            beats.extend(chapter['beats'])
            if number == 1 and timeline:  # after the opening chapter: the whole story's dates at a glance
                beats.append({'narration': '', 'big_word': ' → '.join(p['year'] for p in timeline), 'line': 'समयरेखा',
                              'card': True, 'seconds': 2.2 + 0.9 * len(timeline), 'visual': chapter['beats'][-1]['visual'],
                              'graphic': {'kind': 'timeline', 'heading': 'समयरेखा', 'points': timeline}})
        title, description, tags = film['title'], film['description'], film.get('tags', [])
    packed = seo.package(topic, title, description, tags, facts, vertical, plan.get('keys') or [], log=log)
    if SETTINGS['youtube'].get('style', 'cinematic') == 'cinematic':
        beats = add_source_cards(beats, found, facts, 1 if vertical else 6)
    if kind == 'short' and job.get('story'):  # later parts build on this one, even when written days ahead
        key, _ = story_key(job)
        saved.setdefault('parts', {})[str(job.get('part', 1))] = summary or packed['title']
        saved['topic'] = topic
        worker_api.memory_put(f'story:{key}', saved)
    return {'topic': topic, 'kind': kind, 'beats': beats, 'packed': packed, 'facts': facts,
            'sources': found['sources'], 'summary': summary, 'written_at': time.strftime('%Y-%m-%d %H:%M')}


def get_pack(job):
    """The bank's pack for this job, unless the owner asked for a new version (feedback or a re-make)."""
    if job.get('brief') or int(job.get('attempt', 1)) > 1 or job.get('fresh'):
        return None
    try:
        pack = worker_api.memory_get(f'pack:{job["id"]}')
        return pack if pack and pack.get('beats') else None
    except Exception as error:
        log(f'Bank unavailable: {error}')
        return None


def make(job):
    kind = job.get('kind', 'short')
    vertical = kind == 'short'
    OUT.mkdir(exist_ok=True)
    video, made, name = OUT / 'video.mp4', None, handmade.scheduled(job)
    if name:  # a finished film from films/: needs no AI at all; see only_films for what happens if it breaks
        try:
            made = handmade.render(name, video, OUT / 'film', log=log)
        except Exception as error:
            if SETTINGS['youtube'].get('only_films'):
                raise  # owner, 2026-12-27: no automatic Short in its place; the Worker tries the film again and tells him
            log(f'Hand-made film {name} failed, making a normal Short: {error!r}')
    pack = handmade.pack(name) if made else get_pack(job)
    if made:
        log(f'Using the hand-made film {name}')
    elif pack:
        log(f'Using the written pack from the bank ({pack.get("written_at")}): no AI writing needed today')
    else:
        pack = write(job)
        try:
            worker_api.memory_put(f'pack:{job["id"]}', pack, days=14)
        except Exception as error:
            log(f'Pack not banked: {error}')
    topic, beats, packed, facts = pack['topic'], pack['beats'], pack['packed'], pack['facts']
    if vertical and beats and beats[-1].get('big_word') == 'पूरी कहानी' and not full_film_slot(job):
        beats = beats[:-1]  # written when a full film was still planned; never promise one that is not coming
    job['topic'] = topic
    found = {'sources': pack['sources']}
    title, description, tags = packed['title'], packed['description'], packed['tags']
    written = {'summary': pack.get('summary', '')}
    for beat in beats:  # JSON turned picture paths into strings; the renderer makes pictures afresh anyway
        beat.pop('picture', None)
    worker_api.report(job['id'], 'progress', f'Script ready: {title} ({len(beats)} beats)', title=title)

    style = SETTINGS['youtube'].get('style', 'cinematic')
    film = style == 'film'  # owner, 2026-12-20: calm movie-like films, as in his own Sumitra-Shiva videos
    cinematic = style in ('cinematic', 'film')
    face, credits = None, None
    if made:
        seconds, sources, credits = made['seconds'], made['used'], made['credits']
    elif vertical and (job.get('look') or SETTINGS['youtube'].get('short_look')) == 'wall':
        try:
            made = wall.assemble(OUT / 'wall', beats, video, topic, facts, found['sources'], log=log)
            seconds, sources, credits = made['seconds'], made['used'], made['credits']
        except Exception as error:  # the older look is the backup: a Short must never be missed over its style
            log(f'Evidence wall failed, using the film look: {error!r}')
    if credits is None:
        log('Generating pictures')
        sources = pictures(beats, OUT / 'images', vertical and not film, both=vertical)
        if cinematic and not film:
            try:
                face = add_host(beats, vertical)
            except Exception as error:  # the owner's face is a bonus; never lose the video over it
                log(f'Host shot skipped: {error!r}')
        log('Recording voice and rendering')
        if film:
            seconds = cinema.assemble(OUT / 'work', beats, video, vertical=vertical, brand=SETTINGS['youtube']['channel_name'],
                                      log=log, film=True, title=title[:100] if vertical else '')
        else:
            render = cinema.assemble if cinematic else media.assemble
            seconds = render(OUT / 'work', beats, video, vertical=vertical, brand=SETTINGS['youtube']['channel_name'], log=log)
    log(f'Rendered {seconds:.1f}s, {video.stat().st_size / 1e6:.1f} MB')
    chapters = []
    if not vertical:
        scene = next(b['picture'] for b in beats if not b.get('card') and isinstance(b.get('picture'), Path))
        look = seo.thumbnail(scene, packed['thumb'], OUT / 'thumbnail.jpg', face)
        log(f'Thumbnail: {packed["thumb"]} (contrast {look["contrast"]:.0f})')
        chapters = seo.chapter_lines(beats)
        if len(chapters) >= 3:
            description = description + '\n\n⏱️ Chapters\n' + '\n'.join(f'{seo.stamp(s)} {t}' for s, t in chapters)

    hashtags = ' '.join('#' + t for t in packed.get('hashtags', [])[:3])
    full = full_film_slot(job) if vertical else None
    source_list = '\n'.join(f'{n}. {s["title"][:90]}\n   {s["url"]}' for n, s in enumerate(found['sources'], 1))
    full_description = (
        f'{description}\n\n'
        + (f'🎬 Poori kahani (full video): {full["en"]} — isi channel par.\n\n' if full else '')
        + f'{SETTINGS["youtube"]["series_name"]} | {SETTINGS["youtube"]["channel_name"]}\n\n'
        + f'📚 Sources (is video ki har baat inhi public sources par aadharit hai):\n{source_list}\n\n'
        + 'Kahani kehne ka andaaz hamara hai; tathya upar diye sources se liye gaye hain. Jo baatein sources mein '
          'daave ya aarop ke roop mein hain, unhe daave ki tarah hi bataya gaya hai. ' + pictures_note(credits, drawn=bool(made))
        + (f'\n#Shorts {hashtags}' if vertical else f'\n{hashtags}'))
    meta = {'title': title[:100], 'description': full_description[:4900], 'tags': tags[:15],
            'keyword': packed.get('keyword', ''),
            'sources': found['sources'], 'facts': facts,
            'vertical': vertical, 'seconds': round(seconds, 1), 'images': sources,
            'summary': written.get('summary', '') if kind == 'short' else ''}
    english = seo.english(packed.get('en'))
    if english:
        meta['en'] = {**english, 'description': seo.english_text(english['description'], full_description)}
    meta['seo_problems'] = seo.check(meta, vertical, chapters if not vertical else None)
    if meta['seo_problems']:
        log(f'SEO check: {meta["seo_problems"]}')
    (OUT / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')


    minutes = f'{int(seconds // 60)}:{int(seconds % 60):02d}'
    caption = (f'▶️ {kind.upper()} preview ({minutes}) — exactly what goes on YouTube\n{title}\n'
               f'Version {job.get("attempt", 1)} | ID {job["id"]}')
    if made and (job.get('brief') or int(job.get('attempt', 1)) > 1):  # say so instead of silently ignoring the feedback
        caption += '\nYe Short pehle se haath se bani hai, isliye badlaav apne aap nahi hue. Badlaav Claude ke session mein honge.'
    people = ', '.join(f'{p.get("name_hi") or p.get("name")} ({p.get("role", "")[:40]})' for p in facts.get('people', [])[:8])
    seo_note = ('\n\n🏷️ SEO: ' + ('sab theek ✅' if not meta['seo_problems'] else '; '.join(meta['seo_problems']))
                + f'\nKeyword: {meta["keyword"]}\nTags: {", ".join(meta["tags"])}'
                + (f'\nEnglish title: {english["title"]}' if english else ''))
    check_note = (f'🔎 Fact check: {title}\nLog (sources ke mutabik): {people or "—"}\n\n'
                  f'Sources ({len(found["sources"])}):\n' + '\n'.join(f'{n}. {s["url"]}' for n, s in enumerate(found['sources'], 1)))
    try:
        preview = media.fit_for_telegram(video, OUT / 'preview.mp4')
        meta['preview_url'] = worker_api.store_media(preview, 'video/mp4', hours=72)
    except Exception as error:
        log(f'App preview upload skipped: {error}')
    try:
        telegram.video(media.fit_for_telegram(video, OUT / 'preview.mp4'), caption)
        telegram.message((check_note + seo_note)[:4000])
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
                          artifact=f'youtube-{job["id"]}', preview_url=meta.get('preview_url', ''))
    except Exception as error:
        import traceback
        traceback.print_exc()  # the doctor reads the traceback to find the file and line
        log(f'FAILED: {error!r}')
        try:
            worker_api.report(job['id'], 'failed', f'{type(error).__name__}: {error}'[:500])
        finally:
            sys.exit(1)


if __name__ == '__main__':
    main()
