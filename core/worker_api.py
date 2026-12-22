"""Report job progress from GitHub Actions to the Cloudflare Worker.

The Worker owns all state and talks to Telegram, so cloud jobs only need the Worker URL
and the shared WORKER_SECRET. Media meant for previews or Instagram is stored by the
Worker with an automatic expiry.
"""
import json
import os
from urllib.request import Request, urlopen


def _base():
    url = os.environ.get('WORKER_URL', '').strip().rstrip('/')
    secret = os.environ.get('WORKER_SECRET', '').strip()
    if not url.startswith('https://') or len(secret) < 20:
        raise SystemExit('WORKER_URL and WORKER_SECRET must be set.')
    return url, {'Authorization': f'Bearer {secret}', 'User-Agent': 'creator-autopilot/1.0'}


def report(job, status, message='', **extra):
    """status: started | progress | ready | failed | published"""
    url, headers = _base()
    body = json.dumps({'job': job, 'status': status, 'message': message[:3500], **extra}).encode()
    request = Request(f'{url}/job', data=body, method='POST',
                      headers={**headers, 'Content-Type': 'application/json'})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def store_media(path, content_type, hours=24):
    """Upload a file (max 25 MB) and return its public URL; the Worker deletes it after `hours`."""
    url, headers = _base()
    data = open(path, 'rb').read()
    if len(data) > 25_000_000:
        raise ValueError('Media over 25 MB cannot be stored in the Worker.')
    request = Request(f'{url}/media?hours={int(hours)}', data=data, method='POST',
                      headers={**headers, 'Content-Type': content_type})
    with urlopen(request, timeout=120) as response:
        return json.load(response)['url']


def memory_get(key):
    """Small JSON notes kept by the Worker (story plans, learnings); None when missing."""
    url, headers = _base()
    request = Request(f'{url}/memory/{key}', headers=headers)
    with urlopen(request, timeout=30) as response:
        return json.load(response).get('value')


def memory_put(key, value, days=60):
    url, headers = _base()
    request = Request(f'{url}/memory/{key}?days={int(days)}', data=json.dumps(value, ensure_ascii=False).encode(), method='PUT',
                      headers={**headers, 'Content-Type': 'application/json'})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def guidance():
    """Owner's remembered wishes, last week's learnings and current platform-policy rules, for every writer prompt."""
    parts = []
    for key, title in (('preferences', "Owner's standing wishes (follow them)"),
                       ('learnings', "Rules learned from last week's analytics"),
                       ('policy_rules', 'Platform policy rules (never break them)')):
        try:
            value = memory_get(key) or {}
        except Exception:
            continue
        items = [v.get('note', '') for v in value] if isinstance(value, list) else value.get('rules', [])
        items = [i for i in items if i]
        if items:
            parts.append(f'{title}: ' + '; '.join(items))
    return '\n'.join(parts)


def load_instagram():
    """IG_USER_ID / IG_ACCESS_TOKEN from the environment, else from /connect instagram (kept by the Worker)."""
    if os.environ.get('IG_USER_ID', '').strip() and os.environ.get('IG_ACCESS_TOKEN', '').strip():
        return True
    try:
        saved = memory_get('instagram') or {}
    except Exception:
        return False
    if saved.get('user_id') and saved.get('token'):
        os.environ['IG_USER_ID'], os.environ['IG_ACCESS_TOKEN'] = saved['user_id'], saved['token']
        return True
    return False
