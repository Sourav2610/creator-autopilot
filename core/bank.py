"""Content bank: write the coming week's scripts and shayari while the free AI quota is open.

The daily jobs then only render (voice, pictures, video) and need no AI on their day, so a day when every free
AI provider is out of quota still gets its videos. Packs live in Worker memory as pack:<job id> (14 days).
Runs several times a day; each run fills the next empty slots in date order and stops politely when the
free quota runs out, sending the owner a short Telegram report of what is ready and what is still missing.
"""
import datetime as dt
import json
import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import film, telegram, worker_api  # noqa: E402

SETTINGS = json.loads((ROOT / 'config' / 'settings.json').read_text(encoding='utf-8'))
DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
QUOTA = ('Every AI provider failed', 'No AI provider', 'quota', 'exceeded', '429')
KIND_HI = {'short': 'Short', 'long': 'Long video', 'documentary': 'Documentary', 'reel': 'Reel',
           'photo': 'Insta post', 'story': 'Insta story'}


def log(text):
    print(f'[{dt.datetime.now():%H:%M:%S}] {text}', flush=True)


def now():
    return dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=SETTINGS['timezone_offset_minutes'])


def today():
    return now().date()


def slots(days):
    """The coming days' slots, with the same ids the Worker gives them (schedule.js)."""
    out = []
    first = 2 if now().hour >= SETTINGS['youtube']['produce_hour'] else 1  # tomorrow's jobs are already made
    for ahead in range(first, days + 1):
        date = today() + dt.timedelta(days=ahead)
        for index, slot in enumerate([] if SETTINGS['youtube'].get('only_films')  # owner, 2026-12-27
                                     else SETTINGS['youtube']['week'].get(DAYS[date.weekday()], [])):
            if slot.get('from', '') > str(date):
                continue
            item = {**slot, 'platform': 'youtube', 'id': f'yt-{date}-{index}', 'date': str(date)}
            if not film.scheduled(item):  # a finished film needs no script
                out.append(item)
        if SETTINGS['instagram'].get('paused'):  # owner, 2026-12-21: no Instagram writing while it is paused
            continue
        if SETTINGS['instagram'].get('daily') == 'post_story':
            from instagram import make as ig
            plan = ig.day_plan({'date': str(date), 'id': f'ig-{date}-0'})[1]
            if not plan.get('stock') or ig.first_round(date):  # not started, or its words are already written
                continue
            out.append({'platform': 'instagram', 'kind': 'photo', 'id': f'ig-{date}-0', 'date': str(date),
                        'theme': plan.get('theme', '')})
            if SETTINGS['instagram'].get('story') is not False and str(date) not in SETTINGS['instagram'].get('festivals', {}):
                out.append({'platform': 'instagram', 'kind': 'story', 'id': f'ig-{date}-1', 'date': str(date),
                            'theme': plan.get('story', '')})
        if SETTINGS['instagram'].get('daily') == 'reel':
            topics = SETTINGS['instagram']['reel_topics']
            out.append({'platform': 'instagram', 'kind': 'reel', 'id': f'ig-{date}-0', 'date': str(date),
                        'topic': topics[date.toordinal() % len(topics)]})
    return sorted(out, key=lambda s: s['kind'] in ('long', 'documentary'))  # daily items first, films with what is left


def has_pack(slot):
    try:
        return bool(worker_api.memory_get(f'pack:{slot["id"]}'))
    except Exception:
        return False


def write_youtube(slot):
    from youtube import make
    return make.write({**slot, 'banking': True})


def write_reel(slot):
    from instagram import make
    poem = make.write_shayari(slot['topic'], worker_api.guidance(), slot['id'])
    make.remember_used(str((poem.get('lines') or [''])[0]))  # the rest of the week must not repeat it
    return poem


def write_photo(slot):
    from instagram import make
    return make.plan_photo(slot)


def write_story(slot):
    from instagram import make
    text = make.plan_story(slot)
    make.remember_used(f'story: {text["lines"][0]}')
    return text


def fill(days, log=log):
    ready, made, missing, stopped = [], [], [], ''
    for slot in slots(days):
        if has_pack(slot):
            ready.append(slot)
            continue
        if stopped:
            missing.append((slot, stopped))
            continue
        log(f'Writing {slot["id"]} ({slot["kind"]})')
        try:
            pack = {'reel': write_reel, 'photo': write_photo, 'story': write_story}.get(slot['kind'], write_youtube)(slot)
            worker_api.memory_put(f'pack:{slot["id"]}', pack, days=14)
            made.append(slot)
            log(f'Banked {slot["id"]}: {pack.get("title") or (pack.get("packed") or {}).get("title", "")}')
        except Exception as error:
            traceback.print_exc()
            reason = f'{type(error).__name__}: {error}'[:200]
            missing.append((slot, reason))
            if any(word in str(error) for word in QUOTA):
                stopped = 'AI kota khatam, agli baari mein likhega'
    return ready, made, missing


def report(ready, made, missing):
    total = len(ready) + len(made) + len(missing)
    lines = [f'📦 Content bank: agle {SETTINGS["bank"]["days"]} din ke {total} mein se '
             f'{len(ready) + len(made)} taiyaar (aaj {len(made)} naye likhe).']
    for slot in made:
        lines.append(f'✅ {slot["date"]} {KIND_HI.get(slot["kind"], slot["kind"])}')
    for slot, reason in missing[:8]:
        lines.append(f'⏳ {slot["date"]} {KIND_HI.get(slot["kind"], slot["kind"])}: {reason[:120]}')
    if not missing:
        lines.append('Poora hafta likha ja chuka hai. Roz sirf video banegi, AI kota khatam ho tab bhi.')
    telegram.message('\n'.join(lines)[:4000])


def main():
    days = int(os.environ.get('BANK_DAYS') or SETTINGS.get('bank', {}).get('days', 7))
    ready, made, missing = fill(days)
    log(f'ready {len(ready)}, made {len(made)}, missing {len(missing)}')
    if made or missing or os.environ.get('BANK_REPORT'):
        report(ready, made, missing)


if __name__ == '__main__':
    main()
