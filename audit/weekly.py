"""Weekly audit (Sunday night): channel numbers, what worked, what to change, system health.

Sends one Telegram report and saves short `learnings` that the script writers read next week,
so the channel tunes itself. Never changes settings on its own: suggestions only.
"""
import datetime as dt
import json
import os
import sys
import traceback
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from core import ai, telegram, worker_api
from audit import policy
from youtube import research


def get(url, token):
    with urlopen(Request(url, headers={'Authorization': f'Bearer {token}'}), timeout=60) as response:
        return json.load(response)


def youtube_numbers():
    from youtube.publish import access_token
    token = access_token()
    end = dt.date.today()
    start = end - dt.timedelta(days=7)
    query = urlencode({'ids': 'channel==MINE', 'startDate': start.isoformat(), 'endDate': end.isoformat(),
                       'metrics': 'views,estimatedMinutesWatched,averageViewPercentage,subscribersGained,likes',
                       'dimensions': 'video', 'sort': '-views', 'maxResults': 15})
    report = get(f'https://youtubeanalytics.googleapis.com/v2/reports?{query}', token)
    rows = report.get('rows') or []
    ids = ','.join(row[0] for row in rows)
    titles = {}
    if ids:
        for item in get(f'https://www.googleapis.com/youtube/v3/videos?part=snippet,contentDetails&id={ids}', token).get('items', []):
            titles[item['id']] = item['snippet']['title']
    totals = get('https://www.googleapis.com/youtube/v3/channels?part=statistics&mine=true', token)['items'][0]['statistics']
    year = urlencode({'ids': 'channel==MINE', 'startDate': (end - dt.timedelta(days=365)).isoformat(),
                      'endDate': end.isoformat(), 'metrics': 'estimatedMinutesWatched'})
    hours = (get(f'https://youtubeanalytics.googleapis.com/v2/reports?{year}', token).get('rows') or [[0]])[0][0] / 60
    daily = urlencode({'ids': 'channel==MINE', 'startDate': (end - dt.timedelta(days=28)).isoformat(),
                       'endDate': end.isoformat(), 'metrics': 'views', 'dimensions': 'day'})
    by_day = {}
    for day, views in get(f'https://youtubeanalytics.googleapis.com/v2/reports?{daily}', token).get('rows') or []:
        by_day.setdefault(dt.date.fromisoformat(day).strftime('%A'), []).append(views)
    best_day = max(by_day, key=lambda d: sum(by_day[d]) / len(by_day[d])) if by_day else ''
    videos = [{'title': titles.get(r[0], r[0]), 'views': r[1], 'minutes': r[2], 'avg_view_pct': r[3],
               'subs': r[4], 'likes': r[5]} for r in rows]
    return {'subscribers': totals.get('subscriberCount'), 'total_views': totals.get('viewCount'), 'week': videos,
            'watch_hours_12m': round(hours), 'best_day': best_day}


def key_health():
    """Every AI provider and outside service answers? Problems are reported before a job fails on them."""
    problems = []
    for provider, env in ai.KEYS.items():
        if not os.environ.get(env, '').strip():
            continue
        try:
            ai.ask('Reply with JSON {"ok": true}', json_mode=True, only=[provider])
        except Exception as error:
            problems.append(f'{provider} AI kaam nahi kar raha: {str(error)[:80]}')
    worker_api.load_instagram()
    user, token = os.environ.get('IG_USER_ID', '').strip(), os.environ.get('IG_ACCESS_TOKEN', '').strip()
    if user and token:
        try:
            get(f'https://graph.facebook.com/v21.0/{user}?fields=username&access_token={token}', '')
        except Exception as error:
            problems.append(f'⚠️ Instagram token kaam nahi kar raha ({str(error)[:60]}). SETUP.md Instagram step dobara.')
    if not os.environ.get('TAVILY_API_KEY', '').strip():
        problems.append('TAVILY_API_KEY nahi hai: research kamzor rahegi (SETUP.md step 12).')
    return problems


def github_token_expiry():
    token = os.environ.get('DISPATCH_TOKEN', '').strip()
    if not token:
        return None
    request = Request('https://api.github.com/rate_limit', headers={'Authorization': f'Bearer {token}',
                                                                     'User-Agent': 'creator-autopilot'})
    with urlopen(request, timeout=30) as response:
        return response.headers.get('github-authentication-token-expiration')


def as_text(value):
    """The AI sometimes answers with a list or an object where one piece of text was asked for."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, (list, tuple)):
        return '\n'.join(as_text(v) for v in value)
    return str(value)


def main():
    lines, health = [], []
    try:
        health += key_health()
    except Exception as error:
        health.append(f'Key check failed: {str(error)[:100]}')
    numbers = None
    try:
        numbers = youtube_numbers()
    except SystemExit as error:
        health.append(f'YouTube analytics: {error}')
    except Exception as error:
        health.append(f'YouTube analytics failed: {type(error).__name__} {str(error)[:150]}')
    try:
        expiry = github_token_expiry()
        if expiry:
            when = dt.datetime.strptime(expiry[:19], '%Y-%m-%d %H:%M:%S')
            days = (when - dt.datetime.utcnow()).days
            if days < 21:
                health.append(f'⚠️ GitHub DISPATCH_TOKEN {days} din mein expire hoga ({expiry[:10]}). Naya bana ke secret badlo.')
    except HTTPError as error:
        health.append(f'⚠️ DISPATCH_TOKEN kaam nahi kar raha ({error.code}).')
    except Exception as error:
        health.append(f'Token check skipped: {error}')
    policy_notes = []
    try:
        changed, policy_notes = policy.watch()
        if changed:
            health.append(f'Policy pages badle/padhe: {len(changed)}')
    except Exception as error:
        health.append(f'Policy watch failed: {str(error)[:120]}')
    try:
        trends = research.trending(12)
    except Exception:
        trends = []

    previous = {}
    try:
        previous = worker_api.memory_get('learnings') or {}
    except Exception:
        pass
    review = ai.ask(
        'You are the growth analyst for a Hindi suspense-documentary YouTube channel ("Sourav Mahadev", series '
        '"Kahani Ka Saboot") that posts Shorts Mon-Sat, long videos Wed/Sat and a Sunday documentary.\n'
        f'Last week numbers (may be empty if analytics is not connected): {json.dumps(numbers, ensure_ascii=False)}\n'
        f'Current Indian headlines: {json.dumps(trends, ensure_ascii=False)}\n'
        f'Last week learnings: {json.dumps(previous.get("rules", []), ensure_ascii=False)}\n'
        'Return JSON {"summary": three short Hinglish lines on how the week went, '
        '"rules": up to 6 concrete writing/packaging rules for next week (English, imperative, e.g. hook style, title '
        'pattern, ideal Short length), "topics": 5 suggested story topics for next week (Hinglish, factual, '
        'non-hateful), "changes": up to 3 suggested settings changes for the owner to approve (Hinglish)}',
        json_mode=True,
        check=lambda a: [] if a.get('summary') and isinstance(a.get('rules'), list) else ['Give summary and rules.'])
    worker_api.memory_put('learnings', {'rules': review['rules'][:6], 'topics': review.get('topics', [])[:5],
                                        'changes': review.get('changes', [])[:3],
                                        'best_times': (numbers or {}).get('best_day', ''),
                                        'updated': dt.date.today().isoformat()}, days=30)

    lines.append('📊 Weekly audit')
    if numbers:
        lines.append(f'Subscribers: {numbers["subscribers"]}/1000 | Watch hours (12 mahine): '
                     f'{numbers["watch_hours_12m"]}/4000 | Total views: {numbers["total_views"]}')
        if numbers.get('best_day'):
            lines.append(f'Sabse zyada views ka din: {numbers["best_day"]}')
        for video in numbers['week'][:5]:
            lines.append(f'• {video["views"]} views, {video["avg_view_pct"]:.0f}% watched: {video["title"][:60]}')
    lines += ['', as_text(review['summary']), '', 'Agle hafte ke topics:'] + [f'• {t}' for t in review.get('topics', [])]
    if review.get('changes'):
        lines += ['', 'Sujhav (aap approve karo to lagaunga):'] + [f'• {c}' for c in review['changes']]
    if policy_notes:
        lines += ['', '📜 Policy update:'] + [f'• {n}' for n in policy_notes]
    if health:
        lines += ['', 'System health:'] + health
    else:
        lines += ['', 'System health: sab theek ✅']
    telegram.message('\n'.join(as_text(line) for line in lines))
    worker_api.report(os.environ.get('JOB', 'audit'), 'done', 'weekly audit sent')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        where = traceback.extract_tb(error.__traceback__)[-1]
        print(f'Weekly audit failed: {type(error).__name__} at {Path(where.filename).name}:{where.lineno}')
        try:
            telegram.message(f'❌ Weekly audit fail: {type(error).__name__}: {str(error)[:300]}')
        finally:
            sys.exit(1)
