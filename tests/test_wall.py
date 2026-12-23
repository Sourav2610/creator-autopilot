"""The evidence wall's promises: AI pictures are labelled, only free photos are used, no map shows India."""
import unittest

from core import wall
from youtube import make


def beat(words=14, **extra):
    return {'narration': ' '.join(['शब्द'] * words), 'big_word': 'सबूत', 'line': 'पेरिस, 1911', 'visual': 'a wide shot',
            'visual2': 'a close shot', **extra}


class Wall(unittest.TestCase):
    def test_ai_pictures_always_carry_the_label(self):
        picks = {'photos': [{'beat': 1, 'photo': 1, 'label': 'मोना लिसा'}], 'count': None}
        cells = wall.cells_for([beat(), beat(), beat(card=True, narration='')], picks)
        self.assertEqual([c['kind'] for c in cells], ['photo', 'ai', 'ai'])
        self.assertTrue(all(c['label'] == wall.AI_LABEL for c in cells if c['kind'] == 'ai'))

    def test_works_without_any_choices(self):
        cells = wall.cells_for([beat(), beat(8)], {})
        self.assertEqual([c['beat'] for c in cells], [1, 1, 2])

    def test_only_free_licences(self):
        for good in ('Public domain', 'CC0', 'CC BY 4.0', 'CC BY 2.0 de'):
            self.assertTrue(wall.FREE.match(good), good)
        for bad in ('CC BY-SA 4.0', 'CC BY-NC 2.0', 'CC BY-ND 4.0', 'Fair use', ''):
            self.assertFalse(wall.FREE.match(bad), bad)

    def test_no_map_with_india_or_a_wrong_place(self):
        world = [('Home', [[(-170, -80), (170, -80), (170, 80), (-170, 80)]])]
        quiet = lambda *_: None
        spot = lambda lat, lon: [{'name': 'x', 'label': 'x', 'lat': lat, 'lon': lon}]
        self.assertIsNone(wall.map_spec(spot(28.6, 77.2), world, lambda _: (28.6, 77.2), quiet))
        self.assertIsNone(wall.map_spec(spot(33.7, 73.0), world, lambda _: (33.7, 73.0), quiet))
        self.assertIsNone(wall.map_spec(spot(48.8, 2.3), world, lambda _: (33.6, -95.5), quiet))
        self.assertTrue(wall.map_spec(spot(48.8, 2.3), world, lambda _: (48.8, 2.3), quiet))

    def test_captions_follow_the_speech(self):
        text = wall.captions([{'start': 1.0, 'end': 3.0, 'vo': 'उस दिन सोमवार था... म्यूज़ियम बंद था।'}])
        self.assertIn('0:00:01.00', text)
        self.assertIn('0:00:03.00', text)
        self.assertEqual(text.count('Dialogue'), 2)

    def test_description_says_what_is_real(self):
        self.assertIn('asli tasveerein nahi', make.pictures_note(None))
        note = make.pictures_note([{'title': 'A', 'credit': 'B', 'licence': 'CC BY 4.0', 'page': 'https://x'}])
        self.assertIn('B (CC BY 4.0) https://x', note)


if __name__ == '__main__':
    unittest.main()
