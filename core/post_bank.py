"""Make the next days' feed photos ahead, right after the free image quotas refill.

A picture of the owner's avatar in the day's place is made and face-checked here, days before its post goes
out, and kept in assets/posts/ig-<date>-0.jpg with its caption in ig-<date>-0.json (the workflow commits them).
The day's post job then only signs and previews it, so a day with no free image quota left still gets its post.
Stops at the first picture no engine could make (quota gone) and tries again at the next run.
"""
import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import avatar_photo  # noqa: E402

POSTS = ROOT / 'assets' / 'posts'
SETTINGS = json.loads((ROOT / 'config' / 'settings.json').read_text(encoding='utf-8'))


def log(text):
    print(f'[{time.strftime("%H:%M:%S")}] {text}', flush=True)


def today():
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=SETTINGS['timezone_offset_minutes'])).date()


def ready(post_id):
    return (POSTS / f'{post_id}.jpg').exists() and (POSTS / f'{post_id}.json').exists()


def make(date):
    from instagram import make as ig
    post_id = f'ig-{date}-0'
    job = {'id': post_id, 'date': str(date), 'kind': 'photo'}
    _, plan = ig.day_plan(job)
    text = ig.banked(job, ('pose', 'caption', 'hashtags')) or ig.plan_photo(job)
    picture = POSTS / f'{post_id}.jpg'
    engine, look, score = avatar_photo.scene(plan.get('outfit', 'a casual shirt with jeans'),
                                             plan.get('place', plan.get('theme', 'nature')), text['pose'],
                                             picture, date.toordinal(), log=log)
    for leftover in POSTS.glob('candidate_*.jpg'):
        leftover.unlink()
    (POSTS / f'{post_id}.json').write_text(json.dumps(
        {'text': text, 'engine': engine, 'look': look, 'face_match': score, 'made': time.strftime('%Y-%m-%d %H:%M')},
        ensure_ascii=False, indent=1), encoding='utf-8')
    log(f'{post_id}: picture kept ({engine}, {look}, face {score})')
    if plan.get('greeting'):  # festival day: its story picture too (full 9:16)
        story_id = f'ig-{date}-1'
        engine, look, score = avatar_photo.scene(plan.get('outfit', 'festive everyday kurta'), plan.get('place', plan['name']),
                                                 'He smiles warmly at the camera, celebrating.', POSTS / f'{story_id}.jpg',
                                                 date.toordinal() + 3, log=log, width=1080, height=1920)
        (POSTS / f'{story_id}.json').write_text(json.dumps({'engine': engine, 'look': look, 'face_match': score},
                                                           indent=1), encoding='utf-8')
        for leftover in POSTS.glob('candidate_*.jpg'):
            leftover.unlink()


def main(days=3):
    POSTS.mkdir(parents=True, exist_ok=True)
    start = today()
    for old in POSTS.glob('ig-*'):  # posts whose day has passed are not needed any more
        try:
            if dt.date.fromisoformat(old.name[3:13]) < start:
                old.unlink()
        except ValueError:
            pass
    if SETTINGS['instagram'].get('daily') != 'post_story':
        return log('daily post is off')
    for ahead in range(0, days + 1):
        date = start + dt.timedelta(days=ahead)
        if ready(f'ig-{date}-0'):
            continue
        try:
            make(date)
        except RuntimeError as error:
            for leftover in POSTS.glob('candidate_*.jpg'):
                leftover.unlink()
            log(f'ig-{date}-0 not made yet: {error}')
            break  # the free quotas are spent for now; the next run continues


if __name__ == '__main__':
    main()
