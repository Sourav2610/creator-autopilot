"""His own voice in the Shorts: used when it is there, never in the way when it is not, never in the public repository."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from core import film, own_film

NAME = 'alcatraz'


class OwnVoice(unittest.TestCase):
    def setUp(self):
        self.memory, self.folder = {}, Path(tempfile.mkdtemp())
        (self.folder / 'audio').mkdir()
        self.old = b'narrator'
        (self.folder / 'audio' / 'mix.m4a').write_bytes(self.old)
        (self.folder / 'audio' / 'timing.json').write_text('{"total_duration": 1}')
        (self.folder / 'captions.ass').write_text('old')
        spec = {**film.spec(NAME), 'own_voice': True}
        for patch in (mock.patch.object(own_film.worker_api, 'memory_put', lambda k, v, days=0: self.memory.__setitem__(k, v)),
                      mock.patch.object(own_film.worker_api, 'memory_get', lambda k: self.memory.get(k)),
                      mock.patch.object(film, 'spec', lambda name: spec)):
            patch.start()
            self.addCleanup(patch.stop)
        self.spec = spec

    def fetch(self):
        return own_film.fetch(NAME, self.folder, log=lambda text: None)

    def sound(self):
        return (self.folder / 'audio' / 'mix.m4a').read_bytes()

    def store(self):
        big = bytes(range(256)) * 4000  # over a megabyte in base64: several pieces
        (self.folder / 'audio' / 'mix.m4a').write_bytes(big)
        own_film.keep(NAME, self.folder)
        (self.folder / 'audio' / 'mix.m4a').write_bytes(self.old)
        return big

    def test_round_trip(self):
        big = self.store()
        self.assertGreater(len(self.memory), 3)
        self.assertTrue(all(len(v) <= 400_000 for v in self.memory.values() if isinstance(v, str)))
        self.assertTrue(self.fetch())
        self.assertEqual(self.sound(), big)

    def test_anything_missing_keeps_the_narrator(self):
        self.assertFalse(self.fetch())
        self.store()
        piece = self.memory.pop(f'voice:{NAME}:mix:1')
        self.assertFalse(self.fetch())
        self.memory[f'voice:{NAME}:mix:1'] = piece
        self.memory[f'voice:{NAME}']['texts'] = ['old words']
        self.assertFalse(self.fetch())
        self.assertEqual(self.sound(), self.old)

    def test_no_worker_or_no_wish(self):
        with mock.patch.object(own_film.worker_api, 'memory_get', side_effect=SystemExit('not set')):
            self.assertFalse(self.fetch())
        self.store()
        self.spec['own_voice'] = False
        self.assertFalse(self.fetch())
        self.assertEqual(self.sound(), self.old)

    def test_words_move_with_a_faster_reading(self):
        rng, rate = np.random.default_rng(1), own_film.RATE
        tones = [(rng.uniform(150, 900), rng.uniform(1200, 5000)) for _ in range(6)]

        def spoken(length):
            t = np.arange(int(rate * length)) / rate
            return np.concatenate([np.hanning(len(t)) * (np.sin(6.28 * a * t) + .5 * np.sin(6.28 * b * t)) for a, b in tones])
        words = [(str(i), i * .5, i * .5 + .45) for i in range(6)]
        for i, (_, start, end) in enumerate(own_film.fit(spoken(.5), words, spoken(.35))):
            self.assertAlmostEqual(start, i * .35, delta=0.08)
            self.assertGreater(end, start)

    def test_a_take_with_a_false_ending_is_not_picked(self):
        with mock.patch.dict('os.environ', {'RUNNER_TEMP': tempfile.gettempdir(), 'FILM': '', 'PART': '1/1', 'ONLY': ''}):
            from tools import voice_hindi_test as tool
        takes = [np.zeros(n) for n in (70, 116, 72, 68)]
        self.assertEqual(tool.pick(takes, [.80, .95, .85, .90], [.7, .9, .7, .3]), 2)

    def test_his_voice_is_not_in_the_repository(self):
        files = subprocess.run(['git', 'ls-files'], cwd=film.ROOT, capture_output=True, text=True).stdout.splitlines()
        self.assertEqual([f for f in files if Path(f).name.startswith('line_') and f.endswith(('.wav', '.mp3'))], [])


if __name__ == '__main__':
    unittest.main()
