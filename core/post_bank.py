"""Keep a full week of Instagram pictures ready, so a day never waits for an AI limit.

Every prepared moment (config/moments.json) has a feed picture m<NN>-0.jpg and a story picture m<NN>-1.jpg in assets/posts.
Before the owner's start date the first week (instagram.stock_days) is filled and kept: it does not expire, and nothing is
posted. After the start date the coming week is kept full and a picture is removed once its day has passed. When a week is
complete the owner gets the whole set on Telegram, once. Festival days have their own pictures, fest-<date>-0/1.jpg.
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


def ready(name):
    return (POSTS / f'{name}.jpg').exists() and (POSTS / f'{name}.json').exists()


def wanted(day=None):
    """[(picture name, plan, is story)] of the coming week, posts and stories, nearest day first."""
    from instagram import make as ig
    conf, day = SETTINGS['instagram'], day or today()
    count, plans = conf.get('stock_days', 7), []
    if conf.get('start_date'):
        for ahead in range(0, count + 1):
            plan = ig.day_plan({'id': 'ig', 'date': str(day + dt.timedelta(days=ahead))})[1]
            if plan.get('stock'):
                plans.append(plan)
    else:
        plans = [{**moment, 'stock': f'm{n:02d}'} for n, moment in enumerate(ig.MOMENTS[:count])]
    return [(f'{plan["stock"]}-{n}', plan, bool(n)) for plan in plans for n in ((0, 1) if conf.get('story') is not False else (0,))]


def make(name, plan, story):
    greeting = plan.get('greeting')
    pose = 'He is celebrating with a warm soft smile.' if greeting else plan['story_doing' if story else 'doing']
    seed = sum(ord(c) * (i + 7) for i, c in enumerate(name)) + today().toordinal() % 97
    engine, look, score = avatar_photo.scene(plan['outfit'], plan['place'], pose, POSTS / f'{name}.jpg', seed, log=log,
                                             frame=plan.get('frame', ''), **({'width': 864, 'height': 1536} if story else {}))
    (POSTS / f'{name}.json').write_text(json.dumps(
        {'engine': engine, 'look': look, 'face_match': score, 'made': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M')},
        indent=1), encoding='utf-8')
    log(f'{name}: picture kept (face {score})')


def clean(names):
    """Remove tries, and pictures of days that have passed (after the start date only)."""
    for leftover in POSTS.glob('candidate_*.jpg'):
        leftover.unlink()
    for old in POSTS.glob('*.jp*g'):
        dated = old.name.startswith('ig-')  # the old day-by-day pictures, made before 2026-12-29
        if dated or (SETTINGS['instagram'].get('start_date') and old.stem not in names):
            old.unlink()
            old.with_suffix('.json').unlink(missing_ok=True)


def note(work):
    """Tell the Worker how full the stock is and what the pictures cost today, for the evening message."""
    from core import worker_api
    key = f'pictures-{dt.datetime.now(dt.timezone.utc):%Y-%m-%d}'
    before = worker_api.memory_get(key) or {}
    done = sum(ready(name) for name, _, _ in work)
    worker_api.memory_put('insta-stock', {'ready': done, 'need': len(work)}, days=30)
    worker_api.memory_put(key, {'units': before.get('units', 0) + avatar_photo.spent(), 'limit': avatar_photo.DAILY}, days=8)
    return done


def show(work):
    """The complete first week as one sheet on Telegram, once."""
    import cv2
    import numpy as np
    from core import telegram, worker_api
    if SETTINGS['instagram'].get('start_date') or worker_api.memory_get('insta-stock-shown'):
        return
    rows = []
    for kind, size in ((0, (320, 400)), (1, (320, 569))):
        tiles = []
        for number, (name, _, _) in enumerate([w for w in work if w[2] == bool(kind)], 1):
            tile = cv2.resize(cv2.imread(str(POSTS / f'{name}.jpg')), size, interpolation=cv2.INTER_AREA)
            cv2.putText(tile, f'{"S" if kind else "P"}{number}', (10, 44), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (0, 255, 255), 4)
            tiles.append(tile)
        if tiles:
            rows.append(np.hstack(tiles))
    sheet = POSTS.parent.parent / 'week.jpg'  # outside assets/posts, so it is never committed
    cv2.imwrite(str(sheet), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 92])
    telegram.document(sheet, '📸 Instagram ke 7 din taiyar: P = post, S = story. Abhi kuch post nahi hoga. '
                             'Jo pasand na aaye uska number Claude ko batana; sab theek ho to wahan "insta chalu karo" likhna.')
    worker_api.memory_put('insta-stock-shown', True, days=300)
    sheet.unlink()


def main():
    POSTS.mkdir(parents=True, exist_ok=True)
    if SETTINGS['instagram'].get('daily') != 'post_story' or SETTINGS['instagram'].get('paused'):
        return log('daily post is off')
    work = wanted()
    clean({name for name, _, _ in work})
    for name, plan, story in work:
        if ready(name):
            continue
        try:
            make(name, plan, story)
        except RuntimeError as error:
            log(f'{name} not made yet: {error}')
            if isinstance(error, avatar_photo.Spent):
                break  # the free quota is spent for now; the next run continues
    clean({name for name, _, _ in work})
    done = note(work)
    log(f'stock: {done} of {len(work)} pictures ready, about {avatar_photo.spent()} units used in this run')
    if done == len(work):
        show(work)


if __name__ == '__main__':
    main()
