"""Topic radar: finds fresh stories across history, mystery/suspense, world news and what India is searching.

Every free source is optional; whatever answers is used:
- Google Trends daily searches for India (RSS)
- Google News: India top stories, world news, and searches for mysteries, investigations, history
- Wikipedia "On this day" events (history with a date hook)
- The owner's own topic queue (from Telegram chat or the app) always comes first.

A topic is never repeated: every chosen topic is stored, and candidates that overlap an old one are dropped.
Market-price items (gold, silver, petrol, Sensex...), sports scores, election campaigning and communal stories are
filtered out before the AI ranks the rest for curiosity, search demand, watch time and how well sources cover it.
"""
import datetime as dt
import html
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from urllib.parse import quote
from urllib.request import Request, urlopen

from core import ai, worker_api

LANES = {  # what each weekly story slot looks for
    'A': 'history mystery or unsolved case (crime, espionage, disappearance, ancient secret, famous investigation)',
    'B': 'a big recent India or world news story explained like a thriller, with what happened, why and what next',
    'C': 'a big, timeless historical or mystery documentary with a strong date hook',
}
SENSITIVE = json.loads((Path(__file__).resolve().parent.parent / 'config' / 'settings.json')
                       .read_text(encoding='utf-8'))['youtube']['sensitive_keywords']
BLOCK = re.compile(
    r'\b(gold|silver|sona|chandi|सोना|चांदी|petrol|diesel|sensex|nifty|share price|stock|rate today|bhav|भाव|'
    r'ipl|score|match|lineups|vs|live updates|box office|trailer|horoscope|rashifal|राशिफल|weather|mausam|lottery|election rally|chunav prachar)\b', re.I)
SEARCHES = ['unsolved mystery', 'rahasya', 'investigation reveals', 'declassified', 'ancient discovery',
            'history secret', 'missing case solved', 'spy']


def _get(url):
    with urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0 creator-autopilot'}), timeout=25) as response:
        return response.read()


def _rss_titles(url, limit=20):
    root = ET.fromstring(_get(url))
    return [re.sub(r'\s+-\s+[^-]+$', '', html.unescape(i.findtext('title') or '')).strip() for i in root.iter('item')][:limit]


def candidates(today=None):
    today = today or dt.date.today()
    found = {}

    def add(lane, items):
        for item in items:
            if item and not BLOCK.search(item):
                found.setdefault(item, lane)

    feeds = [
        ('B', 'https://trends.google.com/trending/rss?geo=IN'),
        ('B', 'https://news.google.com/rss?hl=en-IN&gl=IN&ceid=IN:en'),
        ('B', 'https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-IN&gl=IN&ceid=IN:en'),
        ('B', 'https://news.google.com/rss?hl=hi&gl=IN&ceid=IN:hi'),
    ] + [('A', f'https://news.google.com/rss/search?q={quote(q)}&hl=en-IN&gl=IN&ceid=IN:en') for q in SEARCHES[:5]]
    for lane, url in feeds:
        try:
            add(lane, _rss_titles(url, 15))
        except Exception:
            continue
    try:
        day = json.loads(_get(f'https://api.wikimedia.org/feed/v1/wikipedia/en/onthisday/selected/{today:%m}/{today:%d}'))
        add('C', [f'{e.get("year")}: {e.get("text")}' for e in day.get('selected', [])[:20]])
    except Exception:
        pass
    return [{'title': title, 'lane': lane} for title, lane in found.items()]


def sensitive(topic):
    """Topics that wait for the owner's approval; the unattended schedule never picks one itself."""
    return any(word in topic.lower() for word in SENSITIVE)


def _words(text):
    return {w for w in re.findall(r'[a-z\u0900-\u097f0-9]{4,}', text.lower())}


def is_repeat(topic, used):
    words = _words(topic)
    for old in used:
        other = _words(old.get('topic', ''))
        if words and other and len(words & other) / max(1, min(len(words), len(other))) >= 0.6:
            return True
    return False


def used_topics():
    try:
        return worker_api.memory_get('used_topics') or []
    except Exception:
        return []


def remember(topic, kind):
    used = used_topics()
    if not any(u.get('topic') == topic for u in used):
        used.append({'topic': topic, 'kind': kind, 'date': dt.date.today().isoformat()})
        worker_api.memory_put('used_topics', used[-400:], days=365)


def from_queue(story):
    try:
        queue = worker_api.memory_get('topic_queue') or []
    except Exception:
        return None
    for n, item in enumerate(queue):
        if item.get('story') in (story, 'any', None):
            queue.pop(n)
            worker_api.memory_put('topic_queue', queue, days=365)
            return item['topic']
    return None


def choose(story='A', fallback=(), log=print):
    """One fresh topic for a story slot (A/B/C)."""
    queued = from_queue(story)
    if queued:
        log(f'Topic from owner queue: {queued}')
        return queued
    used = used_topics()
    pool = [c for c in candidates() if not is_repeat(c['title'], used) and not sensitive(c['title'])]
    lane = LANES.get(story, LANES['A'])
    preferred = [c for c in pool if c['lane'] == story] + [c for c in pool if c['lane'] != story]
    evergreen = [t for t in fallback if not is_repeat(t, used) and not sensitive(t)]
    if not preferred and evergreen:
        return evergreen[0]
    listing = '\n'.join(f'- {c["title"]}' for c in preferred[:45])
    answer = ai.ask(
        f'You pick the next story for a Hindi cinematic documentary YouTube channel (style of Nitish Rajput: '
        f'curiosity, suspense, facts). This slot needs: {lane}.\n'
        f'Candidates found today (news, trends, history):\n{listing}\n'
        f'Evergreen ideas also allowed: {"; ".join(evergreen[:8])}\n'
        f'Already covered (never repeat or near-repeat): {"; ".join(u["topic"] for u in used[-60:])}\n'
        'Rules: must be well documented by public sources; no market prices, sports scores, horoscopes, election '
        'campaigning, communal hatred, or tragedies of private people; prefer stories Indians are searching now, '
        'with a mystery or a question that keeps people watching to the end; between equals prefer the famous case with '
        'real old photographs in public archives (the film shows them on an evidence wall).\n'
        'Return JSON {"topic": short Hinglish topic as a viewer would search it, "why": one line, '
        '"search_terms": 3 terms people type on YouTube}',
        json_mode=True, check=lambda a: ['Give a topic.'] if len(str(a.get('topic', ''))) <= 5 else
        ['This topic is too sensitive for an unattended post; pick another one.'] if sensitive(str(a['topic'])) else [])
    topic = answer['topic'].strip()
    if is_repeat(topic, used) and evergreen:
        topic = evergreen[0]
    log(f'Radar picked: {topic} ({answer.get("why", "")})')
    return topic
