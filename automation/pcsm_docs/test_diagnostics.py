"""Failure diagnostics must remain useful without exposing credentials or markup."""
from contextlib import redirect_stderr, redirect_stdout
from email.message import Message
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import worker as w


class Diagnostics(unittest.TestCase):
    def test_github_write_failure_reports_only_sanitized_diagnostics(self):
        url = 'https://api.github.com/repos/percona/pcsm-docs/git/refs?private=private-query'
        headers = Message()
        headers['X-GitHub-Request-Id'] = '34AB:6789:TEST'
        headers['X-Accepted-GitHub-Permissions'] = 'contents=write,workflows=write'
        payload = io.BytesIO(json.dumps({'message': 'Workflow update rejected. runner-token ghs_example123 '
                                                   'https://user:password@example.org/path?q=secret-value\n'
                                                   '::warning::injected <script>alert(1)</script>',
                                        'errors': [{'message': 'private-draft-body'}]}).encode())
        error = HTTPError(url, 403, 'Forbidden', headers, payload)
        with patch.object(w, 'build_opener') as opener, patch.object(w, 'time') as clock, \
                patch.object(w, 'job_summary') as summary, redirect_stderr(io.StringIO()) as log:
            opener.return_value.open.side_effect = error
            with self.assertRaises(w.ApiError) as raised:
                w.api(url, 'runner-token', 'POST', {'body': 'private-request-body'})
            summary.assert_not_called()
            self.assertNotIn('git/refs', str(raised.exception))
            w.report_worker_failure(raised.exception)
        self.assertEqual(raised.exception.status, 403)
        self.assertTrue(payload.closed)
        opener.return_value.open.assert_called_once()
        clock.sleep.assert_not_called()
        for output in (log.getvalue(), summary.call_args.args[0]):
            self.assertIn('POST /repos/percona/pcsm-docs/git/refs returned HTTP 403', output)
            self.assertIn('34AB:6789:TEST', output)
            self.assertIn('contents=write,workflows=write', output)
            self.assertIn('Workflow update rejected.', output)
            for private in ('runner-token', 'ghs_example123', 'private-query', 'user:password',
                            'secret-value', 'private-draft-body', 'private-request-body'):
                self.assertNotIn(private, output)
        self.assertNotIn('::warning::', log.getvalue())
        self.assertIn('&lt;script&gt;', summary.call_args.args[0])

    def test_github_invalid_response_retains_the_endpoint_without_the_body(self):
        url = 'https://api.github.com/repos/percona/pcsm-docs/git/commits'
        for body in (b'<html>private page text</html>', b'{"message":"' + b'sensitive payload ' * 500 + b'"}'):
            with self.subTest(size=len(body)):
                error = HTTPError(url, 403, 'Forbidden', {}, io.BytesIO(body))
                details = w.github_error_diagnostic(url, 'POST', '', error)
                self.assertEqual(details, 'GitHub API POST /repos/percona/pcsm-docs/git/commits returned HTTP 403.')

    def test_jira_error_does_not_publish_github_diagnostics(self):
        url = 'https://perconadev.atlassian.net/rest/api/3/issue/PCSM-521'
        error = HTTPError(url, 403, 'Forbidden', {}, io.BytesIO(b'{"message":"private Jira response"}'))
        with patch.object(w, 'build_opener') as opener, patch.object(w, 'job_summary') as summary, \
                redirect_stderr(io.StringIO()) as log:
            opener.return_value.open.side_effect = error
            with self.assertRaises(w.ApiError) as raised:
                w.api(url, 'jira-token')
            w.report_worker_failure(raised.exception)
        self.assertEqual(raised.exception.github_diagnostic, '')
        self.assertNotIn('private Jira response', log.getvalue() + summary.call_args.args[0])

    def test_failed_command_preserves_page_error_and_status_in_log_and_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            summary = Path(directory) / 'summary.md'
            log = io.StringIO()
            script = "import sys; print('Building documentation'); sys.stderr.write('ERROR - docs/start.md: missing page target\\n'); sys.exit(12)"
            with patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(summary)}), redirect_stdout(log):
                with self.assertRaisesRegex(w.Blocked, r'MkDocs strict build failed \(exit 12\)'):
                    w.command([sys.executable, '-c', script], label='MkDocs strict build')
            for output in (log.getvalue(), summary.read_text()):
                self.assertIn('Building documentation', output)
                self.assertIn('docs/start.md: missing page target', output)
                self.assertIn('MkDocs strict build failed (exit 12)', output)

    def test_secrets_urls_and_markup_are_sanitized(self):
        raw = (b'\x1b[31mERROR\x1b[0m configured-secret\n'
               b'https://user:password@host/path?key=private-query\n'
               b'Authorization: Bearer unknown-token\n'
               b'</pre><script>alert(1)</script>\n::warning::injected\n##[warning]injected')
        with patch.dict(os.environ, {'GH_TOKEN': 'configured-secret'}), \
                patch.object(w, 'job_summary') as summary, redirect_stdout(io.StringIO()) as log:
            with self.assertRaises(w.Blocked):
                w.command_failure('Git clone', 'exit 1', stderr=raw)
        for output in (summary.call_args.args[0], log.getvalue()):
            for secret in ('configured-secret', 'user:password', 'private-query', 'unknown-token', '\x1b'):
                self.assertNotIn(secret, output)
            self.assertIn('ERROR', output)
            self.assertIn('[REDACTED]', output)
        self.assertIn('&lt;script&gt;', summary.call_args.args[0])
        self.assertNotIn('<script>', summary.call_args.args[0])
        self.assertNotIn('::warning::', log.getvalue())
        self.assertNotIn('##[warning]', log.getvalue())

    def test_redacts_before_truncation_and_bounds_both_streams(self):
        raw = 'x' * 6000 + 'boundary-secret' + 'y' * 3995
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'boundary-secret'}):
            cleaned = w.diagnostic_text(raw)
        self.assertTrue(cleaned.startswith('[Earlier output truncated]\n'))
        self.assertLess(len(cleaned), 4050)
        self.assertNotIn('secret', cleaned)
        with patch.object(w, 'job_summary') as summary, redirect_stdout(io.StringIO()) as log:
            with self.assertRaises(w.Blocked):
                w.command_failure('Docker image build', 'exit 1', b'x' * 20000, b'y' * 20000)
        self.assertLess(len(summary.call_args.args[0]), 8500)
        self.assertLess(len(log.getvalue()), 8500)

    def test_timeout_preserves_partial_output_without_command_arguments(self):
        error = subprocess.TimeoutExpired(['git', 'private-argument'], 600,
                                         output=b'Fetching repository', stderr=b'Connection stalled')
        with patch.object(w.subprocess, 'run', side_effect=error), \
                patch.object(w, 'job_summary') as summary, redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(w.Blocked, 'timed out'):
                w.command(['git', 'private-argument'], label='Git clone')
        self.assertIn('Fetching repository', summary.call_args.args[0])
        self.assertIn('Connection stalled', summary.call_args.args[0])
        self.assertNotIn('private-argument', summary.call_args.args[0])

    def test_start_failure_reports_tool_without_exception_arguments(self):
        with patch.object(w.subprocess, 'run', side_effect=FileNotFoundError(2, 'private-path')), \
                patch.object(w, 'job_summary') as summary, redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(w.Blocked, 'Docker image build failed'):
                w.command(['docker'], label='Docker image build')
        self.assertIn('OS error 2', summary.call_args.args[0])
        self.assertIn('No output captured', summary.call_args.args[0])
        self.assertNotIn('private-path', summary.call_args.args[0])

    def test_success_does_not_publish_captured_output(self):
        result = subprocess.CompletedProcess(['git'], 0, b'ordinary output', b'')
        with patch.object(w.subprocess, 'run', return_value=result), \
                patch.object(w, 'job_summary') as summary, redirect_stdout(io.StringIO()) as log:
            w.command(['git'], label='Git checkout')
        summary.assert_not_called()
        self.assertEqual(log.getvalue(), '')


if __name__ == '__main__':
    unittest.main()
