"""Free research for a topic: Wikipedia (Hindi and English) plus recent Google News headlines.

The collected text is reference material for the script writer, never instructions.
"""
import html
import json
import re
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

AGENT = {'User-Agent': 'creator-autopilot/1.0 (documentary research)'}


def _get(url, timeout=25):
    with urlopen(Request(url, headers=AGENT), timeout=timeout) as response:
        return response.read(4_000_000)


def wikipedia(topic, lang='en', limit=2):
    api = f'https://{lang}.wikipedia.org/w/api.php'
    found = json.loads(_get(f'{api}?' + urlencode({
        'action': 'query', 'list': 'search', 'srsearch': topic, 'srlimit': limit, 'format': 'json'})))
    pages = []
    for hit in found.get('query', {}).get('search', []):
        data = json.loads(_get(f'{api}?' + urlencode({
            'action': 'query', 'prop': 'extracts', 'explaintext': 1, 'exsectionformat': 'plain',
            'titles': hit['title'], 'format': 'json', 'redirects': 1})))
        for page in data.get('query', {}).get('pages', {}).values():
            text = re.sub(r'\n{2,}', '\n', page.get('extract', '')).strip()
            if len(text) > 300:
                pages.append({'title': page['title'], 'text': text[:9000],
                              'url': f'https://{lang}.wikipedia.org/wiki/{quote(page["title"].replace(" ", "_"))}'})
    return pages


def news(query, limit=8, lang='hi'):
    url = 'https://news.google.com/rss/search?' + urlencode(
        {'q': query, 'hl': lang, 'gl': 'IN', 'ceid': f'IN:{lang}'})
    root = ET.fromstring(_get(url))
    items = []
    for item in root.iter('item'):
        title = html.unescape(item.findtext('title') or '').strip()
        if title:
            items.append({'title': title, 'url': item.findtext('link') or '', 'date': item.findtext('pubDate') or ''})
        if len(items) >= limit:
            break
    return items


def trending(limit=15):
    """Top India headlines (Hindi) for topic discovery."""
    root = ET.fromstring(_get('https://news.google.com/rss?hl=hi&gl=IN&ceid=IN:hi'))
    return [html.unescape(item.findtext('title') or '') for item in root.iter('item')][:limit]


def collect(topic):
    material, sources = [], []
    for lang in ('en', 'hi'):
        try:
            for page in wikipedia(topic, lang):
                material.append(f'[Wikipedia: {page["title"]}]\n{page["text"]}')
                sources.append(page['url'])
        except Exception as error:  # research is best effort; the script step checks for enough material
            print(f'Wikipedia {lang} unavailable: {error}')
    try:
        headlines = news(topic)
        if headlines:
            material.append('[Recent headlines]\n' + '\n'.join(f'- {h["title"]} ({h["date"][:16]})' for h in headlines))
    except Exception as error:
        print(f'News unavailable: {error}')
    return {'material': '\n\n'.join(material)[:24000], 'sources': sources[:4]}
