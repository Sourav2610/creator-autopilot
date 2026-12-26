"""Every hand-made film in films/ is complete, honest and ready for YouTube before its day comes."""
import datetime as dt
import json
import re
import unittest
from unittest import mock

from core import film
from youtube import make, seo

NAMES = sorted(p.parent.name for p in film.FILMS.glob('*/film.json'))


class Films(unittest.TestCase):
    def test_films_are_complete(self):
        self.assertTrue(NAMES)
        for name in NAMES:
            with self.subTest(name):
                home, data = film.FILMS / name, film.spec(name)
                timing = json.loads((home / 'audio' / 'timing.json').read_text(encoding='utf-8'))
                self.assertEqual([s['vo'] for s in timing['segments']], [text for text, _ in data['lines']])
                self.assertLess(timing['total_duration'], 120)
                self.assertGreater((home / 'audio' / 'mix.m4a').stat().st_size, 300_000)
                self.assertIn('Dialogue:', (home / 'captions.ass').read_text(encoding='utf-8'))
                for photo in json.loads((home / 'photos.json').read_text(encoding='utf-8'))['photos']:
                    self.assertTrue((home / 'photos' / photo['file']).exists(), photo['file'])
                compile((home / 'scene.py').read_text(encoding='utf-8'), name, 'exec')

    def test_youtube_text_and_sources(self):
        for name in NAMES:
            with self.subTest(name):
                data = film.spec(name)
                packed = {**data['packed'], 'description': data['packed']['description'] + ' #Shorts'}
                self.assertEqual(seo.check(packed, True), [])
                self.assertGreaterEqual(len({s['url'] for s in data['sources']}), 2)
                self.assertTrue(data['credits'])
                for credit in data['credits']:
                    self.assertRegex(credit['page'], r'^https://')
                    from core import wall
                    self.assertTrue(wall.FREE.match(credit['licence']), credit)

    def test_schedule_names_real_films_once(self):
        plan = json.loads((film.FILMS / 'schedule.json').read_text(encoding='utf-8'))
        self.assertEqual(len(plan), len(set(plan.values())))
        for date, name in plan.items():
            dt.date.fromisoformat(date)
            self.assertIn(name, NAMES)

    def test_queue_holds_every_film_once_and_wins_over_the_calendar(self):
        queue = make.SETTINGS['youtube']['films']
        self.assertEqual(sorted(queue), NAMES)
        self.assertEqual(film.scheduled({'id': 'yt-2027-01-03-0', 'kind': 'short', 'story': 'C', 'film': queue[-1]}), queue[-1])

    def test_only_the_planned_day_gets_the_film(self):
        with mock.patch.object(film.json, 'loads', return_value={'2027-01-03': NAMES[0]}):
            slot = {'platform': 'youtube', 'kind': 'short', 'story': 'C', 'id': 'yt-2027-01-03-0'}
            self.assertEqual(film.scheduled(slot), NAMES[0])
            for other in ({'id': 'yt-2027-01-04-0'}, {'id': 'yt-2027-01-03-1'}, {'kind': 'long'}, {'platform': 'instagram'},
                          {'story': None, 'topic': 'owner asked for this'}):
                self.assertIsNone(film.scheduled({**slot, **other}))

    def test_description_does_not_claim_ai_pictures(self):
        note = make.pictures_note(film.spec(NAMES[0])['credits'], drawn=True)
        self.assertNotIn('AI', note)
        self.assertTrue(re.search('synthetic', note))


if __name__ == '__main__':
    unittest.main()
