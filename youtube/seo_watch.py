"""The daily SEO keeper for the YouTube channel (.github/workflows/seo.yml), running without the PC.

Every day:   videos still waiting to go public get a missing English title/description, tags and clean hashtags.
             At most two weak public videos get a suggestion card on Telegram; nothing public changes without his "Haan".
             What people searched and where they watch goes into one line of the 21:00 message (Worker memory seo-note).
APPLY=<id>    the suggestion he said yes to (his answer is written by the Worker, see seoAnswer in worker/src/index.js)
APPLY=first   the reviewed list fixes/seo-first.json; its "hide" list is not touched here
APPLY=hide    makes the public videos of the "hide" list private (his yes: 2026-12-29); nothing is deleted
APPLY=undo    puts the texts of the last of these changes back
SEO_DRY_RUN=1 reads everything, changes and sends nothing

Run logs of this repository are public: texts of videos that are not public yet, search words and countries are never printed.
Worker memory: seo-state (this job's notebook), seo-s-<id> (one suggestion and his answer), seo-no (refused ones, written
by the Worker), seo-undo + seo-old-<batch>-<video> (old texts), seo-note.
"""
import copy
import datetime as dt
import hashlib
import json
import os
import re
import statistics
import sys
import time
import traceback
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from core import ai, telegram, worker_api
from youtube import publish, seo

API = 'https://www.googleapis.com/youtube/v3/'
ANALYTICS = 'https://youtubeanalytics.googleapis.com/v2/reports'
FIRST = Path(__file__).resolve().parent.parent / 'fixes' / 'seo-first.json'
READ_ONLY = {'publishedAt', 'channelId', 'thumbnails', 'channelTitle', 'liveBroadcastContent', 'localized'}
UNITS_A_DAY, AI_A_DAY, CARDS_A_DAY, OPEN_CARDS = 3000, 2, 2, 4
REST_DAYS, YOUNG_DAYS = 21, 7
TEXT_AI = ['gemini', 'groq', 'cerebras', 'mistral', 'openrouter', 'cloudflare']  # free ones only
COUNTRIES = {'IN': 'India', 'NP': 'Nepal', 'PK': 'Pakistan', 'BD': 'Bangladesh', 'US': 'America', 'GB': 'UK', 'AE': 'UAE',
             'CA': 'Canada', 'AU': 'Australia', 'SA': 'Saudi Arabia', 'QA': 'Qatar', 'KW': 'Kuwait', 'OM': 'Oman', 'SG': 'Singapore'}
GENERIC = seo._words('hindi mystery history story kahani rahasya real true case documentary shorts short video full the and '
                     'part facts unsolved india news kahani saboot sourav mahadev channel में की का के और से कहानी रहस्य सच')
CONNECT = ('YouTube ki permission kaam nahi kar rahi, isliye SEO ka kaam ruka hai. Bot ko /connect youtube bhejo aur '
           'link khol kar saare boxes par tick karo. Baaki sab kaam waise hi chalta rahega.')


class Denied(Exception):
    """The login or its permission does not work: he has to connect again."""


class Later(Exception):
    """Quota used up or YouTube not answering: try again on another day."""


class Refused(Exception):
    """YouTube (or our own safety check) does not accept this one change."""


def clock():
    return dt.datetime.now(dt.timezone.utc)


def when(text):
    return dt.datetime.fromisoformat(text.replace('Z', '+00:00'))


def same(a, b):
    return ' '.join((a or '').split()) == ' '.join((b or '').split())


# ---------- texts ----------
def waiting(item, now):
    """Private with a publish time still ahead: nobody has seen it yet."""
    status = item.get('status', {})
    return status.get('privacyStatus') == 'private' and bool(status.get('publishAt')) \
        and when(status['publishAt']) > now + dt.timedelta(minutes=20)


def is_short(item):
    found = re.fullmatch(r'P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', (item.get('contentDetails') or {}).get('duration', ''))
    if not found:
        return False
    days, hours, minutes, seconds = (int(x or 0) for x in found.groups())
    return 0 < ((days * 24 + hours) * 60 + minutes) * 60 + seconds <= 180


def has_english(item):
    names = [item['snippet'].get('defaultLanguage') or '', *(item.get('localizations') or {})]
    return any(name.lower().startswith('en') for name in names)


def clean_tags(tags, start=()):
    """`start` as it is, then new tags while they fit (YouTube counts quotes around tags with spaces)."""
    out = list(start)
    for tag in tags or []:
        tag = re.sub(r'[<>,"#]', '', str(tag)).strip()
        if tag and tag.lower() not in [t.lower() for t in out] and len(out) < 15 and sum(len(t) + 3 for t in [*out, tag]) <= 480:
            out.append(tag)
    return out


def fix_hashtags(text, vertical):
    """At most 15 hashtags, and #Shorts under a Short."""
    seen = [0]

    def keep(found):
        seen[0] += found[0].lower() != '#shorts'
        return found[0] if seen[0] <= 14 or found[0].lower() == '#shorts' else ''
    if len(re.findall(r'(?<!\S)#\S+', text)) > 15:
        text = re.sub(r'(?<!\S)#\S+', keep, text).rstrip()
    if vertical and '#Shorts' not in text and seo.clip(text + '\n\n#Shorts') == text + '\n\n#Shorts':
        text = text.rstrip() + '\n\n#Shorts'
    return text


def merged(item, change):
    """The whole videos.update body: everything the video has now, with only the texts in `change` replaced.
    Whatever is left out of an update is deleted by YouTube, so the existing snippet and translations go back complete."""
    snippet = {k: copy.deepcopy(v) for k, v in item['snippet'].items() if k not in READ_ONLY}
    texts = copy.deepcopy(change['localizations'] if 'localizations' in change else item.get('localizations') or {})
    for name in ('title', 'description', 'tags', 'defaultLanguage'):
        if change.get(name) or name == 'tags' and name in change:
            snippet[name] = copy.deepcopy(change[name])
    if change.get('en') and (snippet.get('defaultLanguage') or 'en').lower().startswith('en'):
        snippet['defaultLanguage'] = 'hi'  # a translation needs a main language, and ours is Hindi
    language = snippet.get('defaultLanguage')
    if language in texts:  # YouTube also lists the main text as a translation: both must say the same
        texts[language] = {'title': snippet['title'], 'description': snippet.get('description', '')}
    if change.get('en'):
        texts['en'] = dict(change['en'])
    return {'id': item['id'], 'snippet': snippet, 'localizations': texts}


def too_long(change):
    """YouTube's hard limits, for texts we are about to write."""
    problems = []
    for name, pair in (('', change), ('English ', change.get('en') or {})):
        if len(pair.get('title') or '') > 100:
            problems.append(f'{name}title 100 akshar se lamba')
        if seo.clip(pair.get('description') or '') != (pair.get('description') or ''):
            problems.append(f'{name}description 4900 akshar se lambi')
        if re.search('[<>]', (pair.get('title') or '') + (pair.get('description') or '')):
            problems.append(f'{name}text mein < ya > hai')
    if sum(len(t) + 3 for t in change.get('tags') or []) > 500:
        problems.append('tags 500 akshar se zyada')
    return problems


def written_english():
    """{Hindi title: English pair} of the hand-made films: checked by hand, so better than a new AI text."""
    pairs = {}
    for path in (FIRST.parent.parent / 'films').glob('*/film.json'):
        packed = json.loads(path.read_text(encoding='utf-8')).get('packed', {})
        if packed.get('en'):
            pairs[' '.join(packed['title'].split())] = packed['en']
    return pairs


def opening(description):
    """(first paragraph when it is short enough to be replaced, the rest that stays as it is)."""
    story, foot = seo.split_foot(description)
    first, _, more = story.partition('\n\n')
    if len(first) > 600:
        return '', description.strip()
    return first.strip(), '\n\n'.join(x for x in (more.strip(), foot) if x)


def weak(items, now):
    """Public videos of at least a week with clearly fewer views a day than the channel's usual, weakest first."""
    rows = []
    for item in items:
        if item['status'].get('privacyStatus') != 'public' or item['snippet'].get('liveBroadcastContent', 'none') != 'none':
            continue
        age = (now - when(item['snippet']['publishedAt'])).days
        if age >= YOUNG_DAYS:
            views = int((item.get('statistics') or {}).get('viewCount', 0))
            rows.append({'item': item, 'age': age, 'views': views, 'pace': views / min(age, 28), 'short': is_short(item)})
    out = []
    for row in rows:
        usual = statistics.median(r['pace'] for r in rows if r['short'] == row['short'])
        if row['views'] < 100 or row['pace'] < 0.6 * usual:
            out.append(row)
    return sorted(out, key=lambda r: r['pace'])


# ---------- YouTube ----------
class Keeper:
    def __init__(self, dry=False):
        self.dry, self.now = dry, clock()
        self.today = (self.now + dt.timedelta(minutes=330)).date().isoformat()
        self.state = worker_api.memory_get('seo-state') or {}  # without its notebook the job must not run: it could repeat itself
        for name, empty in (('changed', {}), ('asked', {}), ('open', []), ('told', {}), ('tries', {})):
            self.state.setdefault(name, empty)
        if self.state.get('date') != self.today:
            self.state.update(date=self.today, units=0, ai=0, cards=0)
        self.token, self.channel, self.stack = '', None, None

    def put(self, key, value, days=365):
        if self.dry:
            print(f'[dry run] would save {key}')
        else:
            worker_api.memory_put(key, value, days=days)

    def save(self):
        cutoff = (self.now - dt.timedelta(days=90)).date().isoformat()
        self.state['changed'] = {k: v for k, v in self.state['changed'].items() if v > cutoff}
        self.put('seo-state', self.state)

    def say(self, text, buttons=None):
        if self.dry:
            return print('[dry run] would send one Telegram message')
        return telegram._api('sendMessage', {'chat_id': telegram.owner(), 'text': text[:4000], 'disable_web_page_preview': True,
                                             **({'reply_markup': {'inline_keyboard': buttons}} if buttons else {})})

    def login(self):
        try:
            self.token = publish.access_token()
        except SystemExit as error:
            raise Denied(str(error)) from None
        except HTTPError as error:
            raise (Later if error.code >= 500 or error.code == 429 else Denied)(f'login {error.code}') from None
        except (URLError, TimeoutError) as error:
            raise Later(type(error).__name__) from None

    def call(self, url, query, body=None, units=1):
        if self.state['units'] + units > UNITS_A_DAY:
            raise Later('aaj ki YouTube seema poori')
        if body is not None and self.dry:
            print(f'[dry run] would update {body.get("id")} ({query["part"]})')
            return body
        self.state['units'] += units
        request = Request(f'{url}?{urlencode(query)}', data=json.dumps(body, ensure_ascii=False).encode() if body is not None else None,
                          method='PUT' if body is not None else 'GET',
                          headers={'Authorization': f'Bearer {self.token}', 'Content-Type': 'application/json'})
        try:
            with urlopen(request, timeout=60) as response:
                return json.load(response)
        except HTTPError as error:
            detail = error.read(3000).decode('utf-8', 'replace')
            if re.search(r'quotaExceeded|dailyLimitExceeded|rateLimitExceeded|userRateLimitExceeded', detail, re.I) \
                    or error.code == 429 or error.code >= 500:
                raise Later(f'YouTube {error.code}') from None
            if error.code == 401 or re.search(r'insufficientPermissions|SCOPE_INSUFFICIENT|insufficient authentication', detail, re.I):
                raise Denied(f'YouTube {error.code}') from None
            reason = re.search(r'"reason":\s*"(\w+)"', detail)
            raise Refused(f'YouTube {error.code} {reason[1] if reason else ""}'.strip()) from None
        except (URLError, TimeoutError) as error:
            raise Later(type(error).__name__) from None

    def own_channel(self):
        if not self.channel:
            items = self.call(API + 'channels', {'part': 'contentDetails,brandingSettings,localizations', 'mine': 'true'}).get('items')
            if not items:
                raise Denied('no channel')
            self.channel = items[0]
        return self.channel

    def videos(self, ids):
        out = []
        for at in range(0, len(ids), 50):
            out += self.call(API + 'videos', {'part': 'snippet,status,statistics,contentDetails,localizations',
                                              'id': ','.join(ids[at:at + 50])}).get('items', [])
        mine = self.own_channel()['id']
        return [item for item in out if item['snippet'].get('channelId') == mine]

    def all_videos(self):
        uploads = self.own_channel()['contentDetails']['relatedPlaylists']['uploads']
        ids, page = [], ''
        for _ in range(10):
            reply = self.call(API + 'playlistItems', {'part': 'contentDetails', 'playlistId': uploads, 'maxResults': 50,
                                                      **({'pageToken': page} if page else {})})
            ids += [i['contentDetails']['videoId'] for i in reply.get('items', [])]
            page = reply.get('nextPageToken')
            if not page:
                break
        return self.videos(list(dict.fromkeys(ids)))

    def fresh(self, video):
        items = self.videos([video])
        if not items:
            raise Refused('video YouTube par nahi mili')
        return items[0]

    def write(self, item, change, approved=False, batch=''):
        """Change the texts of one video. Without `approved` only a video nobody has seen yet can be changed."""
        if not approved and not waiting(item, self.now):
            raise Refused('public video bina haan ke nahi badalti')
        body = merged(item, change)
        before = merged(item, {})
        if body == before:
            return False
        if batch:
            self.backup(batch, item['id'], {k: before['snippet'].get(k) for k in ('title', 'description', 'tags', 'defaultLanguage')}
                        | {'localizations': before['localizations']},
                        {k: body['snippet'].get(k) for k in ('title', 'description')},
                        public=item['status'].get('privacyStatus') == 'public')
        parts = 'snippet,localizations' if body['localizations'] or before['localizations'] else 'snippet'
        self.call(API + 'videos', {'part': parts}, {k: v for k, v in body.items() if k == 'id' or k in parts}, units=50)
        self.state['changed'][item['id']] = self.today
        return True

    # ---------- old texts, for undo ----------
    def batches(self):
        if self.stack is None:
            self.stack = worker_api.memory_get('seo-undo') or []
        return self.stack

    def backup(self, batch, name, old, new, public=True):
        """The old texts are safe in Worker memory (and, when public already, in the run log) before anything is written."""
        stack = self.batches()
        entry = next((b for b in stack if b['id'] == batch), None)
        if not entry:
            entry = {'id': batch, 'at': self.now.isoformat(), 'names': []}
            stack.append(entry)
            del stack[:-20]
        key = f'seo-old-{batch}-{name}'
        if name in entry['names']:  # changed twice in one batch: undo must go back to the very first text
            old = (worker_api.memory_get(key) or {'old': old})['old']
        else:
            entry['names'].append(name)
        self.put(key, {'old': old, 'new': new})
        self.put('seo-undo', stack)
        if public:
            print('OLD TEXT ' + json.dumps({name: old}, ensure_ascii=False))

    # ---------- his approved changes ----------
    def approved(self, wanted=''):
        """Write every suggestion he said yes to. More than one can wait: GitHub drops a queued run when a newer one comes."""
        done = 0
        for id_ in list(dict.fromkeys([*self.state['open'], *([wanted] if wanted else [])])):
            key = f'seo-s-{id_}'
            saved = worker_api.memory_get(key)
            for _ in range(4 if id_ == wanted else 0):  # the Worker's memory can take a minute to show his tap here
                if saved and saved.get('answer'):
                    break
                time.sleep(20)
                saved = worker_api.memory_get(key)
            if not saved or saved.get('answer') == 'no' or saved.get('done'):
                self.state['open'] = [x for x in self.state['open'] if x != id_]
                if id_ == wanted and saved and not saved.get('done'):
                    print('He said no to this one: nothing changed.')
                continue
            if saved.get('answer') != 'yes':
                if id_ == wanted:
                    print('No yes from the owner for this suggestion: nothing changed.')
                continue
            try:
                item = self.fresh(saved['video'])
                old, new = saved['old'], saved['new']
                if not same(item['snippet']['title'], new['title']) or not same(item['snippet'].get('description'), new['description']):
                    if not same(item['snippet']['title'], old['title']) or not same(item['snippet'].get('description'), old['description']):
                        raise Refused('is video ka text sujhav ke baad kahin aur se badal chuka hai, isliye haath nahi lagaya')
                    if too_long(new):
                        raise Refused('; '.join(too_long(new)))
                    self.write(item, new, approved=True, batch=f's{id_}')
                self.say(f'✅ SEO badal gaya: {new["title"]}\nhttps://youtu.be/{saved["video"]}\n'
                         'Purana wapas chahiye to Claude ki chat mein likho "SEO wapas karo".')
                done += 1
            except Refused as error:
                self.say(f'⚠️ SEO nahi badla: {old["title"]}\nWajah: {error}.')
            self.put(key, {**saved, 'done': self.today}, days=60)
            self.state['open'] = [x for x in self.state['open'] if x != id_]
        return done

    def first(self):
        """The reviewed list. Running it twice changes nothing twice."""
        plan = json.loads(FIRST.read_text(encoding='utf-8'))
        batch = next((b['id'] for b in self.batches()[-1:] if b['id'].startswith('first')), f'first{self.now:%Y%m%d%H%M}')
        wanted = {v['id']: v for v in plan.get('videos', [])}
        found = {item['id']: item for item in self.videos(list(wanted))}
        changed, wrong, stopped = 0, [], None
        try:
            for video, new in wanted.items():
                try:
                    item = found.get(video)
                    if not item:
                        raise Refused('YouTube par nahi mili')
                    title = item['snippet']['title']
                    if new.get('old_title') and not same(title, new['old_title']) and not same(title, new.get('title')):
                        raise Refused('title list banne ke baad badla gaya')
                    change = {k: new[k] for k in ('title', 'description', 'tags') if new.get(k)}
                    if new.get('en'):
                        text = new['en']['description']
                        if not seo.split_foot(text)[1]:  # the English text needs the same sources and photo credits below it
                            text = seo.english_text(text, new.get('description') or item['snippet'].get('description', ''))
                        change['en'] = {'title': new['en']['title'], 'description': text}
                    if too_long(change):
                        raise Refused('; '.join(too_long(change)))
                    changed += self.write(item, change, approved=True, batch=batch)
                except Refused as error:
                    wrong.append(f'{(new.get("title") or video)[:50]}: {error}')
            channel = False
            if plan.get('channel'):
                try:
                    channel = self.write_channel(plan['channel'], batch)
                except Refused as error:
                    wrong.append(f'Channel ki jaankari: {error}')
        except Later as error:
            stopped = error
            channel = False
        lines = [f'🔎 SEO pehli list: {changed} video ka title, description aur English text badla.']
        if channel:
            lines.append('Channel ka description aur keywords bhi badle.')
        if not changed and not channel and not wrong and not stopped:
            lines = ['🔎 SEO pehli list pehle se lagi hui hai, kuch badalna nahi tha.']
        if wrong:
            lines += ['Ye nahi hue:'] + [f'• {w}' for w in wrong]
        if stopped:
            lines.append(f'Beech mein rukna pada ({stopped}). Bachi hui dobara chalane par lagengi.')
        self.say('\n'.join(lines))

    def hide(self):
        """Old off-topic videos become private: nobody sees them, he can bring them back in YouTube Studio."""
        titles = {v['id']: v['title'] for v in json.loads(FIRST.read_text(encoding='utf-8')).get('hide', [])}
        hidden, wrong = [], []
        for item in self.videos(list(titles)):
            if item['status'].get('privacyStatus') == 'private':
                continue
            if not same(item['snippet']['title'], titles[item['id']]):
                wrong.append(item['snippet']['title'])
                continue
            keep = ('embeddable', 'license', 'publicStatsViewable', 'selfDeclaredMadeForKids', 'containsSyntheticMedia')
            status = {**{k: item['status'][k] for k in keep if k in item['status']}, 'privacyStatus': 'private'}
            self.call(API + 'videos', {'part': 'status'}, {'id': item['id'], 'status': status}, units=50)
            print(f'{item["id"]}: was {item["status"].get("privacyStatus")}, now private')
            hidden.append(item['snippet']['title'])
        self.say('\n'.join([f'🙈 {len(hidden)} video chhupa di (private). Delete nahi hui, YouTube Studio se wapas la sakte ho.']
                           + [f'• {t[:60]}' for t in hidden] + [f'⚠️ Nahi chhedi, title badla hua hai: {t[:60]}' for t in wrong]))

    def write_channel(self, new, batch):
        now = self.own_channel()
        body = {'id': now['id'], 'brandingSettings': copy.deepcopy(now.get('brandingSettings') or {}),
                'localizations': copy.deepcopy(now.get('localizations') or {})}
        info = body['brandingSettings'].setdefault('channel', {})
        words = new.get('keywords')
        if isinstance(words, list):
            words = ' '.join(f'"{w}"' if ' ' in w else w for w in (str(w).replace('"', '').strip() for w in words) if w)
        if len(new.get('description_hi') or '') > 1000 or len(new.get('description_en') or '') > 1000 or len(words or '') > 500:
            raise Refused('description 1000 ya keywords 500 akshar se lambe')
        if new.get('description_hi'):
            info['description'] = new['description_hi']
        if words:
            info['keywords'] = words
        if new.get('description_en') and (info.get('defaultLanguage') or 'en').startswith('en'):
            info['defaultLanguage'] = 'hi'
        language = info.get('defaultLanguage')
        if language in body['localizations']:
            body['localizations'][language]['description'] = info.get('description', '')
        if new.get('description_en'):
            name = body['localizations'].get('en', {}).get('title') or info.get('title')
            if not name:
                raise Refused('channel ka naam nahi mila')
            body['localizations']['en'] = {'title': name, 'description': new['description_en']}
        return self.save_channel(body, batch)

    def save_channel(self, body, batch=''):
        now = self.own_channel()
        old = {'brandingSettings': now.get('brandingSettings') or {}, 'localizations': now.get('localizations') or {}}
        if all(body[k] == old[k] for k in old):
            return False
        if batch:
            self.backup(batch, 'channel', copy.deepcopy(old), {'description': body['brandingSettings']['channel'].get('description')})
        for part in ('brandingSettings', 'localizations'):  # YouTube takes these two only in separate requests
            if body[part] != old[part]:
                self.call(API + 'channels', {'part': part}, {'id': body['id'], part: body[part]}, units=50)
                self.channel = {**self.channel, part: body[part]}
        return True

    def undo(self):
        """Put back the texts of the last change (the whole first list, or one suggestion)."""
        stack = self.batches()
        if not stack:
            return self.say('Wapas karne ke liye koi purana SEO badlaav nahi mila.')
        batch, done, wrong, left = stack[-1], 0, [], []
        for at, name in enumerate(batch['names']):
            saved = worker_api.memory_get(f'seo-old-{batch["id"]}-{name}')
            try:
                if not saved:
                    raise Refused('purana text save nahi mila')
                old, new = saved['old'], saved['new']
                if name == 'channel':
                    now = self.own_channel()
                    body = {'id': now['id'], 'brandingSettings': copy.deepcopy(now.get('brandingSettings') or {}),
                            'localizations': copy.deepcopy(old['localizations'])}
                    info, before = body['brandingSettings'].setdefault('channel', {}), old['brandingSettings'].get('channel', {})
                    if not same(info.get('description'), new['description']) and not same(info.get('description'), before.get('description')):
                        raise Refused('baad mein badla gaya, isliye haath nahi lagaya')
                    for field in ('description', 'keywords', 'defaultLanguage'):
                        if field in before:
                            info[field] = before[field]
                        elif field in info and field != 'defaultLanguage':
                            info[field] = ''
                    done += self.save_channel(body)
                    continue
                item = self.fresh(name)
                if not any(same(item['snippet']['title'], t['title']) and same(item['snippet'].get('description'), t['description'])
                           for t in (old, new)):
                    raise Refused('baad mein badla gaya, isliye haath nahi lagaya')
                done += self.write(item, {**old, 'tags': old.get('tags') or []}, approved=True)
            except Refused as error:
                wrong.append(f'{name}: {error}')
            except Later as error:
                left = batch['names'][at:]
                wrong.append(f'{len(left)} baaki, dobara chalana hoga ({error})')
                break
        self.stack = stack[:-1] + ([{**batch, 'names': left}] if left else [])
        self.put('seo-undo', self.stack)
        return self.say('\n'.join([f'↩️ SEO ka purana text wapas laga diya: {done} jagah.'] + [f'• {w}' for w in wrong]))

    # ---------- the daily round ----------
    def ask(self, prompt):
        """One AI answer, at most two a day; None when the free AI is out (the round goes on without it)."""
        if self.state['ai'] >= AI_A_DAY:
            return None
        self.state['ai'] += 1
        try:
            # a provider's error can quote the text it was given: only the provider's name goes into the public log
            return ai.ask(prompt, json_mode=True, only=TEXT_AI, log=lambda line: print(line.split(':')[0][:80]))
        except Exception as error:
            print(f'AI skipped: {type(error).__name__}')
            return None

    def fill_waiting(self, items):
        """Videos nobody has seen yet: add what is missing. The title he was shown stays, unless it breaks our own check."""
        needs, written = {}, written_english()
        for item in items:
            if not waiting(item, self.now) or self.state['tries'].get(item['id'], 0) >= 3:
                continue
            snippet, short = item['snippet'], is_short(item)
            tags = snippet.get('tags') or []
            problems = seo.check({'title': snippet['title'], 'tags': tags, 'description': snippet.get('description', '')}, short)
            need = {'en': not has_english(item), 'tags': len(tags) < 5, 'title': any('itle' in p for p in problems)}
            hashtags = fix_hashtags(snippet.get('description', ''), short)
            if any(need.values()) or not same(hashtags, snippet.get('description', '')):
                needs[item['id']] = (item, need, hashtags)
        needs = dict(sorted(needs.items(), key=lambda n: n[1][0]['status']['publishAt'])[:5])
        answers = {}
        if any(any(need.values()) for _, need, _ in needs.values()):
            listing = [{'id': k, 'title': i['snippet']['title'], 'text': seo.split_foot(i['snippet'].get('description', ''))[0][:900],
                        'need': [n for n, missing in need.items() if missing]} for k, (i, need, _) in needs.items() if any(need.values())]
            reply = self.ask(
                'Hindi mystery and history videos on YouTube need their missing search texts. For every video give only what its '
                f'"need" list names. Use only facts written in its own title and text; never add a name, number or claim.\n'
                f'Videos: {json.dumps(listing, ensure_ascii=False)}\n'
                'Return JSON {"videos": [{"id": same id, "en": {"title": natural English title of 35-70 characters, '
                '"description": 2-4 plain English sentences that end by saying the audio is Hindi}, '
                '"tags": 8-12 phrases people type for this story, English and Hindi, '
                '"title": Hindi/English title of 35-65 characters, true to the text}]}') or {}
            rows = reply.get('videos') if isinstance(reply, dict) else None
            answers = {a.get('id'): a for a in rows or [] if isinstance(a, dict)}
        for video, (item, need, _) in needs.items():
            pair = written.get(' '.join(item['snippet']['title'].split()))
            if pair and need['en']:
                answers[video] = {**answers.get(video, {}), 'en': pair}
        done = {'english': 0, 'titles': []}
        print(f'Waiting videos with something missing: {len(needs)}, AI answered for {len(answers)}')
        for video, (item, need, hashtags) in needs.items():
            answer, snippet, change = answers.get(video, {}), item['snippet'], {}
            source = f'{snippet["title"]} {snippet.get("description", "")} {" ".join(snippet.get("tags") or [])}'
            if not same(hashtags, snippet.get('description', '')):
                change['description'] = hashtags
            en = seo.english(answer.get('en')) if need['en'] else None
            if en and not seo.new_numbers(f'{en["title"]} {en["description"]}', source):
                change['en'] = {**en, 'description': seo.english_text(en['description'], hashtags)}
            if need['tags']:
                new = answer.get('tags') if isinstance(answer.get('tags'), list) else seo.search_phrases(snippet['title'][:60])
                tags = clean_tags(new, snippet.get('tags') or [])
                if len(tags) > len(snippet.get('tags') or []):
                    change['tags'] = tags
            title = answer.get('title')
            if need['title'] and isinstance(title, str) and not seo.new_numbers(title, source) and not [
                    p for p in seo.check({'title': title.strip()}, False) if 'itle' in p]:
                change['title'] = title.strip()
            if answers and any(need.values()):  # an answer that is not good enough three times is left alone
                self.state['tries'][video] = self.state['tries'].get(video, 0) + 1
            missing = [n for n, wanted in need.items() if wanted and n not in change]
            if missing or too_long(change):  # says why, without the text itself: this log is public
                print(f'{video}: not filled {missing} (answer had {sorted(answer)}, English ok {bool(en)}, '
                      f'limits {len(too_long(change))})')
            if not change or too_long(change):
                continue
            try:
                now = self.fresh(video)  # it may have gone public or been changed since the list was read
                if any(not same(now['snippet'].get(k), snippet.get(k)) for k in ('title', 'description')):
                    print(f'{video}: changed meanwhile, left alone')
                    continue
                self.write(now, change)
                done['english'] += 'en' in change
                done['titles'] += [change['title']] if 'title' in change else []
                print(f'{video}: filled {sorted(change)}')
            except Refused as error:
                print(f'{video}: {error}')
        self.state['tries'] = {k: v for k, v in self.state['tries'].items() if k in {i['id'] for i in items if waiting(i, self.now)}}
        return done

    def resting(self, video):
        cutoff = (self.now - dt.timedelta(days=REST_DAYS)).date().isoformat()
        asked = (self.state['asked'].get(video) or {}).get('date', '')
        return max(self.state['changed'].get(video, ''), asked) > cutoff

    def set_aside(self):
        """Old off-topic test videos ("hide" in the reviewed list): what happens to them is his decision, not a search text."""
        try:
            return {v['id'] for v in json.loads(FIRST.read_text(encoding='utf-8')).get('hide', [])}
        except (OSError, ValueError, KeyError, TypeError):
            return set()

    def suggest(self, items, words):
        room = min(CARDS_A_DAY - self.state['cards'], OPEN_CARDS - len(self.state['open']))
        if room <= 0 or self.state['ai'] >= AI_A_DAY:
            return 0
        no, picks = worker_api.memory_get('seo-no') or [], []
        aside = self.set_aside()
        listed = {v['id']: v['old_title'] for v in (json.loads(FIRST.read_text(encoding='utf-8')) if FIRST.exists() else {}).get('videos', [])
                  if v.get('old_title')}  # still waiting for his answer to the first list: no second question about the same video
        aside = set(aside) | {i['id'] for i in items if same(listed.get(i['id'], ''), i['snippet']['title'])}
        for row in [r for r in weak(items, self.now) if r['item']['id'] not in aside and not self.resting(r['item']['id'])][:5]:
            snippet = row['item']['snippet']
            body = seo._words(f'{snippet["title"]} {seo.split_foot(snippet.get("description", ""))[0]} {" ".join(snippet.get("tags") or [])}') - GENERIC
            tags = [t for t in snippet.get('tags') or [] if seo._words(t) - GENERIC] or [' '.join(snippet['title'].split()[:5])]
            old = {p.lower() for p in (self.state['asked'].get(row['item']['id']) or {}).get('phrases', [])} | \
                {(n.get('phrase') or '').lower() for n in no if n.get('video') == row['item']['id']}
            phrases = [p for p in seo.search_phrases(tags[0], tags[1:4]) if seo._words(p) & body and len(p) <= 45
                       and p.lower() not in old and p.lower() not in snippet['title'].lower()]
            if phrases:
                picks.append((row, phrases[:12]))
            if len(picks) == room:
                break
        if not picks:
            return 0
        listing = [{'id': r['item']['id'], 'title': r['item']['snippet']['title'],
                    'text': seo.split_foot(r['item']['snippet'].get('description', ''))[0][:1200], 'searched': p,
                    'needs_english': not has_english(r['item'])} for r, p in picks]
        reply = self.ask(
            'These public videos of a Hindi mystery and history YouTube channel get few views. "searched" holds phrases people '
            'really type on YouTube. For each video choose the one phrase that truly describes it and rewrite the title and the '
            'opening of the description around it. Use only facts written in its own title and text: no new name, number or claim, '
            'no clickbait lies, no keyword lists. Leave a video out when no phrase fits it.\n'
            f'Words that already bring viewers to the channel: {json.dumps(words[:10], ensure_ascii=False)}\n'
            f'Videos: {json.dumps(listing, ensure_ascii=False)}\n'
            'Return JSON {"videos": [{"id": same id, "phrase": exactly one phrase from its "searched" list, "title": 35-65 characters, '
            'the phrase within the first 50, "opening": 1-3 sentences with the phrase in the first one, at most 400 characters, '
            '"tags": up to 4 phrases from "searched" that fit, "en": only when needs_english, {"title": 35-70 characters, '
            '"description": 2-4 plain English sentences}}]}') or {}
        rows = reply.get('videos') if isinstance(reply, dict) else None
        answers = {a.get('id'): a for a in rows or [] if isinstance(a, dict)}
        sent = 0
        for row, phrases in picks:
            plan = self.plan(row, phrases, answers.get(row['item']['id']) or {}, no)
            if not plan:
                print(f'{row["item"]["id"]}: the suggestion did not pass the checks')
            if plan:
                self.card(row, plan)
                sent += 1
        return sent

    def plan(self, row, phrases, answer, no):
        """A checked suggestion, or None: a real phrase, no invented number, within the limits, never one he refused."""
        item = row['item']
        snippet, description = item['snippet'], item['snippet'].get('description', '')
        phrase, title, text = (answer.get(k).strip() if isinstance(answer.get(k), str) else '' for k in ('phrase', 'title', 'opening'))
        source = f'{snippet["title"]} {description} {" ".join(snippet.get("tags") or [])}'
        if phrase not in phrases or not text or len(text) > 500 or '\n\n' in text or same(title, snippet['title']):
            return None
        if any(n.get('video') == item['id'] and same(n.get('title'), title) for n in no) or seo.new_numbers(f'{title} {text}', source):
            return None
        if [p for p in seo.check({'title': title, 'keyword': phrase}, False) if 'itle' in p] or re.search(r'#|https?://', text):
            return None
        first, rest = opening(description)
        old_tags = snippet.get('tags') or []
        extra = [t for t in answer.get('tags') or [] if t in phrases] if isinstance(answer.get('tags'), list) else []
        new = {'title': title, 'description': f'{text}\n\n{rest}'.strip(), 'tags': clean_tags([phrase, *extra], old_tags)}
        en = seo.english(answer.get('en')) if not has_english(item) else None
        if en and len(en['description']) <= 800 and not seo.new_numbers(f'{en["title"]} {en["description"]}', source):
            new['en'] = {**en, 'description': seo.english_text(en['description'], description)}
        if too_long(new):
            return None
        return {'video': item['id'], 'phrase': phrase, 'old': {'title': snippet['title'], 'description': description}, 'new': new,
                'shown': {'old': first, 'new': text, 'tags': new['tags'][len(old_tags):], 'en': en if 'en' in new else None}}

    def card(self, row, plan):
        id_ = hashlib.sha1(f'{plan["video"]}|{plan["new"]["title"]}'.encode()).hexdigest()[:10]
        shown = plan.pop('shown')
        lines = ['🔎 SEO sujhav', f'https://youtu.be/{plan["video"]}', f'{row["views"]} views, {row["age"]} din purani.',
                 f'Log YouTube par ye likhte hain: "{plan["phrase"]}"', '',
                 'TITLE', f'Purana: {plan["old"]["title"]}', f'Naya: {plan["new"]["title"]}', '',
                 'DESCRIPTION ki shuruaat', f'Purani: {shown["old"] or "(jaisi hai waisi rahegi, nayi line uske upar aayegi)"}',
                 f'Nayi: {shown["new"]}', 'Neeche ka baaki text, sources aur photo credits waise hi rahenge.']
        if shown['tags']:
            lines += ['', f'Naye tags: {", ".join(shown["tags"])}']
        if shown['en']:
            lines += ['', 'ENGLISH (videsh ke logon ke liye, abhi khaali hai)', shown['en']['title'], shown['en']['description']]
        lines += ['', 'Aapki haan ke bina kuch nahi badlega.']
        self.put(f'seo-s-{id_}', {'id': id_, **plan, 'at': self.now.isoformat()}, days=60)
        # Noted before it is sent: a card that fails to arrive is better than the same card every day.
        asked = self.state['asked'].setdefault(plan['video'], {'phrases': []})
        asked['date'], asked['phrases'] = self.today, [*asked['phrases'], plan['phrase']][-20:]
        self.state['open'].append(id_)
        self.state['cards'] += 1
        self.save()
        self.say('\n'.join(lines), [[{'text': '✅ Haan, badlo', 'callback_data': f'seoyes:{id_}'},
                                     {'text': '❌ Nahi', 'callback_data': f'seono:{id_}'}]])

    def forget_old_cards(self):
        """A card he left alone for two weeks no longer blocks new ones; his later tap still works."""
        cutoff = (self.now - dt.timedelta(days=14)).isoformat()
        for id_ in list(self.state['open']):
            saved = worker_api.memory_get(f'seo-s-{id_}')
            if not saved or saved.get('at', '') < cutoff and saved.get('answer') != 'yes':
                self.state['open'].remove(id_)

    def numbers(self):
        """What people typed on YouTube to find us and from which countries, last 28 days."""
        end = self.now.date()
        base = {'ids': 'channel==MINE', 'startDate': (end - dt.timedelta(days=28)).isoformat(), 'endDate': end.isoformat(),
                'metrics': 'views', 'sort': '-views', 'maxResults': 25}
        found = {}
        for name, query in (('words', {'dimensions': 'insightTrafficSourceDetail', 'filters': 'insightTrafficSourceType==YT_SEARCH'}),
                            ('countries', {'dimensions': 'country'})):
            try:
                found[name] = self.call(ANALYTICS, {**base, **query}, units=0).get('rows') or []
            except (Denied, Refused) as error:  # the numbers may be closed while the rest works
                print(f'Analytics {name}: {error}')
                self.tell_once('analytics', 'SEO: YouTube ke search ke aankde nahi khul rahe, isliye raat ki line mein search ke shabd '
                                            'nahi aayenge. Theek karne ke liye /connect youtube dobara bhejo aur saare boxes par tick karo.')
            except Later as error:
                print(f'Analytics {name}: {error}')
        if len(found) == 2:
            self.state['told'].pop('analytics', None)
        return found

    def tell_once(self, name, text):
        if name not in self.state['told']:
            self.say(f'⚠️ {text}')
            self.state['told'][name] = self.today

    def note(self, found, filled, sent):
        """One line for the 21:00 message; two days old at most, so a stopped job shows nothing."""
        parts = []
        words = [(str(w)[:40], int(v)) for w, v in (r[:2] for r in found.get('words', []))]
        if words:
            parts.append('28 din mein log ye search karke aaye: ' + ', '.join(f'"{w}" ({v})' for w, v in words[:3]) + '.')
        places = [(COUNTRIES.get(c, c), v) for c, v in (r[:2] for r in found.get('countries', []))]
        total = sum(v for _, v in places)
        if total:
            parts.append('Desh: ' + ', '.join(f'{c} {round(100 * v / total)}%' for c, v in places[:3]) + '.')
        if filled['english']:
            parts.append(f'Aane wali {filled["english"]} video mein English text joda.')
        parts += [f'Aane wali video ka title niyam se bahar tha, ab: "{t}".' for t in filled['titles']]
        if sent:
            parts.append(f'{sent} sujhav aapki haan ka intezaar kar rahe hain.')
        self.put('seo-note', {'line': ' '.join(parts), 'words': words[:25], 'countries': places[:10], 'updated': self.now.isoformat()}, days=2)

    def daily(self):
        self.approved()
        self.forget_old_cards()
        items = self.all_videos()
        print(f'{len(items)} videos, {sum(waiting(i, self.now) for i in items)} waiting to go public')
        filled = self.fill_waiting(items)
        found = self.numbers()
        sent = self.suggest(items, [r[0] for r in found.get('words', [])])
        self.note(found, filled, sent)
        self.state['told'].pop('permission', None)
        print(f'Done: English added to {filled["english"]}, suggestions sent {sent}, YouTube units today {self.state["units"]}')


def main():
    what = os.environ.get('APPLY', '').strip()
    if what and not re.fullmatch(r'first|hide|undo|[0-9a-f]{10}', what):
        raise SystemExit('APPLY must be first, hide, undo or a suggestion id.')
    keeper = Keeper(dry=os.environ.get('SEO_DRY_RUN', '').strip() not in ('', '0', 'false'))
    if what not in ('', 'first', 'hide', 'undo') and what not in keeper.state['open']:
        keeper.state['open'].append(what)  # if YouTube refuses today, the next daily round still finds his yes
    try:
        keeper.login()
        if what == 'first':
            keeper.first()
        elif what == 'hide':
            keeper.hide()
        elif what == 'undo':
            keeper.undo()
        elif what:
            keeper.approved(what)
        else:
            keeper.daily()
    except Denied as error:  # told once; after an answer of his own always, because he is waiting for it
        print(f'No permission: {error}')
        if what:
            keeper.say(f'⚠️ {CONNECT}')
            keeper.state['told']['permission'] = keeper.today
        else:
            keeper.tell_once('permission', CONNECT)
    except Later as error:
        print(f'Stopped for today: {error}')
        if what:
            keeper.say('⏳ SEO ka badlaav abhi nahi ho paya, YouTube abhi mana kar raha hai. '
                       + ('Kal apne aap dobara koshish hogi.' if what not in ('first', 'hide', 'undo') else 'Baad mein dobara chalana hoga.'))
    finally:
        keeper.save()


if __name__ == '__main__':
    try:
        main()
    except Exception as error:  # type and place only: this log is public
        where = traceback.extract_tb(error.__traceback__)[-1]
        print(f'SEO job failed: {type(error).__name__} at {Path(where.filename).name}:{where.lineno}')
        sys.exit(1)
