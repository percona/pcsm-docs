"""Manual dispatch, read-only Jira and fresh-draft publication contracts."""
from contextlib import ExitStack
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import worker as w


class ManualRegeneration(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.dict(os.environ, {
            'PCSM_MODE': 'regenerate', 'GITHUB_EVENT_NAME': 'workflow_dispatch',
            'GITHUB_REPOSITORY': w.REPO, 'GITHUB_REF': 'refs/heads/main', 'GITHUB_RUN_ID': '100',
            'PCSM_EVENT_JSON': '{}', 'PCSM_ISSUE_KEY': 'PCSM-522', 'PCSM_TESTED_VERSION': '1.2.0',
            'PCSM_BOARD_FILTER_ID': '10', 'PCSM_DOCS_ENABLED': 'true',
            'PCSM_DOCS_MODEL': 'fixture', 'OPENAI_API_KEY': 'fixture',
        }, clear=True))
        self.event = w.regeneration_request()
        self.issue = {'id': '42', 'key': 'PCSM-522', 'fields': {
            'status': {'id': '10043'}, 'customfield_10066': {'value': 'Yes'},
            'summary': '[Doc] Correct examples', 'fixVersions': [{'name': '1.3.0'}],
            'description': {'type': 'doc', 'content': [{'type': 'text', 'text': 'Run locally with PCSM v1.2.0'}]},
        }}

    def jira(self, path, method='GET', body=None):
        if path.endswith('/configuration') and method == 'GET':
            return {'filter': {'id': 10}}
        if path.endswith('/search/jql') and method == 'POST':
            self.assertIn('key = PCSM-522', body['jql'])
            return {'issues': [self.issue]}
        self.fail(f'Unexpected Jira operation {method} {path}')

    def test_reject_untrusted_dispatch_and_mixed_inputs(self):
        for key, value in [('GITHUB_REF', 'refs/heads/topic'), ('GITHUB_EVENT_NAME', 'pull_request'),
                           ('GITHUB_REPOSITORY', 'unrelated/docs'), ('PCSM_ISSUE_KEY', 'PCSM-1 OR key = X'),
                           ('PCSM_TESTED_VERSION', '1.2'), ('PCSM_EVENT_JSON', '{"issue_key":"PCSM-2"}')]:
            with self.subTest(key=key), patch.dict(os.environ, {key: value}), self.assertRaises(w.Blocked):
                w.regeneration_request()
        with patch.dict(os.environ, {'PCSM_MODE': 'process'}), self.assertRaises(w.Blocked):
            w.validate_request(self.event)
        with self.assertRaises(w.Blocked):
            w.validate_request(self.event | {'tested_version': '1.3.0'})

    def test_ticket_and_evidence_guards(self):
        for field, value in [('status', {'id': '10042'}), ('customfield_10066', {'value': 'No'}),
                             ('issuetype', {'subtask': True}), ('description', 'PCSM v1.2.01'),
                             ('description', 'PCSM v1.3.0'), ('fixVersions', [])]:
            with self.subTest(field=field), patch.dict(self.issue['fields'], {field: value}), \
                    patch.object(w, 'jira', side_effect=self.jira), patch.object(w, 'gh') as github:
                with self.assertRaises(w.Blocked):
                    w.verify(self.event)
                github.assert_not_called()

    def test_no_jira_mutations_or_release_branch_bootstrap(self):
        with patch.object(w, 'api') as api:
            with self.assertRaises(w.Blocked):
                w.jira('/rest/api/3/issue/PCSM-522/remotelink', 'POST', {})
            api.assert_not_called()
        self.issue['fields']['labels'] = [w.CREATE_RELEASE_BRANCH_LABEL]
        with patch.object(w, 'jira', side_effect=self.jira), \
                patch.object(w, 'gh', side_effect=w.ApiError(404)) as github:
            with self.assertRaises(w.Blocked):
                w.verify(self.event, release_branch_mode='create')
            github.assert_called_once_with('branches/1.3.0')

    def test_compact_pr_preserves_the_full_draft_report(self):
        url = 'https://github.com/user-attachments/files/101/pcsm-test.txt'
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
                'PCSM_TEST_RESULTS_URL': url, 'PCSM_REPORT_DIR': directory,
                'GITHUB_STEP_SUMMARY': directory + '/summary'}), \
                patch.object(w, 'jira', side_effect=self.jira), \
                patch.object(w, 'gh', return_value={'commit': {'sha': 'base'}}):
            info = w.verify(w.regeneration_request())
            proposal = {'summary': 'Correct the login example.\n\nLong change log.',
                        'claims': [{'claim': f'Claim {i} | detail', 'locator': 'Description',
                                    'source': w.SITE + '/browse/PCSM-522'} for i in range(15)],
                        'clarifications': [f'Question {i}?' for i in range(5)]}
            for sha in ('a' * 40, 'b' * 40):
                body = w.draft_body(info, proposal, sha)
                self.assertIn(url, body)
                self.assertIn('No product tests rerun', body)
                self.assertIn('/actions/runs/100', body)
                self.assertIn(r'Claim 2 \| detail', body)
                self.assertIn('Question 1?', body)
                self.assertLess(len(body), 1200)
                report = (Path(directory) / f'draft-{sha[:12]}.md').read_text()
                self.assertIn(report.strip(), (Path(directory) / 'summary').read_text())
                for detail in ('Claim 14', 'Long change log.', 'Question 4?', 'quality scorecard',
                               '/commit/' + sha, '95%', '80%'):
                    self.assertNotIn(detail, body)
                    self.assertIn(detail, report)

    def test_reject_external_or_malformed_report_urls(self):
        prefix = 'https://github.com/user-attachments/files/123/'
        for url in ('https://example.org/test.txt', prefix + '../test.log', prefix + 'a.exe',
                    prefix + 'x.txt?token=123', prefix + 'a.txt) [other](test.pdf'):
            with self.subTest(url=url), patch.dict(os.environ, {'PCSM_TEST_RESULTS_URL': url}):
                with self.assertRaisesRegex(w.Blocked, 'attachment'):
                    w.regeneration_request()

    def test_evidence_changed_before_publication(self):
        with patch.object(w, 'jira', side_effect=self.jira), \
                patch.object(w, 'gh', return_value={'commit': {'sha': 'base'}}):
            info = w.verify(self.event)
            self.issue['fields']['description'] = 'PCSM v1.2.0 updated findings'
            with self.assertRaisesRegex(w.Blocked, 'changed'):
                w.recheck_request(info, self.event)

    def test_new_dispatch_creates_one_independent_pr_and_retry_is_idempotent(self):
        state = Mock(key='fixture', data={'status': 'new', 'stages': {}})
        proposal = {'summary': 'Correct examples', 'claims': [], 'clarifications': []}
        changes = {'docs/test.md': 'Verified example'}
        created = []

        def github(path, method='GET', body=None):
            if (path, method) == ('branches/1.3.0', 'GET'):
                return {'commit': {'sha': 'base'}}
            if (path, method) == ('git/refs', 'POST'):
                self.assertTrue(body['ref'].startswith('refs/heads/automation/pcsm-522-'))
                return {}
            if (path, method) == ('pulls', 'POST'):
                created.append(body)
                return {'number': 200}
            if (path, method) == ('pulls/200', 'GET'):
                return {'draft': True, 'number': 200, 'base': {'ref': '1.3.0'},
                        'head': {'ref': created[0]['head'], 'sha': 'new'},
                        'html_url': 'https://github.com/percona/pcsm-docs/pull/200'}
            self.fail(f'Unexpected GitHub operation {method} {path}')

        for name in ('ensure_state_branch', 'acquire_ticket_lock', 'release_lock', 'report_editorial_drafts'):
            self.stack.enter_context(patch.object(w, name))
        with patch.object(w, 'jira', side_effect=self.jira), patch.object(w, 'gh', side_effect=github), \
                patch.object(w, 'gh_pages', return_value=[{'filename': 'docs/test.md'}]) as pages, \
                patch.object(w, 'State', return_value=state), patch.object(w, 'notify') as notify, \
                patch.object(w, 'collect_sources', return_value={'implementation_prs': []}), \
                patch.object(w, 'draft_and_build', return_value=(proposal, changes)) as draft, \
                patch.object(w, 'create_draft_commit', return_value='new'):
            self.assertEqual(w.process(self.event)['status'], 'completed')
            self.assertEqual(w.process(w.regeneration_request())['status'], 'completed')
            draft.assert_called_once()
            info, evidence, _ = draft.call_args.args
            self.assertEqual(evidence['tested_version'], '1.2.0')
            self.assertEqual(info['base'], '1.3.0')
            self.assertEqual(len(created), 1)
            self.assertTrue(created[0]['draft'])
            self.assertIn('**1.2.0**', created[0]['body'])
            pages.assert_called_once_with('pulls/200/files')
            notify.assert_called_once()
            self.assertEqual(notify.call_args.args[2]['number'], 200)
            with patch.dict(os.environ, {'GITHUB_RUN_ID': '101'}):
                self.assertNotEqual(w.documentation_branch(info, w.regeneration_request()), created[0]['head'])
