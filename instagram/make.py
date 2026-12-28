"""Produce one Instagram item from a Worker job: the daily post, the evening story, or a shayari reel.

photo: the owner's own avatar placed in the weekday's place and outfit (settings instagram.week), face
       checked against the avatar before it is shown, caption and hashtags; signed.
story: one of the avatar looks, full 9:16, with a two-line shayari for the weekday's mood; signed.
reel:  original Hindi/Urdu shayari, slow narration, kinetic word-by-word lyric typography
       over a moody AI background with a soft synthesised pad.
Nothing is posted here; the preview goes to Telegram and publish.yml posts after approval.
"""
import json
import os
from pathlib import Path
import sys
import re
import time
from urllib.parse import quote
from urllib.request import Request, urlopen

import numpy as np

from core import ai, media, telegram, worker_api

ROOT = Path(__file__).resolve().parent.parent
SETTINGS = json.loads((ROOT / 'config' / 'settings.json').read_text(encoding='utf-8'))
MOMENTS = json.loads((ROOT / 'config' / 'moments.json').read_text(encoding='utf-8'))
OUT = Path(os.environ.get('OUT_DIR', 'out'))
SYSTEM = ('You write for the Instagram account of Sourav Mahadev, a young Indian man: confident, warm, '
          'spiritual (Mahadev devotee), loves travel, nature, style and the occasional ride. Hinglish captions, '
          'no cringe, no fake claims, no brand names.')
MAX_HASHTAGS = 5  # Instagram's own limit per post or reel since December 2025 (@creators); few and specific
SIGNATURE = SETTINGS['instagram'].get('signature', 'Sourav Mahadev')
SIGN_FONT = 'https://github.com/google/fonts/raw/main/ofl/greatvibes/GreatVibes-Regular.ttf'
VEHICLE_RULE = ('If any car or bike is in the picture, its number plate must not be readable: show it from an angle '
                'where the plate is hidden, or out of focus.')


def log(text):
    print(f'[{time.strftime("%H:%M:%S")}] {text}', flush=True)


# ---------------- photo ----------------
def sign(image, vertical=False):
    """The owner's signature in the corner of every picture, the way photographers sign their work."""
    font = OUT / 'font_signature.ttf'
    if not font.exists():
        try:
            with urlopen(SIGN_FONT, timeout=60) as response:
                font.write_bytes(response.read())
        except Exception as error:
            log(f'signature font unavailable ({error}); using the bold font')
            font = OUT / media._local(OUT, media.FONT_LATIN)
    (OUT / 'signature.txt').write_text(SIGNATURE, encoding='utf-8')
    size = 64 if vertical else 58
    signed = image.with_name(image.stem + '_signed.jpg')
    media.run('-i', image.name, '-vf',
              f'drawtext=fontfile={font.name}:textfile=signature.txt:expansion=none:fontcolor=white@0.88:'
              f'fontsize={size}:x=w-tw-46:y=h-th-{150 if vertical else 40}:shadowcolor=black@0.55:shadowx=2:shadowy=2',
              '-q:v', 1, signed.name, cwd=image.parent)
    signed.replace(image)


def own_style():
    """Captions of the owner's own recent posts, so new posts look like his feed (read with his token)."""
    worker_api.load_instagram()
    user, token = os.environ.get('IG_USER_ID'), os.environ.get('IG_ACCESS_TOKEN')
    if not (user and token):
        return []
    try:
        with urlopen(f'https://graph.facebook.com/v21.0/{user}/media?fields=caption,media_type&limit=15'
                     f'&access_token={token}', timeout=30) as response:
            return [m['caption'][:300] for m in json.load(response).get('data', []) if m.get('caption')][:12]
    except Exception as error:
        log(f'own posts unreadable: {str(error)[:120]}')
        return []


WEEKDAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']


def day_plan(job):
    """This date's entry of the weekly post/story plan (settings instagram.week)."""
    import datetime as dt
    try:
        date = dt.date.fromisoformat(job.get('date') or job['id'].split('-', 1)[1][:10])
    except Exception:
        date = dt.date.today()
    festival = SETTINGS['instagram'].get('festivals', {}).get(str(date))
    if festival:  # festival days: the festival's own look, place and greeting
        return date, {'theme': festival['name'], 'stock': f'fest-{date}', **festival}
    number = moment_number(date)
    if number is not None:
        return date, {**MOMENTS[number], 'stock': f'm{number:02d}'}
    return date, SETTINGS['instagram'].get('week', {}).get(WEEKDAYS[date.weekday()], {})


def moment_number(date):
    """Which of the prepared moments (config/moments.json) this date shows; None before the owner's start date."""
    import datetime as dt
    start = SETTINGS['instagram'].get('start_date')
    if not start or not MOMENTS or date < dt.date.fromisoformat(start):
        return None
    return (date - dt.date.fromisoformat(start)).days % len(MOMENTS)


def first_round(date):
    """The captions written with the moments are used once; later rounds get new ones from the AI."""
    import datetime as dt
    return moment_number(date) is not None and (date - dt.date.fromisoformat(SETTINGS['instagram']['start_date'])).days < len(MOMENTS)


def banked(job, need):
    """The content bank's text for this job (written ahead), unless the owner asked for a new version."""
    if job.get('brief') or int(job.get('attempt', 1)) > 1 or not job.get('id'):
        return None
    try:
        pack = worker_api.memory_get(f'pack:{job["id"]}')
        return pack if pack and all(pack.get(k) for k in need) else None
    except Exception as error:
        log(f'Bank unavailable: {error}')
        return None


def with_hashtags(text, tags):
    """The text and at most MAX_HASHTAGS tags; tags the AI wrote inside the text are dropped, they count too."""
    text = re.sub(r'[ \t]*#\S+', '', text).strip()
    tags = list(dict.fromkeys(h.lstrip('#').replace(' ', '') for h in tags))
    return f'{text}\n\n' + ' '.join('#' + h for h in tags[:MAX_HASHTAGS] if h)


def plan_photo(job):
    """Caption, hashtags and pose for the day's post (AI; the bank writes it days ahead)."""
    date, plan = day_plan(job)
    theme = plan.get('theme') or job.get('theme') or 'nature'
    brief = f' Owner feedback for this version: {job["brief"]}' if job.get('brief') else ''
    rules = worker_api.guidance()
    brief += f'\n{rules}' if rules else ''
    mine = own_style()
    if mine:
        brief += ('\nThe owner\'s own recent captions (match this voice and kind of post, never copy them):\n- '
                  + '\n- '.join(mine))
    return ai.ask(
        f'Plan the Instagram photo post for {date:%A}. Theme: {theme}. Place: {plan.get("place", theme)}. '
        f'Outfit: {plan.get("outfit", "casual everyday clothes")}.'
        + (f' Today is {plan["name"]}: the caption wishes everyone ({plan.get("greeting", "")}) warmly.' if plan.get('greeting') else '')
        + f'{brief}\n'
        f'Recent posts (do not repeat their caption): {"; ".join(used_lines()[-25:])}\n'
        'Return JSON {"pose": one English sentence on his natural pose and expression in that place (candid, '
        'relaxed, no props that hide his face), "caption": Hinglish caption of two to four lines with one emoji at '
        'most per line and no hashtags; its first line naturally names what the photo shows (the place, thing or '
        'activity) in words people search for, never a list of keywords, '
        f'"hashtags": exactly {MAX_HASHTAGS} hashtags without spaces, specific to this photo, no generic ones '
        'like love, instagood, explore or reels}', SYSTEM, json_mode=True,
        check=lambda a: [] if a.get('pose') and a.get('caption') and len(a.get('hashtags') or []) >= 3 else
        ['Give pose, caption and at least three hashtags.'])


def photo(job):
    """The day's feed post: the owner's avatar in the weekday's place and outfit, face checked, signed."""
    from core import avatar_photo
    date, plan = day_plan(job)
    theme = plan.get('theme') or job.get('theme') or 'nature'
    OUT.mkdir(exist_ok=True)
    picture = OUT / 'photo.jpg'
    ahead = ROOT / 'assets' / 'posts' / f'{plan.get("stock", f"ig-{date}")}-0'  # made days ahead by core/post_bank.py
    fresh = job.get('brief') or int(job.get('attempt', 1)) > 1
    written = None
    if plan.get('caption') and first_round(date):
        written = {'pose': plan['doing'], 'caption': plan['caption'], 'hashtags': plan['hashtags'].split()}
    if not fresh and ahead.with_suffix('.jpg').exists() and ahead.with_suffix('.json').exists():
        made = json.loads(ahead.with_suffix('.json').read_text(encoding='utf-8'))
        engine, look, score = made['engine'], made['look'], made['face_match']
        text = written or banked(job, ('pose', 'caption', 'hashtags')) or plan_photo(job)
        picture.write_bytes(ahead.with_suffix('.jpg').read_bytes())
        log(f'Picture made ahead on {made.get("made")} ({engine}, face {score})')
    else:
        text = written or banked(job, ('pose', 'caption', 'hashtags')) or plan_photo(job)
        pose = ' '.join(x for x in (plan.get('doing') or text['pose'], job.get('brief')) if x)
        try:
            engine, look, score = avatar_photo.scene(plan.get('outfit', 'a casual shirt with jeans'),
                                                     plan.get('place', theme), pose, picture,
                                                     date.toordinal() + 1000 * int(job.get('attempt', 1)), log=log,
                                                     frame=plan.get('frame', ''))
        except RuntimeError as error:
            raise Held(str(error)) from None
    media.run('-i', picture.resolve(), '-vf', 'scale=1080:1350:force_original_aspect_ratio=increase:flags=lanczos,'
              'crop=1080:1350,unsharp=5:5:0.6', '-q:v', 1, (OUT / 'post.jpg').resolve())
    sign(OUT / 'post.jpg')
    caption = with_hashtags(text['caption'], text['hashtags'])
    try:
        remember_used(f'photo: {text["caption"].splitlines()[0]} | {theme}')
    except Exception as error:
        log(f'post memory skipped: {error}')
    meta = {'type': 'photo', 'theme': theme, 'caption': caption[:2200], 'image_source': f'owner-face avatar {engine}',
            'look': look, 'face_match': score, 'owner_face': True}
    if plan.get('alt') and not job.get('brief'):  # a version changed on request may no longer show what it says
        meta['alt'] = plan['alt']
    try:
        telegram.photo(OUT / 'post.jpg', f'📸 FEED POST {date:%a %d %b} 09:00 (exact jo post hoga, 4:5)\n'
                                         f'Theme: {theme} · AI photo · chehra match {score:.2f}\n\n{caption}'[:1000])
        telegram.document(OUT / 'post.jpg', 'Full quality post file')
    except Exception as error:
        log(f'Telegram preview failed: {error}')
    return meta


STORY_FALLBACK = {
    'bhakti': ['जो मिला उसका शुक्र है, जो नहीं मिला वो महादेव की मर्ज़ी', 'हर हर महादेव'],
    'dosti': ['कुछ रिश्ते ख़ून के नहीं, दिल के होते हैं', 'और वही सबसे गहरे होते हैं'],
    'tanhai': ['भीड़ में भी अकेले हैं हम', 'ये शहर बड़ा है, पर दिल छोटा'],
    'safar': ['मंज़िल का पता नहीं', 'पर रास्ते बहुत ख़ूबसूरत हैं'],
    'khud se mohabbat': ['दूसरों से पहले', 'ख़ुद से मोहब्बत करना सीखो'],
    'yaadein': ['कुछ यादें ढलते सूरज जैसी होती हैं', 'जाती भी हैं, और रोशनी भी छोड़ जाती हैं'],
    'maa': ['दुनिया की हर दुआ एक तरफ़', 'और माँ की एक दुआ एक तरफ़'],
}


STORY_LINE = {'bhakti': 'आज की सुबह महादेव के नाम', 'cinematic': 'शहर की शाम, अपनी रफ़्तार',
              'nature': 'थोड़ा सुकून, थोड़ी हरियाली', 'bike ride': 'सड़क लंबी है, सफ़र अपना',
              'book reading': 'एक कप चाय और कुछ पन्ने', 'Thar travel': 'रेत, हवा और अपनी थार',
              'sports': 'मैदान वही, जोश नया'}
STORY_POSE = 'A candid moment: he looks away from the camera, relaxed and natural, as if a friend took the photo.'


def plan_story(job):
    """The evening story's one short line (owner, 2026-12-20: an avatar photo story, never a shayari)."""
    date, plan = day_plan(job)
    theme = plan.get('theme') or job.get('theme') or 'zindagi'
    try:
        reply = ai.ask(
            f'Write ONE short line (3 to 8 words) in Hindi (Devanagari) for an Instagram story photo of a young man. '
            f'Theme: {theme}. Place: {plan.get("place", "")}. It must sound like a real person\'s own story text, '
            'warm and simple: not a shayari, no rhyme, no hashtags, no emoji.\n'
            f'Do not repeat: {"; ".join(used_lines()[-25:])}\nReturn JSON {{"line": "..."}}',
            SYSTEM, json_mode=True,
            check=lambda a: [] if 2 <= len(str(a.get('line') or '').split()) <= 9 else ['Give one line of 3 to 8 words.'])
        line = str(reply['line']).strip()
    except Exception as error:  # the story must still go out on a day with no AI quota
        log(f'story line by AI failed ({str(error)[:120]}); using a stock line')
        line = STORY_LINE.get(theme, 'आज का दिन, अपने अंदाज़ में')
    return {'line': line, 'lines': [line], 'theme': theme}


def avatar_story(job, date, plan, text, pose, festival=False):
    """The evening story: the owner's avatar in the day's scene (or the festival's), full 9:16, one line and his sign."""
    from core import avatar_photo
    OUT.mkdir(exist_ok=True)
    picture = OUT / 'story_photo.jpg'
    ahead = ROOT / 'assets' / 'posts' / f'{plan.get("stock", f"ig-{date}")}-1'
    if ahead.with_suffix('.jpg').exists() and not job.get('brief') and int(job.get('attempt', 1)) == 1:
        picture.write_bytes(ahead.with_suffix('.jpg').read_bytes())
        made = json.loads(ahead.with_suffix('.json').read_text(encoding='utf-8')) if ahead.with_suffix('.json').exists() else {}
        look, score = made.get('look', ''), made.get('face_match', 0)
    else:
        try:
            _, look, score = avatar_photo.scene(plan.get('outfit', 'a casual shirt with jeans'),
                                                plan.get('place', plan.get('name') or plan.get('theme', 'nature')),
                                                ' '.join(x for x in (pose, job.get('brief')) if x), picture,
                                                date.toordinal() + 3 + 1000 * int(job.get('attempt', 1)), log=log,
                                                width=864, height=1536, frame=plan.get('frame', ''))
        except RuntimeError as error:
            raise Held(str(error)) from None
    devanagari = media_devanagari(text)
    font = media._local(OUT, media.FONT if devanagari else media.FONT_LATIN)
    (OUT / 'greeting.txt').write_text(text, encoding='utf-8')
    media.run('-i', picture.resolve(), '-vf',
              'scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,'
              'drawbox=x=0:y=ih*0.74:w=iw:h=ih*0.16:color=black@0.35:t=fill,'
              f'drawtext=fontfile={font}:textfile=greeting.txt:expansion=none:fontcolor=white:fontsize={84 if festival else 66}:'
              'x=(w-tw)/2:y=h*0.82-th/2:borderw=3:bordercolor=black@0.5', '-q:v', 1, 'story.jpg', cwd=OUT)
    sign(OUT / 'story.jpg', vertical=True)
    name = plan.get('name') or plan.get('theme', '')
    meta = {'type': 'story', 'theme': name, 'line': text, 'look': look, 'face_match': score, 'owner_face': True,
            'caption': ''}
    try:
        telegram.photo(OUT / 'story.jpg', f'📱 STORY {date:%a %d %b} 19:00 · {name} (exact jo story mein lagega)'[:1000])
    except Exception as error:
        log(f'Telegram preview failed: {error}')
    return meta


def story(job):
    """The evening story: festival days the festival scene and greeting, other days the day's theme and one line."""
    date, plan = day_plan(job)
    if plan.get('greeting'):
        return avatar_story(job, date, plan, plan['greeting'], 'He smiles warmly at the camera, celebrating.', True)
    text = {'line': plan['line']} if plan.get('line') and first_round(date) else banked(job, ('line',)) or plan_story(job)
    try:
        remember_used(f'story: {text["line"]}')
    except Exception as error:
        log(f'post memory skipped: {error}')
    return avatar_story(job, date, plan, text['line'], plan.get('story_doing') or STORY_POSE)


SHAYARI = SETTINGS['instagram'].get('shayari', {})
FILLERS = ('इरशाद', 'वाह', 'तालियाँ', 'तालियां', 'मुकर्रर', 'क्या बात')


REFERENCE_OWNER = {}  # caption -> profile it came from


def used_lines():
    try:
        return worker_api.memory_get('ig_used') or []
    except Exception:
        return []


def remember_used(text):
    used = used_lines()
    used.append(text[:120])
    worker_api.memory_put('ig_used', used[-300:], days=365)


def _plain(text):
    return re.sub(r'[^\u0900-\u097f\w]+', '', text or '')


def reference_style():
    """Captions of the reference shayari profiles, used only to learn tone and delivery.

    Profiles come from settings and from Instagram links sent to the bot. Captions are read with the
    Instagram Graph API business discovery call, which works for public creator/business accounts.
    """
    names = list(SHAYARI.get('reference_profiles') or [])
    try:
        for item in worker_api.memory_get('references') or []:
            match = re.search(r'instagram\.com/([A-Za-z0-9_.]+)/?(?:$|\?)', item.get('url', ''))
            if match and match.group(1) not in ('reel', 'reels', 'p', 'stories') and match.group(1) not in names:
                names.append(match.group(1))
    except Exception as error:
        log(f'references unavailable: {error}')
    worker_api.load_instagram()
    user, token = os.environ.get('IG_USER_ID'), os.environ.get('IG_ACCESS_TOKEN')
    if not (names and user and token):
        return []
    examples = []
    for name in names[:6]:
        fields = f'business_discovery.username({name}){{media.limit(12){{caption}}}}'
        try:
            with urlopen(f'https://graph.facebook.com/v21.0/{user}?fields={quote(fields)}&access_token={token}',
                         timeout=30) as response:
                media_list = json.load(response)['business_discovery']['media']['data']
        except Exception as error:
            log(f'reference @{name} unreadable: {str(error)[:120]}')
            continue
        for item in [m for m in media_list if media_devanagari(m.get('caption'))][:5]:
            examples.append(item['caption'][:600])
            REFERENCE_OWNER[item['caption'][:600]] = name
    log(f'Style references: {len(examples)} captions from {len(names)} profiles')
    return examples[:20]


def overlaps(lines, examples, n=4):
    """True when any n-word run of our lines appears in a reference: we learn style, never copy."""
    source = ' '.join(examples).split()
    seen = {' '.join(source[i:i + n]) for i in range(len(source) - n + 1)}
    for line in lines:
        words = line.split()
        if any(' '.join(words[i:i + n]) in seen for i in range(len(words) - n + 1)):
            return True
    return False


# Poets whose work is public domain in India (copyright ends 60 years after the poet's death).
PUBLIC_DOMAIN_POETS = {
    'ग़ालिब': 'Mirza Ghalib', 'गालिब': 'Mirza Ghalib', 'ghalib': 'Mirza Ghalib',
    'मीर': 'Mir Taqi Mir', 'mir taqi': 'Mir Taqi Mir', 'मोमिन': 'Momin Khan Momin', 'momin': 'Momin Khan Momin',
    'ज़ौक़': 'Sheikh Ibrahim Zauq', 'zauq': 'Sheikh Ibrahim Zauq', 'दाग़': 'Daagh Dehlvi', 'दाग': 'Daagh Dehlvi',
    'daagh': 'Daagh Dehlvi', 'dagh': 'Daagh Dehlvi', 'इक़बाल': 'Allama Iqbal', 'इकबाल': 'Allama Iqbal',
    'iqbal': 'Allama Iqbal', 'कबीर': 'Kabir', 'kabir': 'Kabir', 'अकबर इलाहाबादी': 'Akbar Allahabadi',
    'akbar allahabadi': 'Akbar Allahabadi', 'हसरत मोहानी': 'Hasrat Mohani', 'hasrat mohani': 'Hasrat Mohani',
    'फ़ानी': 'Fani Badayuni', 'fani': 'Fani Badayuni', 'जिगर': 'Jigar Moradabadi', 'jigar': 'Jigar Moradabadi',
    'मजाज़': 'Asrar-ul-Haq Majaz', 'majaz': 'Asrar-ul-Haq Majaz', 'बहादुर शाह ज़फ़र': 'Bahadur Shah Zafar',
    'zafar': 'Bahadur Shah Zafar', 'नज़ीर अकबराबादी': 'Nazeer Akbarabadi', 'nazeer': 'Nazeer Akbarabadi',
}


def public_domain_poet(name):
    low = str(name or '').lower()
    return next((full for key, full in PUBLIC_DOMAIN_POETS.items() if key in low), '')


def pick_mode(job_id=''):
    """Copyright-free only: a public-domain classic or an original in the reference style, alternating."""
    mode = SHAYARI.get('source', 'classic_and_original')
    if mode == 'reference_reel':  # reels come from the reference recitations; text fallback: reference posts
        return 'credited_reference'
    if mode in ('classic_public_domain', 'original', 'famous', 'credited_reference'):
        return mode
    # 'classic_and_original' (and the retired 'credited_reference', which copied living poets): alternate daily.
    day = int(time.strftime('%j'))
    return 'classic_public_domain' if (day + len(job_id)) % 2 == 0 else 'original'


def write_shayari(topic, brief='', job_id=''):
    examples = reference_style()  # read only to learn tone, meter and pattern; never copied
    mode = pick_mode(job_id)
    log(f'Shayari mode: {mode}')
    classic = mode == 'classic_public_domain'
    famous = mode == 'famous'  # owner, 2026-12-20: well-known shayari like his references, poet credited
    # Owner, 2026-12-20: shayari only from his reference profiles' posts, nothing made up; credited in the caption.
    # When no reference post can be read, a famous credited shayari is used instead of writing one.
    credited = mode == 'credited_reference' and bool(examples)
    famous = famous or (mode == 'credited_reference' and not examples)
    used = used_lines()

    def check(answer):
        lines = answer.get('lines') or []
        problems = []
        if lines and _plain(lines[0])[:40] in {_plain(u)[:40] for u in used}:
            problems.append('This shayari was already posted. Choose a different one.')
        if credited:
            source = examples[answer.get('from', 0) - 1] if 0 < int(answer.get('from') or 0) <= len(examples) else ''
            if not source or any(_plain(line) not in _plain(source) for line in lines):
                problems.append('Copy the lines exactly from one numbered reference post and give its number in "from".')
            return problems
        if famous and not str(answer.get('poet') or '').strip():
            problems.append('Name the poet who wrote these famous lines in "poet".')
        if not (2 if famous else 4) <= len(lines) <= 6:
            problems.append('Give four to six lines (at least two full shers): a lone couplet feels unfinished.')
        for n, line in enumerate(lines, 1):
            if not media_devanagari(line) or not 3 <= len(line.split()) <= 11:
                problems.append(f'Line {n} must be Devanagari with three to eleven words.')
            if any(word in line for word in FILLERS):
                problems.append(f'Line {n}: no audience words (irshad, wah, taaliyan), only the poem.')
        if examples and not (classic or famous) and overlaps(lines, examples):
            problems.append('Some words repeat a reference poem. Write completely new lines in that style.')
        if classic and not public_domain_poet(answer.get('poet')):
            problems.append('Only a poet who died before 1960 (Ghalib, Mir, Momin, Zauq, Daagh, Iqbal, Kabir, Akbar '
                            'Allahabadi, Hasrat Mohani, Fani, Jigar, Majaz, Zafar, Nazeer): name him in "poet".')
        if not problems:
            problems += judge(lines, answer.get('poet', '') if (classic or famous) else '')
        return problems

    style = ''
    if examples:
        style = ('\n\nStudy ONLY the style of these reference shayaris: their tone, meter, word choice, how the '
                 'first line sets up and the last line lands. Do NOT reuse their lines or phrases.\n<references>\n'
                 + '\n---\n'.join(examples) + '\n</references>')
    if credited:
        style = '\n<references>\n' + '\n'.join(f'[{n}] {e}' for n, e in enumerate(examples, 1)) + '\n</references>'
        task = (f'From the numbered reference posts, pick ONE shayari that fits: {topic}. Copy its four to six lines '
                'exactly as written (only drop hashtags/emojis), put the post number in "from", and the poet\'s name in '
                '"poet" if the post names one, else "".')
    elif famous:
        task = (f'Choose a FAMOUS, much-loved shayari (two to six lines: one or two shers of the same ghazal or nazm) '
                f'on: {topic}, the kind shared again and again on Instagram shayari pages, by a well-known poet '
                '(for example Jaun Elia, Ahmad Faraz, Faiz Ahmad Faiz, Mirza Ghalib, Bashir Badr, Rahat Indori, Gulzar, '
                'Nida Fazli, Parveen Shakir, Waseem Barelvi, Munawwar Rana, Wasi Shah, Tehzeeb Hafi, Ali Zaryoun, '
                'Kumar Vishwas). Quote it word for word exactly as the poet wrote it, in Devanagari; if you are not '
                'sure of every word, choose another one you know exactly. Put the poet in "poet".'
                + (' The reference posts below show the kind of shayari the owner loves.' if examples else ''))
    elif classic:
        task = (f'Choose a famous, well-known sher or short ghazal excerpt (two to six lines) on: {topic}, by a poet '
                'who died before 1960 so the text is public domain in India (Ghalib, Mir Taqi Mir, Momin, Zauq, Daagh, '
                'Iqbal, Kabir, Akbar Allahabadi, Hasrat Mohani, Fani, Jigar, Majaz, Bahadur Shah Zafar, Nazeer). '
                'Quote it word for word exactly as the poet wrote it, in Devanagari; if you are not sure of the exact '
                'words, choose a sher you know exactly. Add "poet".')
    else:
        task = (f'Write a completely ORIGINAL Hindi-Urdu shayari (four to six lines, Devanagari) on: {topic}. '
                'It must not copy or paraphrase any existing poet. Simple everyday words, strong imagery, '
                'an emotional turn in the last line.')
    return ai.ask(
        f'{task}{(" Owner feedback: " + brief) if brief else ""}{style}\n'
        'Only the poem itself: no "irshad", "wah", applause or stage talk. '
        'Return JSON {"title": short Hinglish title, "lines": the lines, "poet": poet name or "", '
        '"mood": one of sad, romantic, hopeful, spiritual, '
        '"visual": English description of one cinematic scene the poet himself is in, matching the poem '
        '(place, time of day, light, weather, what he is doing; e.g. alone on a rainy railway platform at night), '
        '"action": in English, the one slow movement he makes in that scene (e.g. walks along the wet platform and '
        'looks back), '
        f'"icons": for each line, one picture that fits what the line MEANS, from: {ICON_CHOICES} '
        '(e.g. a lamp\'s flame gets diya, the last sip of tea gets chai; in "रुमाल दिया" दिया means gave, so handkerchief), '
        '"caption": two-line Hinglish caption without hashtags, "hashtags": 5 specific hashtags, "from": reference number or 0}',
        'You are a modern Hindi-Urdu poet and performer who knows how Instagram shayari is recited.',
        json_mode=True, check=check)


def judge(lines, poet=''):
    """A strict second reader: weak or flat shayari, and classics that are not the poet's real words, go back."""
    try:
        verdict = ai.ask(
            'Judge this Hindi-Urdu shayari for an Instagram reel:\n' + '\n'.join(lines)
            + (f'\nCredited to: {poet}' if poet else '')
            + '\nReturn JSON {"score": 1 to 10 for emotional depth, fresh imagery, rhythm and a last line that hits '
              'the heart (8 or more only if people would save and share it), "why": one short English sentence, '
              '"genuine": true only if these are word for word the real, well-known lines of the credited poet '
              '(true when no poet is credited)}',
            'You are a strict editor of Urdu and Hindi poetry who has read every great shayar.',
            json_mode=True, check=lambda a: [] if isinstance(a.get('score'), (int, float)) else ['Give "score" as a number.'])
    except Exception as error:  # the judge is a bonus; never lose the reel over it
        log(f'shayari judge unavailable: {str(error)[:80]}')
        return []
    log(f'Shayari judge: {verdict.get("score")}/10 {verdict.get("why", "")}')
    problems = []
    if verdict['score'] < 8:
        problems.append(f'Too weak ({verdict["score"]}/10: {verdict.get("why", "")}). Write a deeper, more moving '
                        'shayari with vivid imagery and a last line that lands.')
    if poet and verdict.get('genuine') is False:
        problems.append('These are not that poet\'s real words. Choose a famous sher you know word for word.')
    return problems


def media_devanagari(text):
    return any('\u0900' <= ch <= '\u097f' for ch in text or '')


def pad(seconds, mood):
    t = np.arange(int(media.RATE * seconds)) / media.RATE
    roots = {'sad': [220.0, 261.63, 329.63], 'romantic': [246.94, 311.13, 369.99],
             'hopeful': [261.63, 329.63, 392.0], 'spiritual': [146.83, 220.0, 293.66]}.get(mood, [220.0, 261.63, 329.63])
    chord = sum(np.sin(2 * np.pi * f * t) * (0.5 + 0.5 * np.sin(2 * np.pi * t / (7 + i))) for i, f in enumerate(roots))
    swell = np.minimum(1, t / 2.5) * np.minimum(1, (seconds - t) / 2.5)
    return (0.06 * chord * swell).astype(np.float32)  # louder in the pauses; ducked under the voice


class Held(Exception):
    """The reel failed the automatic quality check: it is kept back and never offered for approval."""


def banked_poem(job):
    """The bank's shayari for this reel, unless the owner asked for a new version."""
    if job.get('brief') or int(job.get('attempt', 1)) > 1 or not job.get('id'):
        return None
    try:
        poem = worker_api.memory_get(f'pack:{job["id"]}')
        if poem and pick_mode(job['id']) in ('famous', 'credited_reference') and not (poem.get('from') or poem.get('poet')):
            log('Bank shayari was self-written (before the reference-only rule): choosing a reference one instead')
            return None
        return poem if poem and poem.get('lines') else None
    except Exception as error:
        log(f'Bank unavailable: {error}')
        return None


def reference_reels(only=None, limit=25):
    """Video reels of the owner's readable reference profiles: dicts with profile, url, caption, permalink."""
    names = list(only or SHAYARI.get('reference_profiles') or [])
    try:
        for item in worker_api.memory_get('references') or []:
            match = re.search(r'instagram\.com/([A-Za-z0-9_.]+)/?(?:$|\?)', item.get('url', ''))
            if match and match.group(1) not in ('reel', 'reels', 'p', 'stories') and match.group(1) not in names:
                names.append(match.group(1))
    except Exception as error:
        log(f'references unavailable: {error}')
    if only:
        names = list(only)
    worker_api.load_instagram()
    user, token = os.environ.get('IG_USER_ID'), os.environ.get('IG_ACCESS_TOKEN')
    if not (names and user and token):
        return []
    day = int(time.strftime('%j'))
    names = names[day % len(names):] + names[:day % len(names)]  # a different profile first each day
    found = []
    for name in names:
        fields = f'business_discovery.username({name}){{media.limit({limit}){{media_type,media_url,caption,permalink}}}}'
        try:
            with urlopen(f'https://graph.facebook.com/v21.0/{user}?fields={quote(fields)}&access_token={token}',
                         timeout=30) as response:
                media_list = json.load(response)['business_discovery']['media']['data']
        except Exception:
            continue  # unreadable profiles are skipped without fuss (owner, 2026-12-20)
        for item in media_list:
            if item.get('media_type') == 'VIDEO' and item.get('media_url'):
                found.append({'profile': name, 'url': item['media_url'], 'caption': item.get('caption') or '',
                              'permalink': item.get('permalink') or item['media_url'][:120]})
        if len(found) >= 12:
            break
    return found


ICON_CHOICES = ('diya (an oil lamp, only when the line means a lamp), chai, moon, rain, heart, broken_heart, tear, '
                'handkerchief, rose, clock, book, letter, bird, sun, waves, stars, eye, road, leaf, house, candle, none')


SPEAKERS = []  # who says each line Gemini heard last: 'main' or 'friend'


def _heard_text(wav):
    """Plain words heard in `wav` for the clarity check: a short Gemini answer (no JSON to break), retried once
    after a minute when the free quota says wait; Whisper when Gemini cannot. Returns (text, judge)."""
    import base64
    key = os.environ.get('GEMINI_API_KEY', '').strip()
    if key:
        media.run('-i', Path(wav).resolve(), '-ac', 1, '-ar', 16000, '-c:a', 'libmp3lame', '-b:a', '48k', 'check.mp3', cwd=OUT)
        audio = base64.b64encode((OUT / 'check.mp3').read_bytes()).decode()
        ask = ('Write down every Hindi/Urdu word you clearly hear in this audio, in Devanagari, as plain text. '
               'Do not guess or correct words you cannot hear clearly; leave them out.')
        for wait in (0, 65):
            time.sleep(wait)
            for model in ('gemini-flash-lite-latest', 'gemini-flash-latest'):
                try:
                    body = json.dumps({'contents': [{'parts': [{'inline_data': {'mime_type': 'audio/mp3', 'data': audio}},
                                                               {'text': ask}]}],
                                       'generationConfig': {'temperature': 0}}).encode()
                    request = Request(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
                                      data=body, headers={'Content-Type': 'application/json', 'x-goog-api-key': key})
                    with urlopen(request, timeout=300) as response:
                        text = json.load(response)['candidates'][0]['content']['parts'][0]['text']
                    if media_devanagari(text):
                        return text, model
                except Exception as error:
                    log(f'Clarity listening ({model}) failed: {str(error)[:120]}')
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel('medium', device='cpu', compute_type='int8')
        parts, _ = model.transcribe(str(wav), language='hi', beam_size=5, vad_filter=True)
        return ' '.join(x.text for x in parts), 'whisper'
    except Exception as error:
        log(f'Whisper clarity check failed: {str(error)[:120]}')
    return '', ''


def _gemini_lines(wav):
    """Gemini listens to the recitation and writes down every word exactly, line by line with times, plus a
    picture for each line chosen by what the line MEANS (in "रुमाल दिया" दिया means gave, not a lamp)."""
    import base64
    key = os.environ.get('GEMINI_API_KEY', '').strip()
    if not key:
        return [], None, ''
    media.run('-i', Path(wav).resolve(), '-ac', 1, '-ar', 16000, '-c:a', 'libmp3lame', '-b:a', '48k', 'listen.mp3', cwd=OUT)
    audio = base64.b64encode((OUT / 'listen.mp3').read_bytes()).decode()
    ask = ('Listen to this Hindi/Urdu recitation. Write down EVERY word exactly as spoken, in Devanagari, nothing '
           'added, nothing left out, nothing corrected, no English letters. Split it into short lines of 2 to 8 words '
           'at the natural pauses, in order. For each line give its start and end time in seconds from the start of '
           f'the audio, and one picture that fits what the line MEANS, from: {ICON_CHOICES}. '
           'If a second person (a friend) also speaks, mark who says each line: "main" for the one who speaks most, '
           '"friend" for the other; keep the friend\'s short words too, as their own lines. '
           'Return JSON {"lines": [{"text": "...", "start": 0.0, "end": 0.0, "icon": "...", "speaker": "main"}], '
           '"mood": one of sad, romantic, hopeful, spiritual}')
    for model in ('gemini-flash-latest', 'gemini-pro-latest', 'gemini-flash-lite-latest'):
        try:
            body = json.dumps({'contents': [{'parts': [{'inline_data': {'mime_type': 'audio/mp3', 'data': audio}},
                                                       {'text': ask}]}],
                               'generationConfig': {'response_mime_type': 'application/json', 'temperature': 0}}).encode()
            request = Request(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
                              data=body, headers={'Content-Type': 'application/json', 'x-goog-api-key': key})
            with urlopen(request, timeout=300) as response:
                text = json.load(response)['candidates'][0]['content']['parts'][0]['text']
            answer = json.loads(text)
            rows = [r for r in answer.get('lines', []) if media_devanagari(r.get('text'))
                    and not re.search('[A-Za-z]', r.get('text', ''))]
            said, last = [], 0.0
            for r in rows:
                start = max(float(r.get('start') or last), last)  # the lite model sometimes leaves times out
                end = max(start + 0.6, float(r.get('end') or start + 1.5))
                said.append((r['text'].strip(), start, end - start))
                last = end
            if len(said) >= 2:
                SPEAKERS[:] = ['friend' if str(r.get('speaker', '')).lower() == 'friend' else 'main' for r in rows]
                log(f'Gemini ({model}) heard {len(said)} lines, {SPEAKERS.count("friend")} by a friend')
                return said, [r.get('icon') for r in rows], answer.get('mood', '')
        except Exception as error:
            log(f'Gemini listening ({model}) failed: {str(error)[:150]}')
    return [], None, ''


def _lines_from_speech(wav, caption):
    """The words said in `wav`, as on-screen lines with (start, seconds); spelled as in the caption when it has them."""
    import difflib
    from core import owner_voice
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        import subprocess
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', 'faster-whisper'], check=True)
        from faster_whisper import WhisperModel
    model = WhisperModel('medium', device='cpu', compute_type='int8')
    raw = __import__('subprocess').run(['ffmpeg', '-v', 'error', '-i', str(wav), '-ac', '1', '-ar', '16000', '-f',
                                        'f32le', '-'], capture_output=True, check=True).stdout
    segments, _ = model.transcribe(np.frombuffer(raw, np.float32).copy(), language='hi', beam_size=5,
                                   vad_filter=True, word_timestamps=True)
    words = [w for s in segments for w in (s.words or []) if w.word.strip()]
    # Lines: break at pauses of 0.45 s or more, and keep each line between 3 and 9 words.
    lines, current = [], []
    for n, word in enumerate(words):
        current.append(word)
        pause = words[n + 1].start - word.end if n + 1 < len(words) else 9
        if (pause >= 0.45 and len(current) >= 3) or len(current) >= 9:
            lines.append(current)
            current = []
    if current:
        if lines and len(current) < 3:
            lines[-1] += current
        else:
            lines.append(current)
    written = [l.strip() for l in re.split(r'[\n।|]+', caption or '') if media_devanagari(l) and 2 <= len(l.split()) <= 12]
    result = []
    for group in lines:
        heard = ' '.join(w.word.strip() for w in group)
        best = max(written, key=lambda l: difflib.SequenceMatcher(None, owner_voice._skeleton(l),
                                                                 owner_voice._skeleton(heard)).ratio(), default='')
        if best and difflib.SequenceMatcher(None, owner_voice._skeleton(best), owner_voice._skeleton(heard)).ratio() >= 0.55:
            heard = best  # the poet's own spelling
        result.append((re.sub(r'[#@]\S+', '', heard).strip(), group[0].start, group[-1].end - group[0].start))
    return [r for r in result if media_devanagari(r[0])]


def reel_from_reference(job):
    """Owner's way (2026-12-20): a reference reel's own recitation, its voice swapped for his (version C), the
    music and noise filtered out, the words written on screen with matching living pictures, soft music under it."""
    import subprocess
    from core import owner_voice, rvc, sound
    OUT.mkdir(exist_ok=True)
    used = set(used_lines())
    if job.get('reference'):  # one exact reel the owner chose (its link and the profile that posted it)
        code = re.search(r'/(?:reel|reels|p)/([\w-]+)', job['reference']).group(1)
        choices = [r for r in reference_reels([job['profile']], limit=60) if code in r['permalink']]
        if not choices:
            raise Held(f'@{job["profile"]} ki ye reel cloud se nahi khul rahi (gaane wali reels Instagram nahi deta)')
    else:
        choices = [r for r in ([{'profile': job.get('profile', ''), 'url': job['url'], 'caption': job.get('caption', ''),
                                 'permalink': job['url'][:120]}] if job.get('url') else reference_reels())
                   if f'reel: {r["permalink"]}'[:120] not in used]
    if not choices:
        raise Held('reference profiles se koi nayi reel nahi mili')
    pick = choices[0]
    log(f'Reference reel from @{pick["profile"]}: {pick["permalink"]}')
    with urlopen(Request(pick['url'], headers={'User-Agent': 'Mozilla/5.0'}), timeout=120) as response:
        (OUT / 'src.mp4').write_bytes(response.read())
    media.run('-i', 'src.mp4', '-vn', '-ac', 2, '-ar', 44100, '-t', 170, 'src.wav', cwd=OUT)
    owner_voice.setup(log)
    python = str(owner_voice._python())
    subprocess.run([python, '-m', 'pip', 'install', '--quiet', 'demucs'], check=True)
    subprocess.run([python, '-m', 'demucs', '--two-stems=vocals', '-n', 'htdemucs_ft', '-o', str(OUT / 'sep'),
                    str(OUT / 'src.wav')], check=True)
    source = OUT / 'poem_vocals.wav'  # only the voice: music, crowd and hiss filtered out
    media.run('-i', OUT / 'sep' / 'htdemucs_ft' / 'src' / 'vocals.wav', '-ac', 1, '-ar', 24000,
              '-af', 'highpass=f=80,afftdn=nf=-30,agate=threshold=0.02:ratio=3', source)
    said, icons, heard_mood = _gemini_lines(source)
    speakers = list(SPEAKERS)
    if not said:  # Whisper garbles fast two-person Hindi (test 6, 2026-12-21): without Gemini, wait for its quota
        raise Held('Gemini ne reel nahi suni (free limit khatam); reference shayari wali reel banegi')
    if len(said) < 2:
        raise Held('reference reel mein shayari ke shabd saaf nahi sune gaye')
    # A lighter index keeps the speaker's own articulation: with a small training set a strong index garbles
    # fast, expressive speech (test 5, 2026-12-21: 'आप आप आप' in the gaps).
    own = rvc.convert(source, OUT / 'rvc.wav', OUT, log=log, index_rate=0.45)
    if not own:
        raise Held('aapki awaaz ka model (version C) nahi mila')
    first, last = said[0][1], said[-1][1] + said[-1][2]
    lead = 1.0  # a moment of paper before the first word
    cut = max(0.0, first - 0.15)
    media.run('-ss', f'{cut:.2f}', '-to', f'{last + 0.4:.2f}', '-i', Path(own).resolve(),
              '-ac', 1, '-ar', media.RATE, '-c:a', 'pcm_s16le', 'voice_c.wav', cwd=OUT)
    voice = media.read_wav(OUT / 'voice_c.wav')
    friend_spans = [(s - cut, s - cut + d) for (_, s, d), who in zip(said, speakers) if who == 'friend']
    # The check by ear: Gemini listens to HIS converted voice; if it cannot hear the same words clearly
    # (garbled, lisping, a song the model could not convert), the reel is held, never sent.
    import difflib
    from core import owner_voice as _ov
    again, judge = _heard_text(OUT / 'voice_c.wav')
    match = difflib.SequenceMatcher(None, _ov._skeleton(again),
                                    _ov._skeleton(' '.join(x[0] for x in said))).ratio() if again else 0.0
    need = 0.6 if judge == 'whisper' else 0.75  # Whisper misspells Hindi even when the voice is clear
    log(f'Clarity check of his voice ({judge or "nobody could listen"}): {match:.2f}, needs {need}')
    if not judge:
        raise Held('awaaz ki jaanch nahi ho paayi (Gemini ki free limit khatam); baad mein dobara banega')
    if match < need:
        # Plan B: the very words Gemini heard, said again in his voice (B read, C model), each line placed at the
        # moment the original said it, so the pictures and timing still follow the reference.
        log('Converted voice unclear: saying the heard words again in his voice, line by line at the original times')
        spoken = owner_voice.speak_lines([x[0] for x in said], OUT, pace=0.35, emotion=0.6, speed=0.9, log=log)
        if not spoken:
            raise Held(f'aapki awaaz mein shabd saaf nahi sune gaye ({match:.2f})')
        voice = np.zeros_like(voice)
        for (text, start, seconds), audio in zip(said, spoken):
            at = int((start - cut) * media.RATE)
            room = int((seconds + 0.35) * media.RATE)
            if len(audio) > room * 1.05:  # too long for its slot: speed it up, never past 1.35x
                media.write_wav(audio, OUT / 'line.wav')
                rate = min(1.35, len(audio) / room)
                media.run('-i', 'line.wav', '-filter:a', f'atempo={rate:.3f}', 'line_fast.wav', cwd=OUT)
                audio = media.read_wav(OUT / 'line_fast.wav')
            end = min(len(voice), at + len(audio))
            if at < len(voice):
                voice[at:end] += audio[:end - at]
        try:
            from core import rvc as _rvc
            media.write_wav(voice, OUT / 'respoken_b.wav')
            own = _rvc.convert(OUT / 'respoken_b.wav', OUT / 'respoken_c.wav', OUT, log=log)
            if own:
                media.run('-i', Path(own).resolve(), '-ac', 1, '-ar', media.RATE, '-c:a', 'pcm_s16le',
                          '-t', f'{len(voice) / media.RATE:.3f}', 'respoken_c_rate.wav', cwd=OUT)
                deeper = media.read_wav(OUT / 'respoken_c_rate.wav')
                voice = np.pad(deeper, (0, max(0, len(voice) - len(deeper))))[:len(voice)]
        except Exception as error:
            log(f'own voice model skipped on the re-spoken words: {str(error)[:150]}')
        media.write_wav(voice, OUT / 'voice_c.wav')
        again, judge = _heard_text(OUT / 'voice_c.wav')
        match = difflib.SequenceMatcher(None, _ov._skeleton(again),
                                        _ov._skeleton(' '.join(x[0] for x in said))).ratio() if again else 0.0
        log(f'Clarity check of the re-spoken voice ({judge or "nobody"}): {match:.2f}')
        if match < (0.6 if judge == 'whisper' else 0.7):
            raise Held(f'aapki awaaz mein shabd saaf nahi sune gaye ({match:.2f})')
    try:
        voice = owner_voice.polish(voice, OUT)
    except Exception as error:
        log(f'voice polish skipped: {str(error)[:120]}')
    if friend_spans:  # the friend keeps his own voice: only the owner's lines are in the owner's voice
        media.run('-ss', f'{cut:.2f}', '-to', f'{last + 0.4:.2f}', '-i', source.resolve(), '-ac', 1, '-ar', media.RATE,
                  '-c:a', 'pcm_s16le', 'voice_friend.wav', cwd=OUT)
        theirs = media.read_wav(OUT / 'voice_friend.wav')
        theirs = theirs / max(1e-6, np.abs(theirs).max()) * np.abs(voice).max() * 0.9
        for a, b in friend_spans:
            i, j = max(0, int((a - 0.08) * media.RATE)), min(len(voice), len(theirs), int((b + 0.12) * media.RATE))
            voice[i:j] = theirs[i:j]
        log(f'Friend keeps his own voice in {len(friend_spans)} lines')
    voice = np.concatenate([np.zeros(int(media.RATE * lead), np.float32), voice,
                            np.zeros(int(media.RATE * 1.8), np.float32)])
    shift = lead - max(0.0, first - 0.15)
    lines = [text for text, _, _ in said]
    timings = [(start + shift, seconds) for _, start, seconds in said]
    total = len(voice) / media.RATE
    mood = heard_mood or next((m for m, words in {'romantic': ['इश्क', 'मोहब्बत', 'प्यार', 'चाहत'], 'spiritual': ['रब', 'ख़ुदा', 'भगवान', 'महादेव']}.items()
                 if any(w in ' '.join(lines) for w in words)), 'sad')
    music = sound.duck(sound.cinematic(total, mood, seed=int(time.strftime('%j'))), voice, depth=0.65)[:len(voice)]
    music = np.pad(music, (0, len(voice) - len(music)))
    media.write_wav(voice * 0.95 + music, OUT / 'mix.wav')
    from core import doodle
    hop = media.RATE // 25  # loudness per video frame, for the cartoon friends' mouths
    frames = np.abs(voice[:len(voice) // hop * hop]).reshape(-1, hop).mean(1)
    loudness = np.clip(frames / max(1e-6, np.percentile(frames, 95)), 0, 1)
    doodle.render(lines, timings, total, OUT / 'mix.wav', OUT / 'reel.mp4', OUT / 'doodle', mood=mood, icons=icons,
                  speakers=speakers if len(speakers) == len(lines) else None, loudness=loudness,
                  handle='@' + SETTINGS['instagram']['handle'], seed=int(time.strftime('%j')), log=log)
    remember_used(f'reel: {pick["permalink"]}')
    try:
        extra = ai.ask('Write for an Instagram shayari reel with these lines:\n' + '\n'.join(lines)
                       + '\nReturn JSON {"title": two or three Hinglish words, "caption": one short Hinglish line, '
                         '"hashtags": 5 specific hashtags}', 'You run a Hindi shayari Instagram page.', json_mode=True)
    except Exception as error:
        log(f'caption AI unavailable: {str(error)[:80]}')
        extra = {}
    poem = {'title': extra.get('title') or ' '.join(lines[0].split()[:3]), 'caption': extra.get('caption', ''),
            'hashtags': extra.get('hashtags') or ['shayari', 'hindishayari', 'urdupoetry', 'shayarilover', 'hindipoetry'],
            'poet': f'@{pick["profile"]}' if pick.get('profile') else '', 'mood': mood}
    return _finish(poem, lines, total, True, False, False, job)


def reel(job):
    if (job.get('look_style') or SHAYARI.get('look')) == 'doodle' and not job.get('lines') \
            and (SHAYARI.get('source') == 'reference_reel' or job.get('reference')):
        try:
            return reel_from_reference(job)
        except Exception as error:
            if job.get('reference'):  # the owner asked for that exact reel: say why, never swap in another poem
                raise
            log(f'reference reel failed, using a reference shayari instead: {str(error)[:200]}')
    topic = job.get('topic') or 'adhoori mohabbat'
    if job.get('lines'):  # given lines (tests, or a poem the owner sent): no writing step, no AI quota needed
        poem = {'title': job.get('title') or topic, 'lines': job['lines'], 'poet': job.get('poet', ''),
                'mood': job.get('mood', 'sad'), 'visual': job.get('visual', ''), 'caption': '', 'hashtags': []}
    else:
        poem = banked_poem(job)
        if poem:
            log('Shayari from the bank: no AI writing needed today')
        else:
            poem = write_shayari(topic, ' '.join(filter(None, [job.get('brief', ''), worker_api.guidance()])),
                                 job.get('id', ''))
    if public_domain_poet(poem.get('poet')):
        poem['poet'] = public_domain_poet(poem['poet'])
    elif pick_mode(job.get('id', '')) in ('famous', 'credited_reference') and poem.get('poet') and not job.get('lines'):
        poem['poet'] = str(poem['poet']).strip()  # famous lines: always credit the poet
    else:
        poem['poet'] = ''  # original: no credit line
    lines = poem['lines']
    if isinstance(lines, str):  # some models answer with one block of text instead of a list
        lines = [line.strip() for line in re.split(r'[\n।|]+', lines) if line.strip()]
    lines = [str(line).strip() for line in lines if str(line).strip()]
    poem['lines'] = lines
    if pick_mode(job.get('id', '')) == 'credited_reference' and int(poem.get('from') or 0) > 0:
        owners = list(REFERENCE_OWNER.values())
        profile = owners[int(poem['from']) - 1] if int(poem['from']) <= len(owners) else ''
        poem['poet'] = ' '.join(filter(None, [poem.get('poet', ''), f'(@{profile})' if profile else ''])) or poem.get('poet', '')
    log(f'Shayari: {poem["title"]}')
    OUT.mkdir(exist_ok=True)
    background = OUT / 'bg.jpg'
    # The owner appears as his own illustrated avatar inside the poem's scene, never as a plain snapshot.
    from core import avatar, lipsync
    doodled = (job.get('look_style') or SHAYARI.get('look')) == 'doodle'  # hand-written text and doodles, no person
    stage = not doodled and (job.get('look_style') or SHAYARI.get('look')) == 'stage' and lipsync.MASTER.exists() \
        and not job.get('scene_look')
    owner_face = stage
    if doodled:
        pass
    elif not stage:
        try:
            owner_face = avatar.scene(poem['visual'], poem.get('mood', 'sad'), background, OUT, log=log)
        except Exception as error:
            log(f'avatar scene failed: {str(error)[:160]}')
            owner_face = False
    if not owner_face and not doodled:
        media.image(poem['visual'] + ' Show the place only: no people, no person, no face.', background, vertical=True,
                    style='cinematic, moody, soft bokeh, rain or dusk light, film grain, dark tones')
    # Voice each line separately so every word gets a known on-screen time.
    speech, timings, cursor = [], [], 1.2
    gap = np.zeros(int(media.RATE * 0.9), np.float32)
    speech.append(np.zeros(int(media.RATE * cursor), np.float32))
    speed = SHAYARI.get('speed', 0.82)
    spoken = list(lines)
    if SHAYARI.get('repeat_first_line', True) and len(lines) >= 4:
        spoken = [lines[0]] + lines  # mushaira andaaz: the opening line is said twice
    from core import owner_voice
    mode = job.get('voice_mode') or SHAYARI.get('voice_mode', 'clone')
    # Shayari delivery: more feeling (emotion) and a slower, weightier pace (lower pace value).
    emotion, pace = SHAYARI.get('emotion', 0.7), SHAYARI.get('pace', 0.3)
    cloned = owner_voice.speak_lines(spoken, OUT, pace=pace, emotion=emotion, speed=speed, mode=mode, log=log)
    if cloned is None and mode != 'clone':
        cloned = owner_voice.speak_lines(spoken, OUT, pace=pace, emotion=emotion, mode='clone', log=log)
    owner_voice_used = cloned is not None
    for n, line in enumerate(spoken):
        audio = cloned[n] if cloned else media.speak(line, speed=speed)
        seconds = len(audio) / media.RATE
        pause = gap if n != len(spoken) - 2 else np.zeros(int(media.RATE * 1.6), np.float32)  # hold before the last line
        if n == 0 and len(spoken) > len(lines):
            cursor += seconds + len(pause) / media.RATE  # the first saying is heard over an empty screen
            speech += [audio, pause]
            continue
        timings.append((cursor, seconds))
        speech += [audio, pause]
        cursor += seconds + len(pause) / media.RATE
    voice = np.concatenate(speech + [np.zeros(int(media.RATE * 1.5), np.float32)])
    if owner_voice_used and SHAYARI.get('own_model', True):
        # Version C: the cloned speech is passed through his own trained voice model (owner's pick, 2026-12-20:
        # B alone sounds too thin). Same length out, so every line keeps its on-screen time.
        try:
            from core import rvc
            media.write_wav(voice, OUT / 'voice_b.wav')
            own = rvc.convert(OUT / 'voice_b.wav', OUT / 'voice_c.wav', OUT, log=log)
            if own:
                media.run('-i', Path(own).resolve(), '-ac', 1, '-ar', media.RATE, '-c:a', 'pcm_s16le', '-t', f'{len(voice) / media.RATE:.3f}',
                          'voice_c_rate.wav', cwd=OUT)
                deeper = media.read_wav(OUT / 'voice_c_rate.wav')
                voice = np.pad(deeper, (0, max(0, len(voice) - len(deeper))))[:len(voice)]
                log('Voice: his own trained model (version C)')
        except Exception as error:
            log(f'own voice model skipped: {str(error)[:160]}')
    if owner_voice_used:
        try:
            voice = owner_voice.polish(voice, OUT)
        except Exception as error:
            log(f'voice polish skipped: {str(error)[:120]}')
    total = len(voice) / media.RATE
    # Soft music that dips under every spoken line and rises again in the pauses (voice ducking).
    from core import sound
    music = sound.duck(sound.cinematic(total, poem.get('mood', 'sad'), seed=int(time.strftime('%j'))), voice, depth=0.65)[:len(voice)]
    music = np.pad(music, (0, len(voice) - len(music)))  # the pad can come out one sample short
    mix = voice * 0.95 + music
    media.write_wav(mix, OUT / 'mix.wav')
    if doodled:
        from core import doodle
        doodle.render(lines, timings, total, OUT / 'mix.wav', OUT / 'reel.mp4', OUT / 'doodle', icons=poem.get('icons'),
                      mood=poem.get('mood', 'sad'), title=poem.get('title', '') if len(poem.get('title', '')) <= 14 else '',
                      handle='@' + SETTINGS['instagram']['handle'], seed=int(time.strftime('%j')), log=log)
    else:
        _compose(lines, timings, total, background, stage, owner_face, poem, job, voice)
    return _finish(poem, lines, total, owner_voice_used, owner_face, stage, job)


def _compose(lines, timings, total, background, stage, owner_face, poem, job, voice):
    """The stage or scene reel: moving background plus word-by-word text, into OUT/reel.mp4."""
    from core import lipsync
    global picture, synced_note
    font = media._local(OUT, media.FONT)
    # A living background: depth parallax and weather; a still picture with a camera move if that fails.
    source = ['-loop', 1, '-i', background.resolve()]
    filters = ['scale=1350:2400:force_original_aspect_ratio=increase,crop=1350:2400',
               # Gentle moves only (push in, dolly in, crane up), so the owner's face stays in the frame.
               media.camera(round(total * media.FPS), '1080x1920', int(time.strftime('%j')), moves=[0, 5, 6])]
    moving, synced_note = None, ''
    if stage:  # the fixed stage avatar speaks the poem (lip-synced); every reel looks the same, only the poem changes
        try:
            picture, base = lipsync.look(job.get('look') or time.strftime('%j'), poem.get('mood', 'sad'),
                                         SHAYARI.get('motion', 'still'), log=log)
            media.write_wav(voice, OUT / 'voice_only.wav')
            log(f'Stage look: {picture.name}')
            moving, synced, speaking = lipsync.stage_video(voice, OUT / 'bg.mp4', OUT, log=log, master=picture,
                                                           base=base)
            synced_note = f'Lip-sync: {synced}/{speaking} hisse'
            log(synced_note)
        except Exception as error:
            log(f'stage video failed: {str(error)[:160]}')
            source = ['-loop', 1, '-i', lipsync.MASTER.resolve()]
            filters = ['crop=iw:ih*0.95:0:0,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920']
    elif owner_face:  # first choice: a real moving clip of his avatar (free HF GPU, a few a day)
        try:
            from core import animate
            raw = animate.clip(background, poem.get('action') or 'slowly looks up and breathes', OUT / 'raw.mp4', log=log)
            moving = raw and animate.cover(raw, total + 0.5, OUT / 'bg.mp4')
        except Exception as error:
            log(f'moving clip failed: {str(error)[:160]}')
    if not moving:  # second choice: depth parallax with weather, always free
        try:
            from core import motion
            moving = motion.living(background, total + 0.5, OUT / 'bg.mp4', mood=poem.get('mood', 'sad'), log=log)
        except Exception as error:
            log(f'living background failed, still picture used: {str(error)[:160]}')
    if moving:
        source, filters = ['-i', Path(moving).resolve()], []
    if stage:  # sharp upscale of the stage, and a soft dark band under the poem so the words read clearly
        frames = round((total + 0.5) * 25)  # a very slow push-in (100% to 106%), like a camera operator at a show
        filters += ['scale=1080:1920:flags=lanczos',
                    f"zoompan=z='1+0.06*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/3-(ih/zoom/3)':d=1:s=1080x1920:fps=25",
                    'drawbox=x=0:y=ih*0.62:w=iw:h=ih*0.38:color=black@0.28:t=fill']
    filters += ['eq=contrast=1.06:saturation=0.9:brightness=-0.05', 'vignette=PI/4.2']
    rows = len(lines)
    # One size for every line, the largest at which the longest line still fits inside the frame.
    size = min(media.fit_text(line, OUT / font, 1080 * 0.84, 66, 30, max_lines=1)[1] for line in lines)
    for row, (line, (start, seconds)) in enumerate(zip(lines, timings)):
        words = line.split()
        top, span = (0.64, 0.22) if stage else (0.56, 0.28)
        # Stage: one line at a time, in one place, only while it is being said. Otherwise lines stack up.
        y = 'h*0.70' if stage else f'h*{top + row * (span / max(1, rows - 1)):.3f}'
        # Each word fades in at its turn; earlier words stay; the line dims once the next begins.
        built = ''
        end = timings[row + 1][0] if row + 1 < rows else total
        for index, word in enumerate(words):
            built = f'{built} {word}'.strip()
            at = start + seconds * index / len(words)
            until = start + seconds * (index + 1) / len(words) if index + 1 < len(words) else end
            name = f'w{row}_{index}.txt'
            (OUT / name).write_text(built, encoding='utf-8')
            color = '0xFFD23F' if index == len(words) - 1 else 'white'
            filters.append(f"drawtext=fontfile={font}:textfile={name}:expansion=none:fontcolor={color}:fontsize={size}:"
                           f"x=(w-tw)/2:y={y}:borderw=3:bordercolor=black@0.7:enable='between(t,{at:.2f},{until:.2f})'")
        if stage:
            continue
        # After the line is complete it stays on screen in a softer colour.
        (OUT / f'l{row}.txt').write_text(line, encoding='utf-8')
        filters.append(f"drawtext=fontfile={font}:textfile=l{row}.txt:expansion=none:fontcolor=white@0.8:fontsize={size}:"
                       f"x=(w-tw)/2:y={y}:borderw=3:bordercolor=black@0.7:enable='gte(t,{end:.2f})'")
    (OUT / 'handle.txt').write_text('@' + SETTINGS['instagram']['handle'], encoding='utf-8')
    latin = media._local(OUT, media.FONT_LATIN)
    filters.append(f'drawtext=fontfile={latin}:textfile=handle.txt:expansion=none:fontcolor=white@0.7:fontsize=34:'
                   f'x=(w-tw)/2:y=h*{0.925 if stage else 0.9}')
    filters.append('fade=in:0:20')
    media.run(*source, '-i', 'mix.wav', '-vf', ','.join(filters),
              '-t', f'{total:.2f}', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', 23, '-pix_fmt', 'yuv420p',
              '-c:a', 'aac', '-b:a', '160k', '-ar', '48000', '-af', 'loudnorm=I=-14:TP=-1.5',
              '-movflags', '+faststart', '-shortest', 'reel.mp4', cwd=OUT)


picture, synced_note = None, ''


def _finish(poem, lines, total, owner_voice_used, owner_face, stage, job):
    """Caption, meta, the stage quality check and the Telegram preview of OUT/reel.mp4."""
    global synced_note
    if not stage:
        synced_note = ''
    credit = f'\n— {poem["poet"]}' if poem.get('poet') else ''
    disclosure = '\n\n🎨 Visual: AI se bana mera avatar' if owner_face else ''
    caption = with_hashtags(f'{poem.get("caption", "")}\n\n' + '\n'.join(lines) + f'{credit}{disclosure}',
                            poem.get('hashtags', []))
    try:
        remember_used(lines[0])
    except Exception as error:
        log(f'post memory skipped: {error}')
    meta = {'type': 'reel', 'title': poem['title'], 'caption': caption[:2200], 'seconds': round(total, 1),
            'lines': lines, 'owner_voice': owner_voice_used, 'owner_face': owner_face}
    if stage:  # the automatic check: nothing reaches the owner unless face, lips, rest, motion and mood all pass
        from core import quality
        try:
            verdict = quality.check(OUT / 'reel.mp4', picture, OUT / 'voice_only.wav', log=log,
                                    mood=poem.get('mood', 'sad'))
        except Exception as error:
            verdict = {'passed': False, 'problems': [f'jaanch nahi ho paayi: {str(error)[:120]}'], 'scores': {}}
        meta['quality'] = verdict
        (OUT / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
        if not verdict['passed']:
            raise Held('; '.join(verdict['problems']))
        synced_note += '\n✅ Jaanch paas: ' + ', '.join(f'{k} {v}' for k, v in verdict['scores'].items())
    if 'test' in str(job.get('id', '')):  # tests reach the owner only after Claude has watched and heard them
        log('Test reel: no Telegram preview (checked by hand first)')
        return meta
    lock = '' if owner_voice_used else ('🔒 TEST ONLY: ye aawaz aapki nahi hai, isliye ye reel kabhi post nahi hogi.\n\n')
    try:
        telegram.video(OUT / 'reel.mp4', f'{lock}🎙️ Shayari reel preview: {poem["title"]}\n{synced_note}\n\n'
                       + '\n'.join(lines))
    except Exception as error:
        log(f'Telegram preview failed: {error}')
    return meta


def recite(job):
    """Only the given lines, in the owner's cloned voice, as an MP3 for him (never posted)."""
    from core import owner_voice
    OUT.mkdir(exist_ok=True)
    lines = [line.strip() for line in job.get('lines', []) if line.strip()]
    emotion, pace = SHAYARI.get('emotion', 0.7), SHAYARI.get('pace', 0.3)
    cloned = owner_voice.speak_lines(lines, OUT, pace=pace, emotion=emotion, speed=SHAYARI.get('speed', 0.82),
                                     mode='clone', log=log)
    if not cloned:
        raise RuntimeError('the owner voice could not be made')
    parts = [np.zeros(int(media.RATE * 0.6), np.float32)]
    for n, audio in enumerate(cloned):
        parts += [audio, np.zeros(int(media.RATE * (1.6 if n == len(cloned) - 2 else 0.9)), np.float32)]
    media.write_wav(np.concatenate(parts), OUT / 'recite.wav')
    media.run('-i', 'recite.wav', '-af', 'loudnorm=I=-16:TP=-1.5', '-c:a', 'libmp3lame', '-b:a', '192k',
              'recite.mp3', cwd=OUT)
    telegram.audio(OUT / 'recite.mp3', 'Aapki awaaz mein shayari')
    (OUT / 'meta.json').write_text(json.dumps({'type': 'recite', 'lines': lines}, ensure_ascii=False), encoding='utf-8')
    log(f'Recited {len(lines)} lines')


def revoice(job):
    """Swap the reciter's voice in a reel for the owner's: same words, same pauses, same timing (for him only).

    job: url (the reel's video file), parts [[start, end], ...] in seconds: the poem only, from the first start to
    the last end, converted in ONE piece so nothing is cut, sped up or levelled line by line. Two engines are tried
    (Seed-VC and Chatterbox VC) and both are sent, so the owner can pick the one that sounds like him.
    """
    import subprocess
    from urllib.request import Request, urlopen
    from core import owner_voice, seedvc
    OUT.mkdir(exist_ok=True)
    with urlopen(Request(job['url'], headers={'User-Agent': 'Mozilla/5.0'}), timeout=120) as response:
        (OUT / 'src.mp4').write_bytes(response.read())
    media.run('-i', 'src.mp4', '-vn', '-ac', 2, '-ar', 44100, 'src.wav', cwd=OUT)
    owner_voice.setup(log)  # its own Python has torch and torchaudio, which the voice separator needs too
    python = str(owner_voice._python())
    subprocess.run([python, '-m', 'pip', 'install', '--quiet', 'demucs'], check=True)
    subprocess.run([python, '-m', 'demucs', '--two-stems=vocals', '-n', 'htdemucs_ft', '-o', str(OUT / 'sep'),
                    str(OUT / 'src.wav')], check=True)
    vocals = OUT / 'sep' / 'htdemucs_ft' / 'src' / 'vocals.wav'
    first, last = job['parts'][0][0], job['parts'][-1][1]
    source = OUT / 'poem_vocals.wav'
    media.run('-ss', first, '-to', last, '-i', vocals, '-ac', 1, '-ar', 24000,
              '-af', 'highpass=f=80,afftdn=nf=-30,agate=threshold=0.02:ratio=3', source)
    folder = OUT / 'voice_ref'
    short = owner_voice.reference(folder, log)
    long = owner_voice.reference(folder, log, seconds=25.0, name='reference25.wav')
    if short is None:
        raise RuntimeError('no voice notes from the owner')
    results = []
    from core import rvc
    own = rvc.convert(source, OUT / 'rvc.wav', OUT, log=log)  # his own trained voice model, when it exists
    if own:
        results.append(('C', own))
    if job.get('engines', SHAYARI.get('revoice_engines', ['chatterbox'])).count('seedvc'):
        try:  # optional; the owner picked Chatterbox (version B) on 2026-12-20 as sounding most like him
            results.append(('A', seedvc.convert(source, long, OUT / 'seedvc', log=log)))
        except Exception as error:
            log(f'Seed-VC failed: {str(error)[:200]}')
    try:
        owner_voice._run({'mode': 'convert', 'ref': str(short), 'sources': [str(source)]}, OUT, 0, log)
        results.append(('B', OUT / 'cloned' / 'line_00.wav'))  # raw model output: no edge trimming, tails intact
    except Exception as error:
        log(f'Chatterbox VC failed: {str(error)[:200]}')
    if not results:
        raise RuntimeError('no voice conversion worked')
    for label, wav in results:
        name = f'revoice_{label.lower()}.mp3'
        # dynaudnorm lifts any stretch the separator left quiet, so the voice never dips mid-poem
        media.run('-i', Path(wav).resolve(), '-af', f'dynaudnorm=f=300:g=15:p=0.9:m=8,{owner_voice.POLISH},'
                  'loudnorm=I=-16:TP=-1.5', '-ac', 1, '-c:a', 'libmp3lame', '-b:a', '192k', name,
                  cwd=OUT)
        telegram.audio(OUT / name, f'Version {label}: usi reel ki shayari, usi timing mein, aapki awaaz mein')
    (OUT / 'meta.json').write_text(json.dumps({'type': 'revoice', 'versions': [l for l, _ in results]}),
                                   encoding='utf-8')
    log(f'Revoiced {last - first:.1f}s: versions {", ".join(l for l, _ in results)}')


def avatar_demo(job):
    """Demo of the reel look without a poem: the owner's avatar, him on a shayari stage, and that scene moving."""
    from core import animate, avatar, motion
    OUT.mkdir(exist_ok=True)
    ref = avatar.reference(OUT, log, fresh=bool(job.get('fresh')))
    if ref is None:
        raise RuntimeError('no usable photos of the owner for the avatar')
    shutil_copy = __import__('shutil').copyfile
    shutil_copy(ref, OUT / 'avatar_ref.jpg') if Path(ref) != OUT / 'avatar_ref.jpg' else None
    scene = OUT / 'bg.jpg'
    avatar.scene(job.get('visual') or 'on a small dark stage with one warm spotlight, holding a microphone, reciting '
                 'shayari to a quiet audience whose silhouettes fill the dark foreground, soft haze in the light beam',
                 job.get('mood') or 'romantic', scene, OUT, log=log)
    telegram.photo(scene, 'Demo: stage par aapka avatar (AI). Ab ise chalta hua banaya ja raha hai.')
    raw = animate.clip(scene, job.get('action') or 'speaks softly into the microphone, pauses, then raises one hand '
                       'gently while saying the last line', OUT / 'raw.mp4', log=log)
    if raw:
        animate.cover(raw, 12, OUT / 'demo.mp4')
        note = 'Demo: AI ne avatar ko chalaya (free HF GPU)'
    else:
        motion.living(scene, 12, OUT / 'demo.mp4', mood=job.get('mood') or 'romantic', log=log)
        note = 'Demo: free GPU nahi mila, isliye 3D gehraai wala hilta scene'
    telegram.video(OUT / 'demo.mp4', note)
    (OUT / 'meta.json').write_text(json.dumps({'type': 'avatar_demo', 'moving_clip': bool(raw)}), encoding='utf-8')
    log(note)


def voice_train(job):
    """Train the owner's own voice model once from all his voice notes (Kaggle free GPU)."""
    from core import rvc
    OUT.mkdir(exist_ok=True)
    done = rvc.train(OUT, log=log, epochs=int(job.get('epochs') or 300))
    telegram.message('Aapki awaaz ka apna model ban gaya. Ab har shayari isi se aapki awaaz mein banegi.' if done else
                  'Awaaz ka model abhi nahi ban paya. Log dekh ke theek kar raha hoon.')
    (OUT / 'meta.json').write_text(json.dumps({'type': 'voice_train', 'done': done}), encoding='utf-8')
    if not done:
        raise RuntimeError('voice model training failed')


def main():
    job = json.loads(os.environ.get('PAYLOAD') or '{}')
    job['id'] = os.environ.get('JOB') or job.get('id') or f'ig-local-{int(time.time())}'
    if job.get('kind') == 'recite':
        return recite(job)
    if job.get('kind') == 'revoice':
        return revoice(job)
    if job.get('kind') == 'avatar_demo':
        return avatar_demo(job)
    if job.get('kind') == 'voice_train':
        return voice_train(job)
    if job.get('kind') == 'wardrobe':
        from core import wardrobe
        return log(f'Wardrobe step: {[p.name for p in wardrobe.daily(log=log)]}')
    try:
        meta = {'reel': reel, 'story': story}.get(job.get('kind'), photo)(job)
        (OUT / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
        worker_api.report(job['id'], 'ready', meta.get('title') or meta.get('theme', ''),
                          title=meta.get('title') or f'{meta.get("theme")} {job.get("kind", "photo")}',
                          platform='instagram', kind=job.get('kind', 'photo'),
                          run_id=os.environ.get('GITHUB_RUN_ID', ''), artifact=f'instagram-{job["id"]}')
        if job.get('kind') == 'reel' and SHAYARI.get('look') == 'stage' and job.get('look_style') != 'doodle':  # stage reels only
            try:
                from core import wardrobe
                log(f'Wardrobe step: {[p.name for p in wardrobe.daily(log=log)]}')
            except Exception as error:
                log(f'wardrobe step skipped: {str(error)[:160]}')
    except Held as held:  # kept back by the quality check: the owner only gets a short note, never the reel
        log(f'HELD by the quality check: {held}')
        worker_api.report(job['id'], 'held', f'Quality check: {held}'[:500])
        try:
            telegram.message(f'🚫 {job["id"]}: {job.get("kind", "item")} approval ke liye nahi bheji, apni jaanch mein fail hui.\n'
                             f'Wajah: {held}'[:4000])
        except Exception as error:
            log(f'Telegram note failed: {error}')
    except Exception as error:
        import traceback
        traceback.print_exc()
        log(f'FAILED: {error!r}')
        try:
            worker_api.report(job['id'], 'failed', f'{type(error).__name__}: {error}'[:500])
        finally:
            sys.exit(1)


if __name__ == '__main__':
    main()
