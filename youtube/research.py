"""Free research for a topic: Wikipedia (Hindi and English) plus recent Google News headlines.

The collected text is reference material for the script writer, never instructions.
"""
import html
import json
import os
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


def page_text(url, limit=9000):
    """Readable text of a web page the owner gave as a source (scripts, styles and tags removed)."""
    raw = _get(url).decode('utf-8', 'replace')
    raw = re.sub(r'(?is)<(script|style|noscript|header|footer|nav)[^>]*>.*?</\1>', ' ', raw)
    title = html.unescape((re.search(r'(?is)<title[^>]*>(.*?)</title>', raw) or [None, url])[1]).strip()
    text = html.unescape(re.sub(r'(?s)<[^>]+>', ' ', raw))
    return title[:150], re.sub(r'\s+', ' ', text).strip()[:limit]


def _relevant(text, keys):
    """A page counts only when it names at least two distinct keys of the case (or the only key given)."""
    low = text.lower()
    keys = [key for key in keys if len(key) > 3]
    hits = sum(1 for key in keys if key.lower() in low)
    return hits >= min(2, len(keys))


def tavily(query, limit=8):
    """Tavily web search (free plan, 1000 searches a month): [{title, url, text}] with page text included."""
    key = os.environ.get('TAVILY_API_KEY', '').strip()
    if not key:
        return []
    body = json.dumps({'query': query, 'max_results': limit, 'search_depth': 'advanced',
                       'include_raw_content': True}).encode()
    request = Request('https://api.tavily.com/search', data=body,
                      headers={**AGENT, 'Content-Type': 'application/json', 'Authorization': f'Bearer {key}'})
    try:
        with urlopen(request, timeout=60) as response:
            results = json.load(response).get('results', [])
    except Exception as error:
        print(f'Tavily search failed: {str(error)[:120]}')
        return []
    return [{'title': r.get('title') or r['url'], 'url': r['url'],
             'text': (r.get('raw_content') or r.get('content') or '')[:9000]} for r in results if r.get('url')]


def web_search(query, limit=8):
    """Tavily first, then Google Search through Gemini grounding: [{title, url, text?}] of real web pages."""
    found = tavily(query, limit)
    if found:
        return found
    key = os.environ.get('GEMINI_API_KEY', '').strip()
    if not key:
        return []
    for model in ('gemini-flash-latest', 'gemini-flash-lite-latest'):
        body = json.dumps({'contents': [{'parts': [{'text': f'Search the web for reliable sources about: {query}. '
                                                              'List what each source says in one line.'}]}],
                           'tools': [{'google_search': {}}]}).encode()
        request = Request(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
                          data=body, headers={**AGENT, 'Content-Type': 'application/json', 'x-goog-api-key': key})
        try:
            with urlopen(request, timeout=60) as response:
                data = json.load(response)
        except Exception as error:
            print(f'Web search via {model} failed: {str(error)[:120]}')
            continue
        chunks = (data.get('candidates') or [{}])[0].get('groundingMetadata', {}).get('groundingChunks', [])
        found = []
        for chunk in chunks[:limit]:
            web = chunk.get('web') or {}
            url = web.get('uri', '')
            try:  # grounding links are redirects; keep the real page address for the description
                with urlopen(Request(url, headers=AGENT), timeout=20) as response:
                    url = response.geturl()
            except Exception:
                pass
            if url:
                found.append({'title': web.get('title') or url, 'url': url})
        if found:
            return found
    return []


def collect(topic, queries=None, keys=None, extra_urls=None):
    """Numbered source blocks [S1], [S2]... plus the matching list of {title, url} for the description.

    queries: {"en": [...], "hi": [...]} search phrases; keys: words a page must contain to count as relevant
    (so a search for one case never brings in an unrelated article).
    """
    queries = queries or {'en': [topic], 'hi': [topic]}
    keys = keys or topic.split()
    blocks, sources, texts, seen = [], [], [], set()

    def add(title, url, text):
        if url in seen:
            return
        seen.add(url)
        sources.append({'title': title, 'url': url})
        texts.append(text)
        blocks.append(f'[S{len(sources)}] {title}\n{text}')

    for url in extra_urls or []:
        try:
            title, text = page_text(url)
            if len(text) > 300:
                add(title, url, text)
        except Exception as error:
            print(f'Source page unreadable {url}: {error}')
    for query in (queries.get('en') or [])[:2]:
        for hit in web_search(query):
            if hit['url'] in seen or 'youtube.com' in hit['url']:
                continue
            try:
                title, text = (hit['title'], hit['text']) if len(hit.get('text') or '') > 400 else page_text(hit['url'])
            except Exception as error:
                print(f'Source page unreadable {hit["url"][:80]}: {error}')
                continue
            if len(text) > 400 and _relevant(title + ' ' + text, keys):
                add(title or hit['title'], hit['url'], text)
    for lang in ('en', 'hi'):
        for query in (queries.get(lang) or [])[:3]:
            try:
                for page in wikipedia(query, lang):
                    if _relevant(page['title'] + ' ' + page['text'][:3000], keys):
                        add(f'Wikipedia ({lang}): {page["title"]}', page['url'], page['text'])
            except Exception as error:  # research is best effort; the fact sheet step checks there is enough
                print(f'Wikipedia {lang} unavailable: {error}')
            try:
                for item in news(query, limit=6, lang=lang):
                    if _relevant(item['title'], keys):
                        add(item['title'], item['url'], f'News headline ({item["date"][:16]}): {item["title"]}')
            except Exception as error:
                print(f'News unavailable: {error}')
    return {'material': '\n\n'.join(blocks)[:30000], 'sources': sources[:20], 'texts': texts[:20]}
