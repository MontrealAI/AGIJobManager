"""Regression checks for the separate TEST publisher's trust and retry boundaries."""
import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('publisher', Path(__file__).with_name('publish-sovereign-receipts-v1.py'))
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.head = 'c' * 40
        self.runs = [{'id': i, 'path': '.github/workflows/'+k+'.yml', 'event': 'pull_request',
                      'head_sha': self.head, 'conclusion': 'success'} for i, k in enumerate(sorted(publisher.CHECKS))]
        self.record = dict(tag_name=publisher.TAG, target_commitish=publisher.MAIN, prerelease=True,
                           name=publisher.TITLE, body=publisher.NOTES)

    def test_latest_exact_workflow_results(self):
        publisher.validate_runs(self.runs, self.head)
        for changed in ({'conclusion': 'failure'}, {'event': 'push'}, {'head_sha': '0'*40}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                publisher.validate_runs([dict(self.runs[0], **changed), *self.runs[1:]], self.head)
        with self.assertRaises(ValueError):
            publisher.validate_runs([*self.runs, dict(self.runs[0], id=999, conclusion='in_progress')], self.head)
        with self.assertRaises(ValueError):
            publisher.validate_runs(self.runs[:-1], self.head)

    def test_the_companion_cannot_claim_a_different_version_source_or_release(self):
        publisher.release_identity(self.record)
        for changed in ({'tag_name': 'v1.20.2'}, {'target_commitish': 'main'}, {'prerelease': False},
                        {'name': 'different'}, {'body': 'different'}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                publisher.release_identity(dict(self.record, **changed))

    def test_draft_resume_does_not_replace_or_tolerate_extra_bytes(self):
        expected = {'payload': (7, 'sha256:abc')}
        item = dict(name='payload', size=7, digest='sha256:abc', state='uploaded')
        self.assertEqual(publisher.inspect_assets([item], expected)['payload'], item)
        self.assertEqual(publisher.inspect_assets([], expected, complete=False), {})
        for items in ([], [item, item], [dict(item, digest='sha256:other')], [dict(item, size=8)],
                      [dict(item, state='starter')], [dict(item, name='extra')]):
            with self.subTest(items=items), self.assertRaises(ValueError):
                publisher.inspect_assets(items, expected)

    def test_manual_context_precedes_all_remote_mutations(self):
        env = {'GITHUB_REPOSITORY': publisher.REPO, 'GITHUB_EVENT_NAME': 'workflow_dispatch',
               'GITHUB_REF': 'refs/heads/main', 'GITHUB_WORKFLOW_REF': publisher.REPO+'/'+publisher.WORKFLOW+'@refs/heads/main',
               'PUBLISH_CONFIRMATION': 'PUBLISH_'+publisher.TAG}
        for changed in ({'GITHUB_EVENT_NAME': 'pull_request'}, {'GITHUB_REF': 'refs/heads/other'},
                        {'GITHUB_WORKFLOW_REF': 'untrusted'}, {'PUBLISH_CONFIRMATION': 'PUBLISH_v1.20.2'}):
            with self.subTest(changed=changed), patch.dict(os.environ, dict(env, **changed), clear=True), \
                    patch.object(publisher, 'api') as api, self.assertRaises(ValueError):
                publisher.authorize()
            api.assert_not_called()


if __name__ == '__main__':
    unittest.main()
