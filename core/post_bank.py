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
        {'text': text, 'engine': engine, 'look': look, 'face_match': score, 'made': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M')},
        ensure_ascii=False, indent=1), encoding='utf-8')
    log(f'{post_id}: picture kept ({engine}, {look}, face {score})')


def make_story(date):
    """The evening story's picture (full 9:16): the festival scene, or the day's theme in a candid moment."""
    from instagram import make as ig
    story_id = f'ig-{date}-1'
    _, plan = ig.day_plan({'id': story_id, 'date': str(date), 'kind': 'story'})
    pose = 'He smiles warmly at the camera, celebrating.' if plan.get('greeting') else ig.STORY_POSE
    engine, look, score = avatar_photo.scene(plan.get('outfit', 'a casual shirt with jeans'),
                                             plan.get('place', plan.get('name') or plan.get('theme', 'nature')), pose,
                                             POSTS / f'{story_id}.jpg', date.toordinal() + 3, log=log,
                                             width=864, height=1536)
    (POSTS / f'{story_id}.json').write_text(json.dumps({'engine': engine, 'look': look, 'face_match': score},
                                                       indent=1), encoding='utf-8')
    for leftover in POSTS.glob('candidate_*.jpg'):
        leftover.unlink()
    log(f'{story_id}: story picture kept ({engine}, {look}, face {score})')


def remake_if_stale(date, log=log, n=0):
    """The Worker makes a day's post job the afternoon before; if that job was made before this picture
    existed (an old version, or held for no picture), make the job again now so it uses the picture."""
    import os
    from urllib.request import Request, urlopen
    post_id = f'ig-{date}-{n}'
    url, secret = os.environ.get('WORKER_URL', '').rstrip('/'), os.environ.get('WORKER_SECRET', '').strip()
    token, repo = os.environ.get('GITHUB_TOKEN'), os.environ.get('GITHUB_REPOSITORY')
    if not (url and secret and token and repo):
        return
    with urlopen(Request(f'{url}/jobs', headers={'Authorization': f'Bearer {secret}',
                                                 'User-Agent': 'creator-autopilot'}), timeout=60) as response:
        job = {j['id']: j for j in json.load(response)['jobs']}.get(post_id)
    made = json.loads((POSTS / f'{post_id}.json').read_text(encoding='utf-8')).get('made', '')
    if not job or job.get('status') in ('published', 'publishing', 'queued', 'running'):
        return
    made_utc = (dt.datetime.strptime(made, '%Y-%m-%d %H:%M') - dt.timedelta(minutes=0)).strftime('%Y-%m-%dT%H:%M')
    if (job.get('updated') or '')[:16] >= made_utc:
        return
    payload = {'id': post_id, 'platform': 'instagram', 'kind': 'story' if n else 'photo', 'date': str(date),
               'publish_at': job.get('publish_at'), 'source': 'catchup'}
    body = json.dumps({'ref': 'main', 'inputs': {'job': post_id, 'payload': json.dumps(payload)}}).encode()
    urlopen(Request(f'https://api.github.com/repos/{repo}/actions/workflows/instagram.yml/dispatches', data=body,
                    method='POST', headers={'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json',
                                            'User-Agent': 'creator-autopilot'}), timeout=60)
    log(f'{post_id}: its job was older than the picture, made again')


def main(days=1):  # one day until he has approved the new face; then more days ahead again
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
    stories = SETTINGS['instagram'].get('story') is not False
    # Posts first for every day ahead, then the stories: the morning post matters most when quota is short.
    work = [(f'ig-{start + dt.timedelta(days=a)}-0', make, start + dt.timedelta(days=a)) for a in range(1, days + 1)]
    work += [(f'ig-{start + dt.timedelta(days=a)}-1', make_story, start + dt.timedelta(days=a)) for a in range(1, days + 1)
             if stories or str(start + dt.timedelta(days=a)) in SETTINGS['instagram'].get('festivals', {})]
    for item_id, maker, date in work:
        if ready(item_id):
            continue
        try:
            maker(date)
        except RuntimeError as error:
            for leftover in POSTS.glob('candidate_*.jpg'):
                leftover.unlink()
            log(f'{item_id} not made yet: {error}')
            if isinstance(error, avatar_photo.Spent):
                break  # the free quota is spent for now; the next run continues


def remake(days=3):
    """After the new pictures are committed: make again any post job that is older than its picture."""
    for ahead in range(0, days + 1):
        date = today() + dt.timedelta(days=ahead)
        for n in (0, 1):
            if ready(f'ig-{date}-{n}'):
                try:
                    remake_if_stale(date, n=n)
                except Exception as error:
                    log(f'ig-{date}-{n}: could not check its job ({str(error)[:120]})')


if __name__ == '__main__':
    remake() if sys.argv[1:] == ['remake'] else main()
