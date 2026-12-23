"""Every reviewed script in packs/ must be loadable: right shape, SEO checks passed, not a sensitive topic."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools import load_packs  # noqa: E402


class Packs(unittest.TestCase):
    def test_all_load(self):
        for path in (ROOT / 'packs').glob('*.json'):
            plan = json.loads(path.read_text(encoding='utf-8'))
            ready = load_packs.packs(plan)
            self.assertEqual(len(ready), len(plan['parts']))
            self.assertTrue(ready[0][1]['beats'][-1].get('card'))
            self.assertFalse(ready[-1][1]['beats'][-1].get('card'))


if __name__ == '__main__':
    unittest.main()
