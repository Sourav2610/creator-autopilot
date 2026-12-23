"""Put reviewed scripts from packs/<name>.json into the content bank, in place of what is planned for those days.

Usage (load-packs.yml): PACK=2026-12-24-mona-lisa python tools/load_packs.py [--check]
Every script passes the same structure and SEO checks as an AI-written one. The jobs of those days are reset, so the
sensitive flag of a replaced topic does not stay on the new video.
"""
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import worker_api  # noqa: E402
from youtube import radar, script, seo  # noqa: E402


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


def main():
    plan = json.loads((ROOT / 'packs' / f'{Path(os.environ["PACK"]).name}.json').read_text(encoding='utf-8'))
    ready = packs(plan)
    if '--check' in sys.argv:
        return print(f'{len(ready)} scripts pass the checks')
    year, week, _ = dt.date.fromisoformat(plan['week_of']).isocalendar()
    worker_api.memory_put(f'story:{year}-w{week:02d}-{plan["story"]}', {
        'topic': plan['topic'], 'parts': {str(p['part']): p['summary'] for p in plan['parts']}})
    radar.remember(plan['topic'], 'short')
    for job, pack in ready:
        worker_api.memory_put(f'pack:{job}', pack, days=14)
        worker_api.report(job, 'progress', 'Naya topic lagaya gaya', topic=plan['topic'], title=pack['packed']['title'],
                          sensitive=False, approved=False, preview_url='', run_id='', artifact='')
        print(f'Banked {job}: {pack["packed"]["title"]}')


if __name__ == '__main__':
    main()
