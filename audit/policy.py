"""Policy watch: reads the YouTube and Instagram rule pages every week and keeps our writers inside them.

Each page's text is fingerprinted; when a page is new or changed, the AI turns it into short, concrete rules for
this channel. The rules are saved as `policy_rules` (every script and caption prompt reads them through
worker_api.guidance()) and the owner gets a Telegram note listing what changed.
"""
import hashlib
import html
import re
from urllib.request import Request, urlopen

from core import ai, worker_api

PAGES = {
    'YouTube monetization (YPP) policies': 'https://support.google.com/youtube/answer/1311392?hl=en',
    'YouTube Partner Program eligibility': 'https://support.google.com/youtube/answer/72851?hl=en',
    'YouTube altered or synthetic content': 'https://support.google.com/youtube/answer/14328491?hl=en',
    'YouTube misinformation': 'https://support.google.com/youtube/answer/10834785?hl=en',
    'YouTube spam and deceptive practices': 'https://support.google.com/youtube/answer/2801973?hl=en',
    'YouTube violent or graphic content': 'https://support.google.com/youtube/answer/2802008?hl=en',
    'YouTube advertiser-friendly guidelines': 'https://support.google.com/youtube/answer/6162278?hl=en',
    'YouTube copyright and fair use': 'https://support.google.com/youtube/answer/9783148?hl=en',
}


def page(url):
    raw = urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0 creator-autopilot'}), timeout=40).read()
    raw = re.sub(r'(?is)<(script|style|noscript|header|footer|nav)[^>]*>.*?</\1>', ' ', raw.decode('utf-8', 'replace'))
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'(?s)<[^>]+>', ' ', raw))).strip()


def watch(log=print):
    """Returns (changed page names, notes for the owner)."""
    seen = worker_api.memory_get('policy_hashes') or {}
    saved = worker_api.memory_get('policy_rules') or {}
    changed, texts, failed = [], {}, []
    for name, url in PAGES.items():
        try:
            text = page(url)
            text = text[text.find(' ', 400):][:12000]  # skip the site menu
            if len(text) < 500:
                raise ValueError('page needs a browser')
        except Exception as error:
            failed.append(name)
            log(f'policy page unreadable: {name}: {error}')
            continue
        digest = hashlib.sha256(text.encode()).hexdigest()[:16]
        if seen.get(name) != digest:
            changed.append(name)
        seen[name] = digest
        texts[name] = text
    notes = []
    if changed or not saved.get('rules'):
        material = '\n\n'.join(f'## {name}\n{texts[name][:5000]}' for name in (changed or texts))
        answer = ai.ask(
            'You keep a Hindi documentary YouTube channel and an Instagram account safe and monetizable. It uses '
            'AI-generated realistic visuals, a synthetic narrator voice, researched facts with sources, true crime, '
            'history and news topics, and Instagram shayari reels (also follow Instagram community guidelines and music/text copyright as you know them).\n'
            f'Current rules: {saved.get("rules", [])}\n\nPolicy pages (new or changed):\n{material}\n\n'
            'Return JSON {"rules": up to 14 short imperative rules our writers and editors must follow (keep still-valid '
            'current rules, update or add from these pages; focus on monetization, inauthentic/repetitive content, AI '
            'disclosure, graphic violence, misinformation, copyright, titles/thumbnails), '
            '"changes": up to 4 Hinglish lines telling the owner what is new and what we changed (empty if nothing '
            'material)}', json_mode=True,
            check=lambda a: [] if isinstance(a.get('rules'), list) and a['rules'] else ['Give rules.'])
        worker_api.memory_put('policy_rules', {'rules': answer['rules'][:14], 'pages': list(PAGES)}, days=365)
        notes = answer.get('changes') or []
    worker_api.memory_put('policy_hashes', seen, days=365)
    if failed:
        notes.append(f'{len(failed)} policy page(s) padh nahi paya; agle hafte phir koshish.')
    return changed, notes
