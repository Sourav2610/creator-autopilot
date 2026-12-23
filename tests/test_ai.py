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

    def test_prompt_too_long_for_a_provider_skips_it(self):
        room = ai.SETTINGS['ai']['max_prompt_chars']['groq']
        with mock.patch.dict(os.environ, {'GROQ_API_KEY': 'q', 'OPENROUTER_API_KEY': 'o'}, clear=True), \
                mock.patch.object(ai, '_call', lambda provider, *rest: provider):
            self.assertEqual(ai.ask('x' * room, log=lambda _: None), 'openrouter')
            self.assertEqual(ai.ask('x', log=lambda _: None), 'groq')
            self.assertEqual(ai.ask('x' * room, compact='x', log=lambda _: None), 'groq')

    def test_openrouter_daily_limit_rests_all_its_models(self):
        calls = []

        def fake(provider, model, *rest):
            calls.append(model)
            raise ai.ProviderError('HTTP 429: Rate limit exceeded: free-models-per-day')
        with mock.patch.dict(os.environ, {'OPENROUTER_API_KEY': 'o'}, clear=True), \
                mock.patch.dict(ai._RESTING, {}, clear=True), mock.patch.object(ai, '_call', fake):
            with self.assertRaises(RuntimeError):
                ai.ask('t', log=lambda _: None)
        self.assertEqual(len(calls), 1)

    def test_minute_limit_waits_and_asks_the_same_model_again(self):
        calls, slept = [], []

        def fake(provider, model, *rest):
            calls.append(model)
            if len(calls) <= 5:
                raise ai.ProviderError('HTTP 429: {"error":{"message":"Rate limit reached on tokens per minute (TPM): Limit '
                                       '8000, Used 7993. Please try again in ' + ('240ms' if len(calls) == 2 else '1m2.5s' if len(calls) == 3 else '17.06s')
                                       + '. Need more? Limits are met within a tier"}}')
            return 'ok'
        with mock.patch.dict(os.environ, {'GROQ_API_KEY': 'q'}, clear=True), \
                mock.patch.dict(ai._RESTING, {}, clear=True), mock.patch.object(ai, '_call', fake), \
                mock.patch.object(ai.time, 'sleep', slept.append):
            self.assertEqual(ai.ask('t', log=lambda _: None), 'ok')
        self.assertEqual((len(calls), len(set(calls))), (6, 1))
        self.assertEqual([round(s, 2) for s in slept[:3]], [19.06, 2.24, 64.5])

    def test_no_keys(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                ai.ask('t')


if __name__ == '__main__':
    unittest.main()


class Proofreading(unittest.TestCase):
    BEATS = [{'narration': f'राम और श्याम ने {1962 + n} की रात जेल से भाग निकला था और फिर कभी किसी को नहीं मिला', 'big_word': 'रात',
              'line': '', 'visual': 'A wide night shot of an island prison', 'mood': 'tension', 'sfx': 'none'} for n in range(6)]

    def run_with(self, by, edit):
        from youtube import script
        answer, asked = {'title': 'जेल', 'beats': [dict(b) for b in self.BEATS]}, []

        def ask(prompt, system='', check=None, **_):
            import json
            asked.append(prompt)
            lines = json.loads(prompt[prompt.rindex('{"lines"'):])['lines']
            reply = {'lines': [edit(t) for t in lines]}
            if check(reply):
                raise RuntimeError('rejected')
            return reply
        with mock.patch.dict(ai.answered, {'by': by}), mock.patch.object(ai, 'ask', ask):
            return script.polish(answer, 'short', None, log=lambda *_: None), asked

    def test_backup_script_is_corrected(self):
        done, _ = self.run_with('groq', lambda t: t.replace('श्याम ने', 'श्याम').replace('निकला था', 'निकले थे'))
        self.assertIn('श्याम 1962 की रात जेल से भाग निकले थे', done['beats'][0]['narration'])
        self.assertEqual(done['beats'][0]['visual'], self.BEATS[0]['visual'])

    def test_a_changed_number_keeps_the_original(self):
        done, _ = self.run_with('groq', lambda t: t.replace('1962', '1963'))
        self.assertEqual(done['beats'], self.BEATS)

    def test_gemini_script_is_left_alone(self):
        self.assertEqual(self.run_with('gemini', str)[1], [])


class OllamaSplit(unittest.TestCase):
    def test_chapter_is_written_in_two_local_calls(self):
        from youtube import script
        hindi = 'यह कहानी 1971 की उस रात की है जब समुद्र के नीचे एक पनडुब्बी अपने मिशन पर निकली और फिर कभी लौटकर नहीं आई। आज भी लोग पूछते हैं कि आखिर उस रात क्या हुआ था और सच कौन जानता है'
        beats = [{'narration': hindi.replace('1971', str(1971 + n)), 'big_word': 'रात', 'line': 'उस रात',
                  'mood': 'tension', 'sfx': 'riser', 'source': ''} for n in range(8)]
        calls = []

        def fake(model, system, prompt, ctx=8192):
            calls.append(model)
            if 'pictures' in prompt:
                return {'pictures': [{'visual': 'A wide night shot of a dark harbour, 1970s, cold light, 35mm lens',
                                      'visual2': 'Close-up of hands on an old brass submarine dial, low key light'}] * 8}
            return {'beats': [dict(b) for b in beats]}
        with mock.patch.dict(os.environ, {'OLLAMA_LOCAL': '1'}, clear=True), \
                mock.patch.object(ai, 'local_json', fake):
            answer = ai.ask('ignored', json_mode=True, check=lambda a: script.check_beats(a['beats'], 'chapter'),
                            repair=script.repair, local=script.local_chapter('Film: test', None), log=lambda *_: None)
        self.assertEqual(calls, ['gemma3:12b', 'gemma3:4b'])
        self.assertEqual(len(answer['beats']), 8)
        self.assertTrue(answer['beats'][0]['visual2'].startswith('Close-up'))


if __name__ == '__main__':
    unittest.main()
