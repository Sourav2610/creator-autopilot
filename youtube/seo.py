"""Packaging that gets clicks and search traffic, checked before anything is uploaded.

- Real search phrases come from YouTube's own autocomplete (free, no key), so titles and tags use words people type.
- The AI writes three title options from the fact sheet; the best one must pass the checks below.
- check() is the gate: title length and keyword, tags budget, hashtag rules, chapters, thumbnail text and contrast.
- english() and english_text() prepare the English title and description that viewers outside India are shown.
- thumbnail() makes a 1280x720 cover: the owner's face (when photos were sent) on one side, three or four huge words.
"""
import json
from pathlib import Path
import re
from urllib.parse import quote
from urllib.request import Request, urlopen

from core import ai

MISLEADING = re.compile(r'\b(live|official|breaking|leaked video|100% true|exposed)\b', re.I)


def autocomplete(query, lang='hi'):
    url = (f'https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&hl={lang}&q={quote(query)}')
    try:
        with urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=15) as response:
            return json.loads(response.read().decode('utf-8', 'replace'))[1][:10]
    except Exception:
        return []


def _words(text):
    return {w for w in re.findall(r'[a-z\u0900-\u097f0-9]{3,}', text.lower())}


def search_phrases(topic, keys=()):
    """Autocomplete phrases that share a whole word with the topic ("ghazi" must not pull in "ghaziabad")."""
    wanted = _words(topic) - {'ka', 'ki', 'ke', 'kya', 'aur', 'the'}
    phrases = []
    for query in [topic, *list(keys)[:3]]:
        for lang in ('hi', 'en'):
            for phrase in autocomplete(query, lang):
                if phrase not in phrases and _words(phrase) & wanted:
                    phrases.append(phrase)
    return phrases[:30]


def check(meta, vertical, chapters=None):
    """Problems that block upload quality; an empty list means ready."""
    problems = []
    title = meta.get('title', '')
    if not 20 <= len(title) <= 70:
        problems.append(f'Title must be 20-70 characters (now {len(title)}).')
    if MISLEADING.search(title):
        problems.append('Title must not claim LIVE/official/leaked/exposed.')
    keyword = (meta.get('keyword') or '').lower()
    if keyword and keyword not in title.lower()[:50]:
        problems.append(f'Put the main search phrase "{keyword}" in the first 50 characters of the title.')
    tags = meta.get('tags', [])
    if sum(len(t) + 1 for t in tags) > 480:
        problems.append('Tags must fit in 480 characters.')
    if not 5 <= len(tags) <= 15:
        problems.append('Use 5 to 15 tags.')
    if len(re.findall(r'#\w+', meta.get('description', ''))) > 15:
        problems.append('At most 15 hashtags in the description (YouTube ignores all of them above 60).')
    if vertical and '#Shorts' not in meta.get('description', ''):
        problems.append('Shorts need #Shorts in the description.')
    if chapters is not None and chapters and (len(chapters) < 3 or chapters[0][0] != 0):
        problems.append('Chapters need at least three, starting at 0:00.')
    return problems


def new_numbers(text, source):
    """Numbers in `text` that `source` never mentions: a sign of an invented fact. Small ones may be spelled out there."""
    def numbers(value):
        return {str(int(n)) for n in re.findall(r'\d+', re.sub(r'(?<=\d),(?=\d)', '', value))}
    return sorted(n for n in numbers(text) - numbers(source) if int(n) > 12)


def clip(text, most=4900):
    """At most `most` characters: YouTube allows 5,000 characters (not bytes, so Hindi credits are never cut early)."""
    return text[:most]


def english(pair):
    """A usable English {title, description} within YouTube's limits, or None. YouTube refuses < and >."""
    if not isinstance(pair, dict):
        return None
    title, description = (re.sub(r'[<>]', '', pair[k]).strip() if isinstance(pair.get(k), str) else '' for k in ('title', 'description'))
    if not title or not description or re.search(r'[\u0900-\u097f]', title) or MISLEADING.search(title):
        return None
    return {'title': title[:100].strip(), 'description': clip(description).strip()}


# The fixed lines youtube/make.py writes under every video, for the English description.
ENGLISH_LINES = {
    '📚 Sources (is video ki har baat inhi public sources par aadharit hai):': '📚 Sources (everything in this video is based on these public sources):',
    'Kahani kehne ka andaaz hamara hai; tathya upar diye sources se liye gaye hain. Jo baatein sources mein '
    'daave ya aarop ke roop mein hain, unhe daave ki tarah hi bataya gaya hai.':
        'The storytelling is ours; the facts come from the sources above. What the sources call a claim or an allegation is told as one.',
    'Visuals AI se bane illustrations hain, asli tasveerein nahi; aawaz synthetic hai.':
        'The visuals are AI illustrations, not real photographs; the voice is synthetic.',
    'Tasveerein asli archive se hain; naksha aur jahan "चित्रण" likha hai wo hamari drawing hai; aawaz synthetic hai.':
        'The photographs are from real archives; the map and anything marked "चित्रण" (illustration) are our drawings; the voice is synthetic.',
    'Jin tasveeron par "AI चित्रण" likha hai wo AI se bani hain, asli nahi; aawaz synthetic hai.':
        'Pictures marked "AI चित्रण" are made by AI, not real; the voice is synthetic.',
    '🎬 Poori kahani (full video):': '🎬 Full story (full video):',
    '— isi channel par.': 'on this channel.',
}
FOOT = re.compile(r'^\s*(#\w|⏱️|🎬|📚|🖼️|Sources?\b|Credits?\b|Photos?\b|Kahani Ka Saboot \|)|https?://', re.I)


def split_foot(description):
    """(story text, everything below it: chapters, sources, photo credits, hashtags)."""
    lines = description.split('\n')
    at = next((n for n, line in enumerate(lines) if FOOT.search(line)), len(lines))
    return '\n'.join(lines[:at]).strip(), '\n'.join(lines[at:]).strip()


def english_text(text, full_description):
    """The English description: its own story text above the same sources and credits, which must never go missing."""
    foot = split_foot(full_description)[1]
    for hindi, words in ENGLISH_LINES.items():
        foot = foot.replace(hindi, words)
    lines = foot.split('\n')
    while clip(whole := f'{text.strip()}\n\n' + '\n'.join(lines)) != whole:
        # too long: the last listed sources go first, never the photo credits or the note that pictures are drawn
        last = next((n for n in range(len(lines) - 1, -1, -1) if re.match(r'\d+\. ', lines[n])), None)
        if last is None:
            break
        del lines[last:last + (2 if 'http' in ''.join(lines[last + 1:last + 2]) else 1)]
    return clip(whole).strip()


def package(topic, title, description, tags, facts, vertical, keys=(), log=print):
    """Better title/tags/hashtags from real searches; falls back to the script's own when the AI is unavailable."""
    phrases = search_phrases(topic, keys)
    log(f'Search phrases: {phrases[:8]}')
    try:
        answer = ai.ask(
            f'Package a {"YouTube Short" if vertical else "long YouTube documentary"} for search and clicks. Hindi '
            f'channel, audience types Hinglish and Hindi.\nTopic: {topic}\nScript title: {title}\n'
            f'What people really search on YouTube: {phrases}\n'
            f'Verified facts (titles may only promise what these support): '
            f'{json.dumps([f.get("fact") for f in facts.get("facts", [])][:12], ensure_ascii=False)}\n'
            'Return JSON {"keyword": the single best search phrase from the list (or the topic), '
            '"titles": three options, 35-65 characters, keyword in the first 40 characters, curiosity gap, '
            'mix of Hindi (Devanagari) and English words is fine, no lies, no LIVE/official/leaked, '
            '"best": index 0-2 of the strongest, "tags": 10-15 tags mixing exact search phrases and broad ones, '
            '"hashtags": 3 hashtags without #, "first_line": a description opening line with the keyword and a hook, '
            '"thumb": 2-4 very short Hindi words for the thumbnail (different from the title, shocking but true), '
            '"en": {"title": natural English title of 35-70 characters with the name people search abroad, '
            '"description": 2-4 plain English sentences saying what the video shows, only from the facts above}}',
            json_mode=True, check=lambda a: [] if len(a.get('titles') or []) >= 2 and a.get('tags') else ['Give titles and tags.'])
    except Exception as error:
        log(f'SEO packaging skipped: {error}')
        return {'title': title, 'description': description, 'tags': tags, 'hashtags': tags[:3], 'keyword': '',
                'thumb': ' '.join(title.split()[:3])}
    titles = answer['titles']
    best = titles[int(answer.get('best') or 0) % len(titles)]
    candidates = [best] + [t for t in titles if t != best] + [title]
    meta = {'keyword': answer.get('keyword', ''), 'tags': [t.strip('# ') for t in answer['tags']][:15]}
    for option in candidates:
        meta['title'] = option.strip()
        if not [p for p in check({**meta, 'description': '#Shorts' if vertical else ''}, vertical) if 'Title' in p or 'title' in p]:
            break
    while sum(len(t) + 1 for t in meta['tags']) > 480:
        meta['tags'].pop()
    meta['description'] = f'{answer.get("first_line", "").strip()}\n\n{description}'.strip()
    meta['hashtags'] = [h.strip('# ').replace(' ', '') for h in answer.get('hashtags', [])][:3]
    meta['thumb'] = answer.get('thumb') or ' '.join(meta['title'].split()[:3])
    en = english(answer.get('en'))  # a bonus: without it the video goes up as before and the daily SEO job adds it later
    if en and not new_numbers(f'{en["title"]} {en["description"]}', json.dumps([topic, title, description, facts], ensure_ascii=False)):
        meta['en'] = en
    return meta


def chapter_lines(beats):
    """[(seconds, title)] from chapter cards whose start time the renderer recorded."""
    marks = [(round(b['start']), b.get('big_word', '').strip()) for b in beats
             if b.get('card') and b.get('line', '').startswith('अध्याय') and 'start' in b]
    if marks and marks[0][0] > 0:
        marks.insert(0, (0, 'शुरुआत'))
    return [(s, t) for n, (s, t) in enumerate(marks) if n == 0 or s - marks[n - 1][0] >= 10]


def stamp(seconds):
    h, rest = divmod(int(seconds), 3600)
    m, s = divmod(rest, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


def thumbnail(picture, words, path, face=None):
    """1280x720: graded scene, the owner's face cut in on the right (if any), huge stroked words on the left."""
    import numpy as np  # only covers need it: the daily SEO job runs without installing anything
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
    from core import media
    scene = Image.open(picture).convert('RGB')
    scale = max(1280 / scene.width, 720 / scene.height)
    scene = scene.resize((int(scene.width * scale) + 1, int(scene.height * scale) + 1))
    left, top = (scene.width - 1280) // 2, (scene.height - 720) // 2
    canvas = ImageEnhance.Contrast(scene.crop((left, top, left + 1280, top + 720))).enhance(1.25)
    shade = Image.new('L', (1280, 720))
    shade.putdata([int(200 * max(0, 1 - x / 900)) for y in range(720) for x in range(1280)])
    canvas = Image.composite(Image.new('RGB', (1280, 720), (0, 0, 0)), canvas, shade)
    text_width = 1180
    if face is not None:
        portrait = Image.fromarray(face).convert('RGB')
        portrait = portrait.resize((int(portrait.width * 720 / portrait.height), 720))
        w = portrait.width
        mask = Image.new('L', portrait.size, 0)
        ImageDraw.Draw(mask).ellipse((w * 0.12, 20, w * 0.95, 900), fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(35))
        x = 1280 - w + int(w * 0.05)
        glow = Image.new('RGB', portrait.size, (255, 190, 40))
        canvas.paste(glow, (x - 10, 0), mask.point(lambda v: int(v * 0.4)))
        canvas.paste(portrait, (x, 0), mask)
        text_width = max(560, x + int(w * 0.12) - 90)
    work = Path(path).parent
    lines, size = media.fit_text(words, media.FONT, text_width, 150, 70, max_lines=2)
    canvas.save(work / 'thumb_base.jpg', quality=95)
    font = media._local(work, media.FONT)
    filters = []
    top = 360 - len(lines) * size * 0.62
    for n, line in enumerate(lines):
        (work / f'thumb{n}.txt').write_text(line, encoding='utf-8')
        filters.append(f'drawtext=fontfile={font}:textfile=thumb{n}.txt:expansion=none:fontsize={size}:'
                       f'fontcolor={"0xFFD60A" if n == 0 else "white"}:borderw={max(6, size // 14)}:bordercolor=black:'
                       f'x=60:y={int(top + n * size * 1.15)}')
    media.run('-i', 'thumb_base.jpg', '-vf', ','.join(filters), '-frames:v', 1, '-q:v', 2, Path(path).name, cwd=work)
    canvas = Image.open(path)
    grey = np.asarray(canvas.convert('L'), dtype=np.float32)
    return {'contrast': float(grey.std()), 'words': len(words.split())}
