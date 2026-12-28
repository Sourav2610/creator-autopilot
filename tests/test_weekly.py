import os
import unittest
from unittest import mock

from audit import weekly


class WeeklyReport(unittest.TestCase):
    def report(self, summary, topics):
        sent = []
        answer = {'summary': summary, 'rules': ['Short hook'], 'topics': topics, 'changes': [{'a': 'x'}]}
        with mock.patch.object(weekly, 'key_health', return_value=[]), \
                mock.patch.object(weekly, 'youtube_numbers', side_effect=RuntimeError('off')), \
                mock.patch.object(weekly, 'github_token_expiry', return_value=None), \
                mock.patch.object(weekly.policy, 'watch', return_value=([], [])), \
                mock.patch.object(weekly.research, 'trending', return_value=[]), \
                mock.patch.object(weekly.worker_api, 'memory_get', return_value={}), \
                mock.patch.object(weekly.worker_api, 'memory_put'), \
                mock.patch.object(weekly.worker_api, 'report'), \
                mock.patch.object(weekly.ai, 'ask', return_value=answer), \
                mock.patch.object(weekly.telegram, 'message', side_effect=sent.append):
            weekly.main()
        return sent[0]

    def test_plain_text_and_list_summary_both_reach_telegram(self):
        self.assertIn('ek', self.report('ek', ['t']))
        self.assertIn('ek\ndo', self.report(['ek', 'do'], ['t']))


if __name__ == '__main__':
    unittest.main()
