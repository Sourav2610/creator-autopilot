"""The long 16:9 films: every part is complete and matches its script, and the parts add up to one film."""
import json
import re
import unittest
from unittest import mock

from core import film, long_film, wall

PARTS = sorted((p.parent.parent.name, int(p.parent.name[4:])) for p in long_film.HOME.glob('*/part*/film.json'))


class Parts(unittest.TestCase):
    def test_parts_are_complete(self):
        self.assertTrue(PARTS)
        for name, number in PARTS:
            with self.subTest(f'{name} {number}'):
                home, data, timing = long_film.part(name, number), long_film.spec(name, number), long_film.timing_of(name, number)
                script = json.loads((long_film.HOME / name / 'script.json').read_text(encoding='utf-8'))
                planned = next(p for p in script['parts'] if p['n'] == number)
                self.assertEqual(data['lines'], planned['lines'])
                self.assertEqual([s['vo'] for s in timing['segments']], [text for text, _ in data['lines']])
                frames = timing['total_duration'] * long_film.FPS
                self.assertAlmostEqual(frames, round(frames), places=3)
                for sound in ('mix.m4a', 'voice.m4a'):
                    self.assertGreater((home / 'audio' / sound).stat().st_size, 300_000)
                self.assertEqual((home / 'captions.ass').read_text(encoding='utf-8'), long_film.captions(timing, data.get('no_captions', ())))
                for photo in json.loads((home / 'photos.json').read_text(encoding='utf-8'))['photos']:
                    self.assertTrue((home / 'photos' / photo['file']).exists(), photo['file'])
                compile((home / 'scene.py').read_text(encoding='utf-8'), name, 'exec')
                self.assertGreaterEqual(len({s['url'] for s in data['sources']}), 2)
                for credit in data['credits']:
                    self.assertRegex(credit['page'], r'^https://')
                    self.assertTrue(wall.FREE.match(credit['licence']), credit)


class Timing(unittest.TestCase):
    def test_whole_frames(self):
        timing = long_film.whole_frames({'total_duration': 12.345})
        self.assertGreaterEqual(timing['total_duration'], 12.345 - 2.2 + long_film.TAIL)
        self.assertAlmostEqual(timing['total_duration'] * 30, round(timing['total_duration'] * 30), places=3)

    def test_pieces_cover_the_part_once(self):
        for seconds in (4.0, 30.0, 59.9, 123.3):
            cuts = long_film.pieces(seconds)
            self.assertEqual((cuts[0][0], cuts[-1][1]), (0, seconds))
            for (_, end), (start, _) in zip(cuts, cuts[1:]):
                self.assertEqual(end, start)
            self.assertLess(max(b - a for a, b in cuts), 2 * long_film.PIECE)

    def test_captions_are_wide_single_lines(self):
        words = [[f'शब्द{i}', i * 0.3, i * 0.3 + 0.3] for i in range(12)]
        text = long_film.captions({'total_duration': 5.0, 'segments': [{'id': 1, 'start': 0, 'end': 3.6, 'vo': '', 'words': words}]})
        self.assertIn('PlayResX: 1920\nPlayResY: 1080', text)
        self.assertNotRegex(text, r'[\x00-\x09\x0b-\x1f]')     # no escape such as \a or \b turned into a control character
        spoken = [re.sub(r'\{.*?\}', '', line.split(',,', 2)[-1]) for line in text.splitlines() if line.startswith('Dialogue: 1')]
        self.assertEqual(len(spoken), len(words))
        self.assertLessEqual(max(len(s.split(',')[-1]) for s in spoken), 40)
        self.assertNotIn('Dialogue: 1', long_film.captions({'total_duration': 5.0, 'segments': [{'id': 1, 'end': 3.6, 'words': words}]}, skip=(1,)))

    def test_a_caption_never_joins_two_sentences(self):
        vo = 'उनके पति की चिता जल चुकी है। ये आदमी ढोंगी है।'
        words = [[w.strip('।'), i, i + 1] for i, w in enumerate(vo.split())]
        lines = [' '.join(w[0] for w in line) for line in long_film.phrases({'vo': vo, 'words': words})]
        self.assertEqual(lines, ['उनके पति की चिता जल चुकी है', 'ये आदमी ढोंगी है'])
        for name, number in PARTS:
            for seg in long_film.timing_of(name, number)['segments']:
                self.assertEqual([w for line in long_film.phrases(seg) for w in line], seg['words'])


class Joining(unittest.TestCase):
    def test_merge_puts_everything_on_one_clock(self):
        timings = [{'total_duration': 10.0}, {'total_duration': 20.0}]
        cues = [[{'type': 'pop', 't': 1.0, 'gain': 1}], [{'type': 'boom', 't': 2.5, 'gain': 1}]]
        offsets, merged, moods, seconds = long_film.merge(timings, cues, [[(0, 'tension'), (4, 'past')], [(0, 'past'), (9, 'tension')]])
        self.assertEqual(offsets, [0.0, 10.0])
        self.assertEqual([c['t'] for c in merged], [1.0, 12.5])
        self.assertEqual(moods, [(0, 'tension'), (4, 'past'), (19.0, 'tension')])   # 'past' plays on over the join
        self.assertEqual(seconds, 30.0)
        self.assertEqual(cues[1][0]['t'], 2.5)

    def test_one_video_for_each_part(self):
        with self.assertRaises(ValueError):
            long_film.join('bhawal', 'out.mp4', ['a.mp4'], numbers=[1, 2])

    def test_a_video_of_the_wrong_length_is_refused(self):
        name, number = PARTS[0]
        with mock.patch('core.media.duration', return_value=3.0), mock.patch.object(long_film.shutil, 'rmtree'), \
                mock.patch.object(long_film.Path, 'mkdir'), self.assertRaises(RuntimeError):
            long_film.join(name, 'out.mp4', ['a.mp4'], numbers=[number], work='nowhere')

    def test_the_shorts_stay_tall(self):
        self.assertEqual(film.SIZE[1], '1080x1920')
        self.assertEqual(long_film.SIZE[1], '1920x1080')


if __name__ == '__main__':
    unittest.main()
