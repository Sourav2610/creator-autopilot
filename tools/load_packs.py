"""Put reviewed scripts from packs/<name>.json into the content bank, in place of what is planned for those days.

Usage (load-packs.yml): PACK=2026-12-24-mona-lisa python tools/load_packs.py [--check]
Every script passes the same structure and SEO checks as an AI-written one. The jobs of those days are reset, so the
sensitive flag of a replaced topic does not stay on the new video. Videos named in the pack's "withdraw" list (the
replaced ones, already waiting on YouTube) become plain private first, which clears their publish time.
"""
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import worker_api  # noqa: E402
from youtube import publish, radar, script, seo  # noqa: E402


def packs(plan):
    """[(job id, pack)] ready for Worker memory; raises when a script would not pass the normal checks."""
    out, last = [], max(p['part'] for p in plan['parts'])
    for part in plan['parts']:
        beats = [dict(b) for b in part['beats']]
        meta = {**part['packed'], 'description': part['packed']['description'] + ' #Shorts'}
        problems = script.check_beats(beats, 'short') + seo.check(meta, True)
        if radar.sensitive(f'{plan["topic"]} {part["packed"]["title"]}'):
            problems.append('This topic needs the owner\'s approval.')
        if problems:
            raise SystemExit(f'{part["id"]}: ' + ' '.join(problems))
        if part['part'] < last:
            beats.append({'narration': '', 'big_word': f'भाग {part["part"] + 1} कल…', 'line': '', 'card': True,
                          'visual': beats[-1]['visual'], 'sfx': 'whoosh'})
        out.append((part['id'], {'topic': plan['topic'], 'kind': 'short', 'beats': beats, 'packed': part['packed'],
                                 'facts': part['facts'], 'sources': part['sources'], 'summary': part['summary'],
                                 'written_at': time.strftime('%Y-%m-%d %H:%M')}))
    return out


def withdraw(video, token):
    """Take a scheduled video back: still in Studio, no longer going public. Returns the privacy YouTube now shows."""
    api, headers = 'https://www.googleapis.com/youtube/v3/videos?part=status', {'Authorization': f'Bearer {token}'}

    def put(privacy):
        body = {'id': video, 'status': {'privacyStatus': privacy, 'selfDeclaredMadeForKids': False, 'containsSyntheticMedia': True}}
        with urlopen(Request(api, data=json.dumps(body).encode(), method='PUT',
                             headers={**headers, 'Content-Type': 'application/json'}), timeout=30) as response:
            return json.load(response)['status']

    def held(tries):
        for _ in range(tries):  # a change can take a few seconds to show
            with urlopen(Request(f'{api}&id={video}', headers=headers), timeout=30) as response:
                status = json.load(response)['items'][0]['status']
            if status['privacyStatus'] == 'private' and not status.get('publishAt'):
                return True
            time.sleep(4)
        return False

    print(f'{video} after private: publishAt {put("private").get("publishAt")}')
    if held(4):
        return 'private'
    # A video that is already private keeps its publish time; leaving private for a moment (link only) drops it.
    print(f'{video} after unlisted: publishAt {put("unlisted").get("publishAt")}')
    put('private')
    if held(5):
        return 'private (through unlisted)'
    raise SystemExit(f'{video} is still scheduled')


def main():
    plan = json.loads((ROOT / 'packs' / f'{Path(os.environ["PACK"]).name}.json').read_text(encoding='utf-8'))
    ready = packs(plan)
    if '--check' in sys.argv:
        return print(f'{len(ready)} scripts pass the checks')
    if plan.get('withdraw'):
        token = publish.access_token()
        for video in plan['withdraw']:
            print(f'Withdrawn {video}: {withdraw(video, token)}, no publish time')
    year, week, _ = dt.date.fromisoformat(plan['week_of']).isocalendar()
    worker_api.memory_put(f'story:{year}-w{week:02d}-{plan["story"]}', {
        'topic': plan['topic'], 'parts': {str(p['part']): p['summary'] for p in plan['parts']}})
    radar.remember(plan['topic'], 'short')
    for job, pack in ready:
        worker_api.memory_put(f'pack:{job}', pack, days=14)
        worker_api.report(job, 'progress', 'Naya topic lagaya gaya', topic=plan['topic'], title=pack['packed']['title'],
                          sensitive=False, approved=False, preview_url='', run_id='', artifact='',
                          video_id='', url='', publishing=False)
        print(f'Banked {job}: {pack["packed"]["title"]}')


if __name__ == '__main__':
    main()
