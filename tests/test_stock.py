import datetime as dt
import unittest
from unittest import mock

from core import bank, cinema
from youtube import make, publish, radar, script

NOW = dt.datetime(2026, 12, 23, 10, 0, tzinfo=dt.timezone.utc)


class Stock(unittest.TestCase):
    def test_future_videos_are_scheduled_and_due_ones_go_public(self):
        self.assertEqual(publish.publish_time({'publish_at': '2026-12-25T13:30:00.000Z'}, NOW), '2026-12-25T13:30:00Z')
        self.assertIsNone(publish.publish_time({'publish_at': '2026-12-23T10:05:00.000Z'}, NOW))
        self.assertIsNone(publish.publish_time({}, NOW))

    def test_film_script_goes_on_where_it_stopped(self):
        outline = {'title': 'T', 'description': 'D', 'tags': [], 'chapters': [{'heading': f'H{n}', 'covers': f'C{n}'} for n in range(5)]}
        asked, kept = [], {}

        def ask(prompt, *args, **kwargs):
            asked.append(prompt)
            return outline if prompt.startswith('Plan') else {'beats': [{'narration': str(len(asked))}]}
        with mock.patch.object(script.ai, 'ask', ask), mock.patch.dict(script.ai.answered, {'by': 'gemini'}):
            for _ in range(2):
                with self.assertRaises(script.Unfinished):
                    script.long_film('x', 'm', done=kept.get('film'), save=lambda f: kept.update(film=f), limit=2)
            film = script.long_film('x', 'm', done=kept['film'], save=lambda f: kept.update(film=f), limit=2)
        self.assertEqual([c['heading'] for c in film['chapters']], ['H0', 'H1', 'H2', 'H3', 'H4'])
        self.assertEqual(len(asked), 6)  # one plan and five chapters: nothing was written twice

    def test_bank_writes_shorts_before_films_and_respects_the_start_date(self):
        with mock.patch.object(bank, 'now', lambda: dt.datetime(2027, 1, 8, 9, 0)), \
                mock.patch.dict(bank.SETTINGS['youtube'], only_films=False):
            slots = [s for s in bank.slots(10) if s['platform'] == 'youtube']
        self.assertEqual([s['id'] for s in slots if s['kind'] != 'short'], ['yt-2027-01-17-1'])
        self.assertEqual(slots[-1]['kind'], 'long')

    def test_with_only_films_the_bank_writes_no_youtube_scripts(self):
        with mock.patch.dict(bank.SETTINGS['youtube'], only_films=True):
            self.assertEqual([s for s in bank.slots(10) if s['platform'] == 'youtube'], [])

    def test_shorts_promise_a_film_only_when_one_is_planned(self):
        with mock.patch.dict(make.SETTINGS['youtube'], only_films=True):
            self.assertIsNone(make.full_film_slot({'story': 'C', 'date': '2027-01-17'}))
        with mock.patch.dict(make.SETTINGS['youtube'], only_films=False):
            self.assertIsNone(make.full_film_slot({'story': 'C', 'date': '2026-12-27'}))
            self.assertIn('17 Jan', make.full_film_slot({'story': 'C', 'date': '2027-01-17'})['en'])

    def test_short_title_is_whole_and_cannot_break_the_subtitle_file(self):
        text = cinema.title_script('Epstein Files: {Court}\\N Records का सच क्या है?').splitlines()[-1]
        self.assertTrue(text.endswith('Epstein Files: CourtN Records का सच क्या है?'), text)
        self.assertEqual(text.count('{'), 1)

    def test_schedule_never_picks_a_sensitive_topic(self):
        self.assertTrue(radar.sensitive('Mumbai terror attack'))
        self.assertFalse(radar.sensitive('Merstham Tunnel Mystery'))


if __name__ == '__main__':
    unittest.main()
