"""The SEO keeper against a pretend YouTube: no network, no Telegram, no Worker."""
import copy
import datetime as dt
import io
import json
import os
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse

from youtube import make, publish, seo, seo_watch

NOW = dt.datetime(2027, 3, 1, 9, 0, tzinfo=dt.timezone.utc)
FOOT = ('Kahani Ka Saboot | Sourav Mahadev\n\n📚 Sources (is video ki har baat inhi public sources par aadharit hai):\n'
        '1. FBI\n   https://www.fbi.gov/alcatraz\n\n🖼️ Photos:\nCell — BOP (Public domain) https://commons.wikimedia.org/x\n\n#Shorts #Mystery')


def video(name, privacy='public', days=30, views=10, **snippet):
    start = NOW - dt.timedelta(days=days)
    status = {'privacyStatus': privacy, 'embeddable': True}
    if privacy == 'private' and days < 0:
        status['publishAt'] = start.strftime('%Y-%m-%dT%H:%M:%SZ')
    return {'id': name, 'status': status, 'statistics': {'viewCount': str(views)}, 'contentDetails': {'duration': 'PT58S'},
            'localizations': {'hi': {'title': 'Alcatraz का सच: 3 क़ैदी कहाँ गए?', 'description': f'1962 की कहानी।\n\n{FOOT}'},
                              'ta': {'title': 'tamil', 'description': 'tamil text'}},
            'snippet': {'title': 'Alcatraz का सच: 3 क़ैदी कहाँ गए?', 'description': f'1962 की कहानी।\n\n{FOOT}', 'channelId': 'ME',
                        'tags': ['Alcatraz', 'Frank Morris', 'jail', 'Anglin', 'rahasya'], 'categoryId': '27', 'defaultLanguage': 'hi',
                        'defaultAudioLanguage': 'hi', 'publishedAt': start.strftime('%Y-%m-%dT%H:%M:%SZ'),
                        'channelTitle': 'Sourav', 'thumbnails': {}, 'localized': {'title': 'x'}, **snippet}}


GOOD = {'id': 'pub', 'phrase': 'alcatraz escape 1962', 'title': 'Alcatraz escape 1962: 3 क़ैदी कहाँ ग़ायब हुए?',
        'opening': 'Alcatraz escape 1962 की कहानी: तीन क़ैदी कहाँ गए?', 'tags': ['alcatraz escape 1962'],
        'en': {'title': 'Alcatraz Escape 1962: Where Did Three Men Go?', 'description': 'The 1962 escape story. Audio in Hindi.'}}


class Case(unittest.TestCase):
    def setUp(self):
        self.items, self.memory, self.sent, self.writes, self.asked = {}, {}, [], [], []
        self.answer, self.error, self.phrases = {'videos': [GOOD]}, None, ['alcatraz escape 1962', 'alcatraz jail in hindi']
        self.channel = {'id': 'ME', 'contentDetails': {'relatedPlaylists': {'uploads': 'UP'}}, 'localizations': {'fr': {'title': 'S', 'description': 'fr'}},
                        'brandingSettings': {'channel': {'title': 'Sourav Mahadev', 'description': 'old', 'keywords': 'a b', 'country': 'IN',
                                                         'unsubscribedTrailer': 'T'}, 'image': {'bannerExternalUrl': 'https://b'}}}

        def ask(prompt, **kw):
            self.asked.append((prompt, kw))
            if isinstance(self.answer, Exception):
                raise self.answer
            return copy.deepcopy(self.answer)
        for target, name, value in [
                (seo_watch, 'urlopen', self.web), (seo_watch, 'clock', lambda: NOW), (seo_watch.publish, 'access_token', lambda: 'tok'),
                (seo_watch.worker_api, 'memory_get', lambda key: copy.deepcopy(self.memory.get(key))),
                (seo_watch.worker_api, 'memory_put', lambda key, value, days=60: self.memory.update({key: json.loads(json.dumps(value))})),
                (seo_watch.telegram, '_api', lambda method, fields: self.sent.append(fields)), (seo_watch.telegram, 'owner', lambda: 42),
                (seo_watch.ai, 'ask', ask), (seo_watch.time, 'sleep', lambda s: None),
                (seo_watch.seo, 'autocomplete', lambda q, lang='hi': self.phrases)]:
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def web(self, request, timeout=0):
        url, query = urlparse(request.full_url), parse_qs(urlparse(request.full_url).query)
        body = json.loads(request.data) if request.data else None
        if self.error and self.error[0](url, body):
            raise HTTPError(request.full_url, self.error[1], 'no', {}, io.BytesIO(self.error[2].encode()))
        reply = {}
        if 'youtubeanalytics' in url.netloc:
            reply = {'rows': [['alcatraz ki kahani', 12]] if 'insightTrafficSourceDetail' in query['dimensions'] else [['IN', 80], ['US', 20]]}
        elif body is not None:
            self.writes.append((url.path.rsplit('/', 1)[1], query['part'][0], body))
            if url.path.endswith('/channels'):
                parts = [k for k in body if k != 'id']
                if parts != query['part'][0].split(',') or len(parts) > 1:  # as YouTube's documentation says
                    raise HTTPError(request.full_url, 400, 'one part at a time', {}, io.BytesIO(b''))
                self.channel.update({k: body[k] for k in parts})
            else:
                item = self.items[body['id']]
                if query['part'][0] == 'status':
                    item['status'] = body['status']
                    return io.BytesIO(b'{}')
                keep = {k: v for k, v in item['snippet'].items() if k in seo_watch.READ_ONLY}
                item['snippet'] = {**body['snippet'], **keep}
                if 'localizations' in query['part'][0]:
                    item['localizations'] = body['localizations']
        elif url.path.endswith('/channels'):
            reply = {'items': [self.channel]}
        elif url.path.endswith('/playlistItems'):
            reply = {'items': [{'contentDetails': {'videoId': v}} for v in self.items]}
        elif url.path.endswith('/videos'):
            reply = {'items': [copy.deepcopy(self.items[v]) for v in query['id'][0].split(',') if v in self.items]}
        return io.BytesIO(json.dumps(reply).encode())

    def run_job(self, apply='', **env):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {'APPLY': apply, 'SEO_DRY_RUN': '', **env}), redirect_stdout(out):
            seo_watch.main()
        return out.getvalue()

    def first(self, plan):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / 'seo-first.json'
        path.write_text(json.dumps(plan), encoding='utf-8')
        patch = mock.patch.object(seo_watch, 'FIRST', path)
        patch.start()
        self.addCleanup(patch.stop)

    def card(self):
        cards = [s for s in self.sent if 'reply_markup' in s]
        return cards[-1]['reply_markup']['inline_keyboard'][0][0]['callback_data'].split(':')[1]


class Suggestions(Case):
    def test_public_video_changes_only_after_a_yes_and_keeps_everything_else(self):
        self.items['pub'] = video('pub')
        before = copy.deepcopy(self.items['pub'])
        self.run_job()
        self.assertEqual(self.writes, [])
        self.assertEqual(len(self.sent), 1)
        text, id_ = self.sent[0]['text'], self.card()
        for part in (before['snippet']['title'], GOOD['title'], GOOD['opening'], '1962 की कहानी।', GOOD['en']['title']):
            self.assertIn(part, text)
        self.assertEqual([b['callback_data'] for b in self.sent[0]['reply_markup']['inline_keyboard'][0]], [f'seoyes:{id_}', f'seono:{id_}'])
        self.run_job(id_)  # somebody starts the job by hand, but he has not said yes
        self.run_job()
        self.assertEqual(self.writes, [])
        self.memory[f'seo-s-{id_}']['answer'] = 'yes'
        self.run_job(id_)
        (kind, part, body), = self.writes
        self.assertEqual((kind, part), ('videos', 'snippet,localizations'))
        self.assertNotIn('status', body)
        self.assertEqual(body['snippet']['title'], GOOD['title'])
        self.assertTrue(body['snippet']['description'].endswith(FOOT))
        for key in ('categoryId', 'defaultLanguage', 'defaultAudioLanguage'):
            self.assertEqual(body['snippet'][key], before['snippet'][key])
        self.assertEqual(body['snippet']['tags'], before['snippet']['tags'] + ['alcatraz escape 1962'])
        self.assertEqual(body['localizations']['ta'], before['localizations']['ta'])
        self.assertEqual(body['localizations']['hi']['title'], GOOD['title'])
        self.assertIn('https://commons.wikimedia.org/x', body['localizations']['en']['description'])
        self.assertIn('SEO badal gaya', self.sent[-1]['text'])
        self.run_job(id_)
        self.assertEqual(len(self.writes), 1)  # once is enough
        self.run_job('undo')
        self.assertEqual({k: v for k, v in self.items['pub']['snippet'].items()}, before['snippet'])
        self.assertEqual(self.items['pub']['localizations'], before['localizations'])

    def test_a_yes_whose_run_was_dropped_is_done_by_the_next_round(self):
        self.items['pub'] = video('pub')
        self.run_job()
        self.memory[f'seo-s-{self.card()}']['answer'] = 'yes'
        self.run_job()
        self.assertEqual(len(self.writes), 1)

    def test_a_text_changed_by_hand_meanwhile_is_not_overwritten(self):
        self.items['pub'] = video('pub')
        self.run_job()
        self.memory[f'seo-s-{self.card()}']['answer'] = 'yes'
        self.items['pub']['snippet']['title'] = 'Mera apna naya title'
        self.run_job(self.card())
        self.assertEqual(self.writes, [])
        self.assertIn('SEO nahi badla', self.sent[-1]['text'])

    def test_no_is_never_asked_again(self):
        self.items['pub'] = video('pub')
        self.run_job()
        id_ = self.card()
        saved = self.memory[f'seo-s-{id_}']
        saved['answer'] = 'no'
        self.memory['seo-no'] = [{'id': id_, 'video': 'pub', 'phrase': saved['phrase'], 'title': saved['new']['title']}]
        self.run_job(id_)
        self.assertEqual(self.writes, [])
        for days in (1, 40):  # also after the 21 days of rest, and even if the notebook is lost
            if days == 40:
                self.memory.pop('seo-state')
            with mock.patch.object(seo_watch, 'clock', lambda d=days: NOW + dt.timedelta(days=d)):
                self.run_job()
        self.assertEqual(len([s for s in self.sent if 'reply_markup' in s]), 1)

    def test_young_good_and_recently_changed_videos_are_left_alone(self):
        self.items = {'young': video('young', days=6), 'good': video('good', views=9000), 'fine': video('fine', views=8000)}
        self.items['recent'] = video('recent')
        self.memory['seo-state'] = {'changed': {'recent': '2027-02-15'}}
        self.run_job()
        self.assertEqual((self.sent, self.writes, self.asked), ([], [], []))

    def test_videos_on_the_hide_list_get_no_card(self):
        self.items['pub'] = video('pub')
        self.first({'videos': [], 'hide': [{'id': 'pub', 'title': 'x'}]})
        self.run_job()
        self.assertEqual((self.sent, self.writes, self.asked), ([], [], []))

    def test_no_card_while_the_first_list_waits_for_his_answer(self):
        self.items['pub'] = video('pub')
        self.first({'videos': [{'id': 'pub', 'old_title': self.items['pub']['snippet']['title']}]})
        self.run_job()
        self.assertEqual(self.sent, [])

    def test_two_cards_and_two_ai_requests_a_day(self):
        self.items = {f'v{n}': video(f'v{n}') for n in range(6)}
        self.items['soon'] = video('soon', 'private', days=-2)
        self.answer = {'videos': [{**GOOD, 'id': f'v{n}'} for n in range(6)]}
        for _ in range(3):
            self.run_job()
        self.assertEqual(len([s for s in self.sent if 'reply_markup' in s]), 2)
        self.assertLessEqual(len(self.asked), 2)
        for _, options in self.asked:
            self.assertFalse({'ollama', 'openai', 'anthropic'} & set(options['only']))

    def test_invented_or_unreal_suggestions_never_reach_him(self):
        self.items['pub'] = video('pub')
        for bad in ({'title': 'Alcatraz escape 1962: 47 लोग कहाँ ग़ायब हुए?'}, {'phrase': 'jo kisi ne nahi likha'},
                    {'title': 'Alcatraz escape 1962 LIVE: क़ैदी कहाँ गए?'}, {'opening': ''}):
            self.memory.clear()
            self.answer = {'videos': [{**GOOD, **bad}]}
            self.run_job()
        self.answer, self.memory = RuntimeError('quota'), {}
        self.memory.clear()
        self.run_job()
        self.assertEqual((self.sent, self.writes), ([], []))


class Waiting(Case):
    def test_missing_texts_are_filled_but_the_shown_title_stays(self):
        self.items['soon'] = video('soon', 'private', days=-2, tags=['Alcatraz'])
        before = copy.deepcopy(self.items['soon'])
        self.answer = {'videos': [{'id': 'soon', 'title': 'Koi aur title jo usne nahi dekha', 'en': GOOD['en'],
                                   'tags': ['Alcatraz', 'jail break', 'alcatraz escape', 'frank morris', 'prison']}]}
        log = self.run_job()
        body = self.writes[0][2]
        self.assertEqual(body['snippet']['title'], before['snippet']['title'])
        self.assertEqual(len(body['snippet']['tags']), 5)
        self.assertEqual(body['localizations']['en']['title'], GOOD['en']['title'])
        self.assertIn('based on these public sources', body['localizations']['en']['description'])
        self.assertNotIn(before['snippet']['title'], log)  # the run log is public, this video is not
        self.assertIn('Aane wali 1 video', self.memory['seo-note']['line'])
        self.assertEqual(self.sent, [])  # nothing to decide, so no message
        self.run_job()
        self.assertEqual(len(self.writes), 1)

    def test_our_own_films_use_their_hand_written_english(self):
        packed = json.loads((Path(__file__).parents[1] / 'films/cyclops/film.json').read_text(encoding='utf-8'))['packed']
        self.items['film'] = video('film', 'private', days=-2, title=packed['title'], description=packed['description'])
        self.answer = RuntimeError('no AI today')
        self.run_job()
        self.assertEqual(self.items['film']['localizations']['en']['title'], packed['en']['title'])

    def test_a_broken_title_is_repaired_and_private_drafts_are_not_touched(self):
        self.items['soon'] = video('soon', 'private', days=-2, title='Alcatraz LIVE footage official')
        self.items['draft'] = video('draft', 'private', days=3)  # stopped by him: private without a publish time
        self.answer = {'videos': [{'id': 'soon', 'title': GOOD['title']}]}
        self.run_job()
        self.assertEqual([(w[2]['id'], w[2]['snippet']['title']) for w in self.writes], [('soon', GOOD['title'])])

    def test_a_video_that_goes_public_meanwhile_is_left(self):
        keeper = seo_watch.Keeper()
        for item in (video('pub'), video('due', 'private', days=0)):
            with self.assertRaises(seo_watch.Refused):
                keeper.write(item, {'title': 'x'})
        self.assertEqual(self.writes, [])


class FirstList(Case):
    PLAN = {'videos': [{'id': 'a', 'title': 'Naya title pehli list se aaya hai', 'description': f'Naya.\n\n{FOOT}', 'tags': ['ek', 'do tin'],
                        'en': {'title': 'English title', 'description': 'Short text.'}},
                       {'id': 'long', 'title': 'x' * 101}, {'id': 'gone', 'title': 'Ye video ab nahi hai'}],
            'channel': {'description_hi': 'नया', 'description_en': 'new', 'keywords': ['mystery in hindi', 'rahasya']},
            'hide': [{'id': 'hidden', 'title': 'Purani'}]}

    def test_apply_backup_and_undo(self):
        self.items = {n: video(n) for n in ('a', 'long', 'hidden')}
        before, channel = copy.deepcopy(self.items), copy.deepcopy(self.channel)
        self.first(self.PLAN)
        log = self.run_job('first')
        self.assertEqual([(w[2]['id'], w[1]) for w in self.writes],
                         [('a', 'snippet,localizations'), ('ME', 'brandingSettings'), ('ME', 'localizations')])
        self.assertNotIn('hidden', json.dumps(self.writes))
        self.assertIn('commons.wikimedia.org', self.writes[0][2]['localizations']['en']['description'])
        self.assertIn(before['a']['snippet']['title'], log)
        sent = {**self.writes[1][2], **self.writes[2][2]}
        self.assertEqual(sent['brandingSettings']['image'], channel['brandingSettings']['image'])
        self.assertEqual(sent['brandingSettings']['channel']['unsubscribedTrailer'], 'T')
        self.assertEqual(sent['brandingSettings']['channel']['keywords'], '"mystery in hindi" rahasya')
        self.assertEqual(sent['localizations'], {'fr': {'title': 'S', 'description': 'fr'}, 'en': {'title': 'Sourav Mahadev', 'description': 'new'}})
        self.assertIn('100 akshar', self.sent[-1]['text'])
        self.run_job('first')
        self.assertEqual(len(self.writes), 3)  # a second run finds nothing to change
        self.run_job('undo')
        self.assertEqual(self.items, before)
        now = self.channel['brandingSettings']['channel']
        self.assertEqual((now['description'], now['keywords'], now['country']), ('old', 'a b', 'IN'))
        self.assertEqual(self.channel['localizations'], channel['localizations'])
        self.run_job('undo')
        self.assertIn('nahi mila', self.sent[-1]['text'])

    def test_hide_makes_only_the_listed_videos_private(self):
        self.items.update(off=video('off', title='Sona gira'), other=video('other'), renamed=video('renamed', title='Naya naam'))
        self.first({'hide': [{'id': 'off', 'title': 'Sona gira'}, {'id': 'renamed', 'title': 'Purana'}]})
        self.run_job('hide')
        self.assertEqual({k: v['status']['privacyStatus'] for k, v in self.items.items()}, {'off': 'private', 'other': 'public', 'renamed': 'public'})
        self.assertTrue(self.items['off']['status']['embeddable'])
        self.assertEqual([w[1] for w in self.writes], ['status'])

    def test_a_backup_that_cannot_be_saved_stops_the_change(self):
        self.items = {'a': video('a')}
        self.first(self.PLAN)
        with mock.patch.object(seo_watch.worker_api, 'memory_put', side_effect=OSError('down')), self.assertRaises(OSError):
            self.run_job('first')
        self.assertEqual(self.writes, [])

    def test_the_real_list_fits_youtube(self):
        path = Path(seo_watch.__file__).resolve().parent.parent / 'fixes' / 'seo-first.json'
        if not path.exists():
            self.skipTest('no list yet')
        for item in json.loads(path.read_text(encoding='utf-8'))['videos']:
            self.assertEqual(seo_watch.too_long(item), [], item['id'])


class Limits(Case):
    def test_no_permission_is_told_once_then_quietly_waits(self):
        self.items['soon'] = video('soon', 'private', days=-2)
        self.answer = {'videos': [{**GOOD, 'id': 'soon'}]}
        self.error = (lambda url, body: body is not None, 403, '{"error": {"errors": [{"reason": "insufficientPermissions"}]}}')
        self.run_job()
        self.run_job()
        self.assertEqual(len(self.sent), 1)
        self.assertIn('/connect youtube', self.sent[0]['text'])

    def test_quota_and_our_own_ceiling_stop_the_day(self):
        self.items['pub'] = video('pub')
        self.memory['seo-state'] = {'date': '2027-03-01', 'units': seo_watch.UNITS_A_DAY, 'ai': 0, 'cards': 0}
        self.run_job()
        self.assertEqual((self.sent, self.writes), ([], []))
        self.assertLess(seo_watch.UNITS_A_DAY, 5000)

    def test_dry_run_changes_and_sends_nothing(self):
        self.items = {'pub': video('pub'), 'soon': video('soon', 'private', days=-2)}
        self.answer = {'videos': [GOOD, {**GOOD, 'id': 'soon'}]}
        self.run_job(SEO_DRY_RUN='1')
        self.assertEqual((self.sent, self.writes, self.memory), ([], [], {}))

    def test_note_has_words_and_countries_that_the_public_log_has_not(self):
        log = self.run_job()
        self.assertIn('"alcatraz ki kahani" (12)', self.memory['seo-note']['line'])
        self.assertIn('India 80%, America 20%', self.memory['seo-note']['line'])
        self.assertNotIn('alcatraz', log)

    def test_unknown_apply_is_refused(self):
        with self.assertRaises(SystemExit):
            self.run_job('first; rm')

    def test_tags_and_hashtags(self):
        self.assertLessEqual(sum(len(t) + 3 for t in seo_watch.clean_tags([f'ek lamba tag number {n}' * 2 for n in range(30)])), 480)
        many = seo_watch.fix_hashtags('Text\n\n' + ' '.join(f'#कहानी{n}' for n in range(20)), True)
        self.assertEqual(len(re.findall('#', many)), 15)
        self.assertIn('#Shorts', many)


class Upload(unittest.TestCase):
    def send(self, meta, refuse=False):
        bodies = []

        def web(request, timeout=0):
            if request.get_method() == 'PUT':
                return io.BytesIO(b'{"id": "new"}')
            bodies.append((request.full_url, json.loads(request.data)))
            if refuse and 'localizations' in bodies[-1][1]:
                raise HTTPError(request.full_url, 400, 'bad', {}, io.BytesIO(b''))
            reply = io.BytesIO(b'')
            reply.headers = {'Location': 'https://up'}
            return reply
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(publish, 'urlopen', web), redirect_stdout(io.StringIO()):
            path = Path(folder) / 'v.mp4'
            path.write_bytes(b'1')
            self.assertEqual(publish.upload(path, meta, 't'), 'new')
        return bodies

    def test_english_goes_along_within_the_limits(self):
        meta = {'title': 'T', 'description': 'D', 'en': {'title': 'E' * 150, 'description': 'e' * 6000}}
        (url, body), = self.send(meta)
        self.assertIn('part=snippet,status,localizations', url)
        self.assertEqual((len(body['localizations']['en']['title']), len(body['localizations']['en']['description'])), (100, 4900))
        self.assertEqual(body['snippet']['defaultLanguage'], 'hi')

    def test_a_long_hindi_description_keeps_its_last_lines(self):
        text = 'क' * 4000 + '\n\nPhoto: X (CC BY 4.0)\n#Shorts'
        (_, body), = self.send({'title': 'T', 'description': text})
        self.assertEqual(body['snippet']['description'], text)

    def test_without_or_with_refused_english_the_video_still_goes_up(self):
        (url, body), = self.send({'title': 'T', 'description': 'D'})
        self.assertTrue(url.endswith('part=snippet,status'))
        self.assertNotIn('localizations', body)
        tries = self.send({'title': 'T', 'description': 'D', 'en': {'title': 'E', 'description': 'e'}}, refuse=True)
        self.assertNotIn('localizations', tries[-1][1])

    def test_package_takes_true_english_only(self):
        base = {'titles': ['Alcatraz का सच: 3 क़ैदी कहाँ गए', 'b'], 'tags': ['a'], 'keyword': ''}
        for en, kept in ((GOOD['en'], True), (None, False), ('text', False), ({'title': 'The 4500 men', 'description': 'x'}, False)):
            with mock.patch.object(seo.ai, 'ask', return_value={**base, 'en': en}), mock.patch.object(seo, 'autocomplete', return_value=[]):
                packed = seo.package('Alcatraz 1962', 'T', 'D', [], {'facts': []}, True, log=lambda t: None)
            self.assertEqual('en' in packed, kept)

    def test_english_foot_keeps_credits_and_translates_every_note(self):
        credit = [{'title': 'Cell', 'credit': 'BOP', 'licence': 'CC BY 4.0', 'page': 'https://commons.wikimedia.org/x'}]
        for note in (make.pictures_note(None), make.pictures_note(credit), make.pictures_note(credit, drawn=True)):
            sources = '\n'.join(f'{n}. स्रोत {n}\n   https://example.org/{"x" * 200}{n}' for n in range(1, 40))
            text = seo.english_text('Story.', f'कहानी।\n\nKahani Ka Saboot | S\n\n📚 Sources\n{sources}\n\n{note}\n#Shorts')
            self.assertTrue(text.startswith('Story.\n\nKahani Ka Saboot'))
            self.assertNotIn('aawaz', text)
            self.assertTrue(text.endswith('#Shorts'))
            self.assertEqual('commons.wikimedia.org' in text, 'commons.wikimedia.org' in note)
            self.assertLessEqual(len(text), 4900)


if __name__ == '__main__':
    unittest.main()
