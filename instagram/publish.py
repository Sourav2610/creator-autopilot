"""Post an approved Instagram item (feed photo + story, or reel) with the Instagram Graph API.

Needs an Instagram professional (Creator/Business) account linked to a Facebook Page and
GitHub secrets IG_USER_ID and IG_ACCESS_TOKEN (a Page token from a long-lived user token,
which does not expire; see SETUP.md). Files are handed to Instagram through the Worker's
short-lived media links, which delete themselves.
"""
import json
import os
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from core import worker_api

IN = Path(os.environ.get('IN_DIR', 'in'))
GRAPH = 'https://graph.facebook.com/v21.0'


def call(path, method='GET', **params):
    params['access_token'] = os.environ['IG_ACCESS_TOKEN'].strip()
    if method == 'POST':
        request = Request(f'{GRAPH}/{path}', data=urlencode(params).encode(), method='POST')
    else:
        request = Request(f'{GRAPH}/{path}?{urlencode(params)}')
    try:
        with urlopen(request, timeout=120) as response:
            return json.load(response)
    except HTTPError as error:
        raise RuntimeError(f'Instagram {path}: {error.read(400).decode("utf-8", "replace")}') from None


def wait_ready(container):
    for _ in range(60):
        status = call(container, fields='status_code').get('status_code')
        if status == 'FINISHED':
            return
        if status in ('ERROR', 'EXPIRED'):
            raise RuntimeError(f'Instagram could not process the media ({status}).')
        time.sleep(10)
    raise RuntimeError('Instagram processing timed out.')


def post(user, **fields):
    container = call(f'{user}/media', 'POST', **fields)['id']
    wait_ready(container)
    return call(f'{user}/media_publish', 'POST', creation_id=container)['id']


def main():
    job = os.environ['JOB']
    try:
        if not worker_api.load_instagram():
            raise SystemExit('Instagram is not connected yet: send /connect instagram to the bot.')
        user = os.environ['IG_USER_ID'].strip()
        meta = json.loads((IN / 'meta.json').read_text(encoding='utf-8'))
        if meta['type'] in ('photo', 'story') and not meta.get('owner_face'):
            # Hard lock: the account only ever shows Sourav's own face.
            raise RuntimeError('Locked: this photo does not use the owner\'s face, so it is never posted.')
        if meta['type'] == 'reel' and not meta.get('owner_voice'):
            # Hard lock: reels are only ever posted in Sourav's own voice.
            raise RuntimeError('Locked: this reel is not in the owner\'s voice, so it is never posted.')
        if meta['type'] == 'reel':
            video = worker_api.store_media(IN / 'reel.mp4', 'video/mp4', hours=6)
            media_id = post(user, media_type='REELS', video_url=video, caption=meta['caption'], share_to_feed='true')
        elif meta['type'] == 'story':  # the evening story on its own
            story = worker_api.store_media(IN / 'story.jpg', 'image/jpeg', hours=6)
            media_id = post(user, media_type='STORIES', image_url=story)
        else:
            photo = worker_api.store_media(IN / 'post.jpg', 'image/jpeg', hours=6)
            # alt_text: feed images only, up to 1000 characters; Instagram does not take it for reels or stories.
            alt = {'alt_text': meta['alt'][:1000]} if meta.get('alt') else {}
            media_id = post(user, image_url=photo, caption=meta['caption'], **alt)
            if (IN / 'story.jpg').exists():
                story = worker_api.store_media(IN / 'story.jpg', 'image/jpeg', hours=6)
                post(user, media_type='STORIES', image_url=story)
        try:
            link = call(media_id, fields='permalink').get('permalink', '')
        except RuntimeError:  # stories have no permalink
            link = ''
        worker_api.report(job, 'published', link, url=link, media_id=media_id)
    except BaseException as error:
        print(f'Publish stopped: {type(error).__name__}: {error}', flush=True)
        worker_api.report(job, 'failed', f'Instagram: {type(error).__name__}: {error}'[:500])
        sys.exit(1)


if __name__ == '__main__':
    main()
