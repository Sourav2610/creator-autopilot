import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import ai  # noqa: E402


class FallbackChain(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {'GEMINI_API_KEY': 'g', 'GROQ_API_KEY': 'q'}, clear=True)
        self.env.start()
        self.sleep = mock.patch.object(ai.time, 'sleep', lambda _: None)
        self.sleep.start()

    def tearDown(self):
        self.env.stop()
        self.sleep.stop()

    def test_only_configured_providers_in_order(self):
        self.assertEqual(ai.available(), ['gemini', 'groq'])

    def test_falls_through_quota_errors_to_next_provider(self):
        calls = []

        def fake(provider, model, *rest):
            calls.append(provider)
            if provider == 'gemini':
                raise ai.ProviderError('HTTP 429: quota')
            return 'namaste'
        with mock.patch.object(ai, '_call', fake):
            self.assertEqual(ai.ask('hi', log=lambda _: None), 'namaste')
        self.assertEqual(calls[-1], 'groq')
        self.assertIn('gemini', calls)

    def test_feedback_reaches_retry_and_json_is_parsed(self):
        prompts = []

        def fake(provider, model, system, prompt, json_mode, key):
            prompts.append(prompt)
            return '```json\n{"title": "x"}\n```' if len(prompts) == 1 else 'Sure: {"title": "sahi"} done'
        check = lambda answer: [] if answer['title'] == 'sahi' else ['title must be sahi']
        with mock.patch.object(ai, '_call', fake):
            self.assertEqual(ai.ask('t', json_mode=True, check=check, log=lambda _: None), {'title': 'sahi'})
        self.assertIn('title must be sahi', prompts[1])

    def test_all_failed_raises(self):
        with mock.patch.object(ai, '_call', side_effect=ai.ProviderError('HTTP 500')):
            with self.assertRaises(RuntimeError):
                ai.ask('t', log=lambda _: None)

    def test_no_keys(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                ai.ask('t')


if __name__ == '__main__':
    unittest.main()
