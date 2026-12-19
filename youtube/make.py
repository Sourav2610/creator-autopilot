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

from core import ai, media, telegram, worker_api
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


def pictures(beats, folder, vertical):
    folder.mkdir(parents=True, exist_ok=True)
    used = {}
    for index, beat in enumerate(beats):
        path = folder / f'img{index:03d}.jpg'
        source = media.image(beat['visual'], path, vertical=vertical)
        used[source] = used.get(source, 0) + 1
        beat['picture'] = path
    log(f'Images: {used}')
    return used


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
    found = research.collect(topic)
    if len(found['material']) < 800:
        found['material'] += '\n' + ai.ask(f'Write 400 words of accurate, well-known background facts (English) about: {topic}. '
                                            'Only widely documented facts; say "reportedly" for disputed points.')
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
        written = script.short(topic, found['material'], int(job.get('part', 1)), parts, previous)
        beats = written['beats']
        if parts > 1 and int(job.get('part', 1)) < parts:
            beats.append({'narration': '', 'big_word': f'भाग {int(job["part"]) + 1} कल…', 'line': '', 'card': True,
                          'visual': beats[-1]['visual'], 'sfx': 'whoosh'})
        title, description, tags = written['title'], written['description'], written.get('tags', [])
    else:
        film = script.long_film(topic, found['material'], kind, previous)
        beats = []
        for number, chapter in enumerate(film['chapters'], 1):
            beats.append({'narration': '', 'big_word': chapter['heading'][:40], 'line': f'अध्याय {number}',
                          'card': True, 'visual': chapter['beats'][0]['visual'], 'sfx': 'impact'})
            beats.extend(chapter['beats'])
        title, description, tags = film['title'], film['description'], film.get('tags', [])
    worker_api.report(job['id'], 'progress', f'Script ready: {title} ({len(beats)} beats)', title=title)

    log('Generating pictures')
    sources = pictures(beats, OUT / 'images', vertical)
    log('Recording voice and rendering')
    OUT.mkdir(exist_ok=True)
    video = OUT / 'video.mp4'
    seconds = media.assemble(OUT / 'work', beats, video, vertical=vertical,
                             brand=SETTINGS['youtube']['channel_name'], log=log)
    log(f'Rendered {seconds:.1f}s, {video.stat().st_size / 1e6:.1f} MB')
    if not vertical:
        thumbnail(next(b['picture'] for b in beats if not b.get('card')), title, OUT / 'thumbnail.jpg')

    hashtags = ' '.join('#' + t.replace(' ', '') for t in (tags[:3] if vertical else []))
    full_description = (f'{description}\n\n{SETTINGS["youtube"]["series_name"]} | {SETTINGS["youtube"]["channel_name"]}\n'
                        + ('Sources:\n' + '\n'.join(found['sources']) + '\n' if found['sources'] else '')
                        + 'Visuals are AI-generated illustrations; narration voice is synthetic.\n'
                        + (f'\n#Shorts {hashtags}' if vertical else ''))
    meta = {'title': title[:100], 'description': full_description[:4900], 'tags': tags[:15],
            'vertical': vertical, 'seconds': round(seconds, 1), 'images': sources,
            'summary': written.get('summary', '') if kind == 'short' else ''}
    (OUT / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')

    if kind == 'short' and job.get('story'):
        key, _ = story_key(job)
        saved.setdefault('parts', {})[str(job.get('part', 1))] = meta['summary'] or title
        saved['topic'] = topic
        worker_api.memory_put(f'story:{key}', saved)

    minutes = f'{int(seconds // 60)}:{int(seconds % 60):02d}'
    caption = f'▶️ {kind.upper()} preview ({minutes})\n{title}\nVersion {job.get("attempt", 1)} | ID {job["id"]}'
    try:
        telegram.video(media.fit_for_telegram(video, OUT / 'preview.mp4'), caption)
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
