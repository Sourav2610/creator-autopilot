"""The first words of a line in the owner's voice must survive the trimming of clicks."""
import unittest

import numpy as np

from core.owner_voice import clean_edges

RATE = 24000


def sound(*pieces):
    """Seconds of tone (positive) and quiet (negative), one after another."""
    return np.concatenate([0.5 * np.sin(np.arange(int(abs(s) * RATE)) * 0.06) * (s > 0) for s in pieces]).astype(np.float32)


class Edges(unittest.TestCase):
    def test_short_first_sounds_stay(self):
        audio = sound(-0.3, 0.1, -0.08, 0.09, -0.06, 0.1, -0.05, 0.6, -0.3)  # "aap-ko kya ..." : every sound under 120 ms
        self.assertGreater(len(clean_edges(audio)) / RATE, 1.05)

    def test_a_click_goes(self):
        audio = sound(-0.1, 0.03, -0.4, 0.8, -0.3)
        self.assertLess(len(clean_edges(audio)) / RATE, 1.1)

    def test_quiet_only_does_not_fail(self):
        self.assertEqual(len(clean_edges(np.zeros(RATE, np.float32))) > 0, True)


if __name__ == '__main__':
    unittest.main()
