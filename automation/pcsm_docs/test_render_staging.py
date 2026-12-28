import io
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import render_staging as staging


A, B, C = ('a' * 40, 'b' * 40, 'c' * 40)
MESSAGE = f'Build preview\n\n1.2 source {A}\n1.3 sources {B} and {C}\n'
URL = 'https://pcsm-version-staging.onrender.com/' + staging.PREFIX + '/'
BODY = staging.AUTOMATION_PR_MARKER + '\nMy introduction.'


def draft(sha=B, body=BODY):
    return {'state': 'open', 'head': {'sha': sha, 'repo': {'full_name': staging.REPO}},
            'user': {'login': 'percona-pcsm-docs-automation[bot]'}, 'body': body}


@patch.dict(os.environ, PCSM_RENDER_STAGING_URL=URL, GITHUB_RUN_ID='101',
            GITHUB_REF='refs/heads/main', GITHUB_REPOSITORY=staging.REPO,
            REVISION=A, PAGES='103', FALLBACK='1', DRAFTS='', RELEASE_SHA=B,
            PREVIOUS_SHA=A)
class StagingTests(unittest.TestCase):
    @patch.object(staging.time, 'monotonic')
    def test_retry_window_starts_only_after_a_failure(self, now):
        now.return_value = 0
        deadline = staging.retry_window()
        now.assert_not_called()
        now.return_value = 150
        self.assertEqual(deadline(), 270)
        now.return_value = 195
        self.assertEqual(deadline(), 270)

    @patch.object(staging.time, 'sleep')
    @patch.object(staging, 'build_opener')
    def test_file_ready_after_marker(self, opener, sleep):
        fetch = opener.return_value.open
        path = '1.3.0/css/design.css'
        fetch.side_effect = [HTTPError(URL + path, 404, 'Missing', {}, None),
                             io.BytesIO(b'expected')]
        data = staging.read_staged_file(URL, path, 9, staging.retry_window())
        self.assertEqual(data, b'expected')
        self.assertEqual(fetch.call_count, 2)
        sleep.assert_called_once_with(3)

    @patch.object(staging.time, 'sleep')
    @patch.object(staging, 'build_opener')
    def test_persistent_missing_file_has_bounded_retries_and_path(self, opener, sleep):
        fetch = opener.return_value.open
        path = 'latest/about-docs.html'
        fetch.side_effect = HTTPError(URL + path, 404, 'Missing', {}, None)
        with self.assertRaisesRegex(RuntimeError, 'HTTP 404 for latest/about-docs.html'):
            staging.read_staged_file(URL, path, 10, staging.retry_window())
        self.assertEqual(fetch.call_count, 5)
        self.assertEqual(sleep.call_count, 4)

    @patch.object(staging.time, 'sleep')
    @patch.object(staging, 'build_opener')
    def test_non_retryable_or_expired_request_fails_immediately(self, opener, sleep):
        for status, remaining in ((403, 120), (302, 120), (503, 0)):
            opener.return_value.open.side_effect = HTTPError(URL, status, 'Failed', {}, None)
            with self.assertRaisesRegex(RuntimeError, f'HTTP {status} for index.html'):
                staging.read_staged_file(URL, 'index.html', 10, lambda: staging.time.monotonic() + remaining)
        sleep.assert_not_called()

    def test_combined_preview_links_and_measured_results(self):
        slots = staging.sources(MESSAGE)
        self.assertEqual(slots, {'1.2.0': [A], '1.3.0': [B, C]})
        report = staging.result(slots, 'previous', 103, False)
        for part in (URL + '1.2.0/', URL + '1.3.0/', '103 pages', 'opens 1.2', '/actions/runs/101'):
            self.assertIn(part, report)
        self.assertNotIn('fallback', report)
        self.assertIn('fallback', staging.result(slots, 'release', 103, True))
        with self.assertRaises(ValueError):
            staging.sources(MESSAGE.replace(A, 'main'))

    def test_reject_production_and_untrusted_hosts(self):
        for url in ('https://docs.percona.com/', URL.replace('https:', 'http:'),
                    URL.replace('.com', '.com.evil.example'), URL + '?ref=1'):
            with patch.dict(os.environ, PCSM_RENDER_STAGING_URL=url), self.assertRaises(ValueError):
                staging.staging_url()

    def test_only_replace_our_section(self):
        first = staging.updated_body(draft(), B, 'First') + '\nReviewer note.'
        second = staging.updated_body(draft(body=first), B, 'Second')
        self.assertEqual(second, first.replace('First', 'Second'))
        self.assertEqual(staging.updated_body(draft(body=second), B, 'Second'), second)
        manual = BODY + '\n### Render staging · custom\nManual check.'
        self.assertEqual(staging.updated_body(draft(body=manual), B, 'Test'), manual)
        with self.assertRaises(ValueError):
            staging.updated_body(draft(body=BODY + staging.START), B, 'Test')

    def test_skip_nonmatching_prs(self):
        for pr in (draft(C), draft(body='User PR'), dict(draft(), state='closed'),
                   dict(draft(), user={'login': 'someone'}), dict(draft(), head={'sha': B, 'repo': None})):
            self.assertEqual(staging.updated_body(pr, B, 'Test'), pr['body'])

    @patch.object(staging, 'check')
    @patch.object(staging, 'compare_snapshot')
    @patch.object(staging, 'git', side_effect=[A, MESSAGE])
    def test_wrong_commit_never_gets_a_pass(self, git, compare, check):
        with patch.dict(os.environ, RELEASE_SHA='d' * 40):
            staging.verify()
        compare.assert_not_called()
        check.assert_not_called()

    @patch.object(staging, 'check', side_effect=RuntimeError('Chrome failed'))
    @patch.object(staging, 'compare_snapshot', return_value=103)
    @patch.object(staging, 'git', side_effect=[A, MESSAGE])
    @patch.object(staging, 'job_summary')
    def test_failed_browser_does_not_emit_results(self, summary, git, compare, check):
        with self.assertRaises(RuntimeError):
            staging.verify()
        summary.assert_not_called()

    @patch.object(staging, 'gh')
    def test_recheck_snapshot_and_pr_head_before_write(self, api):
        api.side_effect = [{'sha': A, 'commit': {'message': MESSAGE}}, [{'number': 8}, {'number': 9}],
                           draft(C), draft(), {}]
        staging.publish()
        writes = [call.args for call in api.call_args_list if 'PATCH' in call.args]
        self.assertEqual(len(writes), 1)
        self.assertEqual(writes[0][:2], ('pulls/9', 'PATCH'))
        self.assertIn('103 pages', writes[0][2]['body'])
        self.assertIn(B[:12], writes[0][2]['body'])
        api.side_effect = [{'sha': C}]
        with self.assertRaises(ValueError):
            staging.publish()

    @patch.object(staging, 'gh')
    def test_branch_preview_is_read_only(self, api):
        with patch.dict(os.environ, GITHUB_REF='refs/heads/review'), self.assertRaises(ValueError):
            staging.publish()
        api.assert_not_called()
        workflow = (Path(__file__).parents[2] / '.github/workflows/render-staging.yml').read_text()
        self.assertIn("github.ref == 'refs/heads/main' && needs.verify.outputs.revision != ''", workflow)
        self.assertNotIn('pull-requests: write', workflow.split('\n  report:')[0])

    def test_ignore_metadata_but_require_page_content(self):
        self.assertEqual(staging.page_content(b'<head>staging</head><main>Test</main>'), b'<main>Test</main>')
        with self.assertRaises(ValueError):
            staging.page_content(b'<title>Missing</title>')
