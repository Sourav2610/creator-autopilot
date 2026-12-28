"""Upload a finished video to YouTube, set its thumbnail and report the link.

The refresh token comes from the Worker (saved by /connect youtube) or, as a fallback,
from the YT_REFRESH_TOKEN secret. Google refreshes access tokens on every run, so there is
nothing to renew by hand while the OAuth app is in production status.
"""
import datetime as dt
import json
import os
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from core import worker_api
from youtube import seo

IN = Path(os.environ.get('IN_DIR', 'in'))


def access_token():
    saved = {}
    try:
        saved = worker_api.memory_get('google') or {}
    except Exception as error:
        print(f'Worker token lookup failed: {error}')
    refresh = saved.get('refresh_token') or os.environ.get('YT_REFRESH_TOKEN', '').strip()
    if not refresh:
        raise SystemExit('YouTube is not connected yet: send /connect youtube to the bot.')
    body = urlencode({'client_id': os.environ['YT_CLIENT_ID'].strip(), 'client_secret': os.environ['YT_CLIENT_SECRET'].strip(),
                      'refresh_token': refresh, 'grant_type': 'refresh_token'}).encode()
    with urlopen(Request('https://oauth2.googleapis.com/token', data=body), timeout=30) as response:
        return json.load(response)['access_token']


def publish_time(job, now=None):
    """The job's future post time for YouTube's own scheduler, or None to go public at once."""
    now = now or dt.datetime.now(dt.timezone.utc)
    text = job.get('publish_at')
    if not text:
        return None
    due = dt.datetime.fromisoformat(text.replace('Z', '+00:00'))
    return due.strftime('%Y-%m-%dT%H:%M:%SZ') if due > now + dt.timedelta(minutes=15) else None


def upload(video, meta, token, publish_at=None):
    status = {'privacyStatus': 'private', 'publishAt': publish_at} if publish_at else {'privacyStatus': 'public'}
    resource = {
        'snippet': {'title': meta['title'][:100], 'description': seo.clip(meta['description']),
                    'tags': meta.get('tags', [])[:15], 'categoryId': '27', 'defaultLanguage': 'hi',
                    'defaultAudioLanguage': 'hi'},
        'status': {**status, 'selfDeclaredMadeForKids': False, 'containsSyntheticMedia': True},
    }
    english = seo.english(meta.get('en'))
    if english:  # viewers whose YouTube is in English see this title and description instead of the Hindi ones
        resource['localizations'] = {'en': english}
    size = video.stat().st_size

    def start(body):
        request = Request(f'https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part={",".join(body)}',
                          data=json.dumps(body).encode(), headers={
                              'Authorization': f'Bearer {token}', 'Content-Type': 'application/json',
                              'X-Upload-Content-Type': 'video/mp4', 'X-Upload-Content-Length': str(size)})
        with urlopen(request, timeout=60) as response:
            return response.headers['Location']
    try:
        location = start(resource)
    except HTTPError as error:
        if error.code != 400 or 'localizations' not in resource:
            raise
        print('YouTube refused the English text; uploading without it.')  # never lose the day's video over a translation
        resource.pop('localizations')
        location = start(resource)
    for attempt in range(4):
        try:
            with video.open('rb') as handle:
                put = Request(location, data=handle, method='PUT', headers={
                    'Authorization': f'Bearer {token}', 'Content-Type': 'video/mp4', 'Content-Length': str(size)})
                with urlopen(put, timeout=1800) as response:
                    return json.load(response)['id']
        except HTTPError as error:
            if error.code < 500 or attempt == 3:
                raise
            time.sleep(20 * (attempt + 1))


def set_thumbnail(video_id, picture, token):
    request = Request(f'https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={video_id}',
                      data=picture.read_bytes(), method='POST',
                      headers={'Authorization': f'Bearer {token}', 'Content-Type': 'image/jpeg'})
    try:
        with urlopen(request, timeout=120):
            return True
    except HTTPError as error:  # custom thumbnails need a verified channel; the video stays fine without one
        print(f'Thumbnail not set ({error.code}): {error.read()[:300]!r}')
        return False


def add_to_playlist(video_id, name, token):
    """Series playlist keeps viewers watching the next episode (more watch time). Needs the youtube.force-ssl scope."""
    headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}
    try:
        with urlopen(Request('https://www.googleapis.com/youtube/v3/playlists?part=snippet&mine=true&maxResults=50',
                             headers=headers), timeout=30) as response:
            found = [p['id'] for p in json.load(response).get('items', []) if p['snippet']['title'] == name]
        if not found:
            body = json.dumps({'snippet': {'title': name, 'defaultLanguage': 'hi'}, 'status': {'privacyStatus': 'public'}})
            with urlopen(Request('https://www.googleapis.com/youtube/v3/playlists?part=snippet,status',
                                 data=body.encode(), headers=headers), timeout=30) as response:
                found = [json.load(response)['id']]
        body = json.dumps({'snippet': {'playlistId': found[0], 'resourceId': {'kind': 'youtube#video', 'videoId': video_id}}})
        for attempt in range(4):  # a just-uploaded video or just-made playlist answers 409 for a while
            try:
                with urlopen(Request('https://www.googleapis.com/youtube/v3/playlistItems?part=snippet',
                                     data=body.encode(), headers=headers), timeout=30):
                    return True
            except HTTPError as error:
                if error.code != 409 or attempt == 3:
                    raise
                time.sleep(30 * (attempt + 1))
    except HTTPError as error:
        detail = error.read()[:300]
        hint = ' Reconnect with /connect youtube.' if error.code in (401, 403) else ''
        print(f'Playlist skipped ({error.code}): {detail!r}.{hint}')
        return False


def main():
    job = os.environ['JOB']
    try:
        meta = json.loads((IN / 'meta.json').read_text(encoding='utf-8'))
        token = access_token()
        publish_at = publish_time(json.loads(os.environ.get('PAYLOAD') or '{}'))
        video_id = upload(IN / 'video.mp4', meta, token, publish_at)
        if (IN / 'thumbnail.jpg').exists():
            set_thumbnail(video_id, IN / 'thumbnail.jpg', token)
        settings = json.loads((Path(__file__).resolve().parent.parent / 'config' / 'settings.json').read_text(encoding='utf-8'))
        add_to_playlist(video_id, settings['youtube']['series_name'] + (' | Shorts' if meta.get('vertical') else ''), token)
        url = f'https://youtu.be/{video_id}' if not meta.get('vertical') else f'https://youtube.com/shorts/{video_id}'
        print(url, f'scheduled for {publish_at}' if publish_at else 'public')
        worker_api.report(job, 'scheduled' if publish_at else 'published', url, url=url, video_id=video_id)
    except BaseException as error:
        worker_api.report(job, 'failed', f'Upload: {type(error).__name__}: {error}'[:500])
        sys.exit(1)


if __name__ == '__main__':
    main()
