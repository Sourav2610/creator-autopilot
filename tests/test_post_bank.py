"""A week of Instagram pictures: which are wanted, what is kept, and that nothing is chosen before the start date."""
import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import post_bank as bank
from instagram import make as ig
from instagram import publish

DAY = dt.date(2027, 1, 10)


class Stock(unittest.TestCase):
    def start(self, date):
        return mock.patch.dict(ig.SETTINGS['instagram'], {'start_date': date}), mock.patch.dict(bank.SETTINGS['instagram'], {'start_date': date})

    def test_before_the_start_the_first_week_is_wanted_and_kept(self):
        a, b = self.start(None)
        with a, b, tempfile.TemporaryDirectory() as folder, mock.patch.object(bank, 'POSTS', Path(folder)):
            names = [w[0] for w in bank.wanted(DAY)]
            self.assertEqual(len(names), 14)
            self.assertEqual(names[:2], ['m00-0', 'm00-1'])
            for name in ('m00-0', 'm09-0', 'ig-2026-12-29-0', 'candidate_1'):
                (Path(folder) / f'{name}.jpg').write_text('x')
                (Path(folder) / f'{name}.json').write_text('{}')
            bank.clean(set(names))
            self.assertEqual({p.stem for p in Path(folder).glob('*.jpg')}, {'m00-0', 'm09-0'})
            self.assertIsNone(ig.moment_number(DAY))

    def test_after_the_start_days_use_the_pictures_in_order(self):
        a, b = self.start('2027-01-10')
        with a, b:
            self.assertEqual(bank.wanted(DAY)[0][0], 'm00-0')
            self.assertEqual(ig.day_plan({'id': 'x', 'date': '2027-01-12'})[1]['stock'], 'm02')
            self.assertEqual(ig.day_plan({'id': 'x', 'date': '2027-01-13'})[1]['stock'], 'fest-2027-01-13')  # Lohri
            self.assertTrue(ig.first_round(DAY))
            self.assertFalse(ig.first_round(DAY + dt.timedelta(days=len(ig.MOMENTS))))

    def test_every_moment_is_complete_and_nobody_just_stands(self):
        for moment in ig.MOMENTS:
            for key in ('theme', 'outfit', 'place', 'doing', 'story_doing', 'frame', 'caption', 'line', 'alt', 'hashtags'):
                self.assertTrue(moment.get(key), key)
            self.assertNotIn('standing', moment['doing'].lower())
            tags = moment['hashtags'].split()
            self.assertTrue(3 <= len(tags) <= ig.MAX_HASHTAGS, tags)
            self.assertEqual(len(tags), len(set(tags)))
            self.assertNotIn('#', moment['caption'])  # they would count towards Instagram's limit too
            self.assertLessEqual(len(moment['alt']), 150)
            self.assertRegex(moment['alt'], r'^[\u0900-\u097F ,\-]+$')


class Hashtags(unittest.TestCase):
    def test_never_more_than_the_limit_even_when_the_ai_adds_its_own(self):
        text = ig.with_hashtags('चाय की टपरी #chai #चाय\nसुकून ☕', ['#chai', 'chai', 'desi life', 'a', 'b', 'c', 'd'])
        self.assertEqual(text, 'चाय की टपरी\nसुकून ☕\n\n#chai #desilife #a #b #c')


class AltText(unittest.TestCase):
    def sent(self, **extra):
        """The fields of each container a photo job would create; nothing leaves the machine."""
        with tempfile.TemporaryDirectory() as folder:
            meta = {'type': 'photo', 'owner_face': True, 'caption': 'c', **extra}
            (Path(folder) / 'meta.json').write_text(json.dumps(meta), encoding='utf-8')
            (Path(folder) / 'story.jpg').write_text('x')
            with mock.patch.object(publish, 'IN', Path(folder)), mock.patch.object(publish, 'worker_api'), \
                    mock.patch.object(publish, 'call', return_value={}), \
                    mock.patch.object(publish, 'post', return_value='1') as post, \
                    mock.patch.dict(os.environ, {'JOB': 'x', 'IG_USER_ID': '1'}):
                publish.main()
        return [c.kwargs for c in post.call_args_list]

    def test_only_the_feed_photo_gets_the_alt_text(self):
        feed, story = self.sent(alt='एक दीया')
        self.assertEqual(feed['alt_text'], 'एक दीया')
        self.assertNotIn('alt_text', story)

    def test_a_photo_without_alt_text_is_posted_as_before(self):
        self.assertNotIn('alt_text', self.sent()[0])


if __name__ == '__main__':
    unittest.main()
