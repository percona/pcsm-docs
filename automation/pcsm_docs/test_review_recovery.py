"""Regression cases for evidence, editorial policy, and interrupted checkpoints."""
import base64
import copy
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import worker as w
from test_worker import event, FixtureState


class Evidence(unittest.TestCase):
    def test_ticket_requirements_and_comment_context_are_model_evidence(self):
        url = 'https://github.com/percona/percona-clustersync-mongodb/pull/302'
        description = {'type': 'doc', 'content': [{'type': 'text', 'text': 'Acceptance criteria: ' + url}]}
        comment_body = {'type': 'doc', 'content': [{'type': 'text', 'text': 'User-facing limit'}]}
        info = {'issue': {'key': 'PCSM-436', 'fields': {
            'summary': 'User-facing feature', 'description': description,
            'assignee': {'emailAddress': 'private@example.com'}}}, 'release': '1.2.0', 'base': '1.2.0'}
        pr = {'html_url': url, 'head': {'sha': 'head'}, 'base': {'sha': 'base'},
              'state': 'closed', 'merged': True, 'changed_files': 1}
        file = {'additions': 1, 'deletions': 1, 'patch': '@@ -1 +1 @@\n-old\n+new'}
        with patch.object(w, 'paged_jira', return_value=[{
                'id': '123', 'body': comment_body, 'created': '2026-12-06T14:30:00.000+0000',
                'author': {'displayName': 'Engineer', 'emailAddress': 'private@example.com'}}]), \
                patch.object(w, 'jira', return_value=[{'object': {'url': url, 'title': 'private link metadata'}}]), \
                patch.object(w, 'gh', return_value=pr), \
                patch.object(w, 'gh_pages', side_effect=[[file], [], [], [], []]):
            result = w.collect_sources(info)
        self.assertEqual(result['jira'], {'key': 'PCSM-436', 'url': w.SITE + '/browse/PCSM-436',
            'summary': 'User-facing feature', 'description': description,
            'comments': [{'id': '123', 'author': 'Engineer',
                          'created': '2026-12-06T14:30:00.000+0000', 'body': comment_body}]})
        self.assertNotIn('private@example.com', json.dumps(result))
        self.assertNotIn('private link metadata', json.dumps(result))

    def test_linked_docs_and_build_prs_have_correct_implementation_count(self):
        code_urls = [
            'https://github.com/percona/percona-clustersync-mongodb/pull/302',
            'https://github.com/percona/percona-clustersync-mongodb/pull/314',
            'https://github.com/Percona-Lab/jenkins-pipelines/pull/4741',
        ]
        docs_url = 'https://github.com/percona/pcsm-docs/pull/129'
        info = {'issue': {'id': '436', 'key': 'PCSM-436', 'fields': {
            'summary': 'User-facing feature',
            'description': 'Implementation: ' + ' '.join(code_urls + [docs_url]),
            'customfield_10000': (
                '{"pullrequest":{"overall":{"count":4}},'
                '"repository":{"overall":{"count":1}}}') }},
            'release': '1.2.0', 'base': '1.2.0'}
        prs = {url.rsplit('/', 1)[-1]: {
            'html_url': url, 'head': {'sha': 'head'}, 'base': {'sha': 'base', 'ref': '1.2.0'},
            'state': 'closed', 'merged': True, 'changed_files': 0,
        } for url in code_urls}
        refs = {
            ('percona/percona-clustersync-mongodb', '302'),
            ('percona/percona-clustersync-mongodb', '314'),
            ('percona-lab/jenkins-pipelines', '4741'),
            ('percona/pcsm-docs', '129'),
        }
        commit = {'repository': 'percona-lab/jenkins-pipelines', 'repository_supported': True,
                  'sha': 'abcdef7', 'message': 'Add Ubuntu 26.04 package builds',
                  'url': 'https://github.com/Percona-Lab/jenkins-pipelines/commit/abcdef7',
                  'files': ['Jenkinsfile']}
        commit_detail = {
            'sha': 'abcdef7000000000000000000000000000000000',
            'html_url': commit['url'],
            'commit': {'message': 'Add Ubuntu 26.04 package builds'},
            'files': [{'filename': 'Jenkinsfile', 'status': 'modified', 'additions': 4,
                       'deletions': 1, 'patch': '@@ -1 +1 @@\n-old\n+new'}],
        }

        def get_pr(path, *args, **kwargs):
            if path.startswith('commits/'):
                return copy.deepcopy(commit_detail)
            number = path.split('/')[1]
            return copy.deepcopy(prs[number])

        with patch.object(w, 'paged_jira', return_value=[]), \
                patch.object(w, 'jira', return_value=[]), \
                patch.object(w, 'development_pull_request_refs', return_value=refs), \
                patch.object(w, 'development_commits', return_value=[commit]), \
                patch.object(w, 'gh', side_effect=get_pr), \
                patch.object(w, 'gh_pages', return_value=[]):
            result = w.collect_sources(info)

        self.assertEqual(set(result['implementation_pr_urls']), set(code_urls))
        self.assertEqual(result['development_pr_summary']['reported_count'], 4)
        self.assertEqual(result['development_pr_summary']['development_panel_resolved_count'], 4)
        self.assertEqual(result['development_pr_summary']['excluded_documentation_pr_count'], 1)
        self.assertEqual(result['development_pr_summary']['expected_implementation_count'], 3)
        self.assertTrue(result['development_commits'][0]['details_available'])
        self.assertEqual(result['development_commits'][0]['files'][0]['filename'], 'Jenkinsfile')
        self.assertEqual(result['development_commits'][0]['files'][0]['patch'], '@@ -1 +1 @@\n-old\n+new')
        self.assertEqual(result['unavailable_development_commit_details'], [])
        self.assertIsNone(result['development_pr_gap'])

    def test_development_panel_reads_percona_lab_pull_requests_and_commits(self):
        pr_url = 'https://github.com/Percona-Lab/jenkins-pipelines/pull/4741'
        commit_url = 'https://github.com/Percona-Lab/jenkins-pipelines/commit/abcdef7'
        pull_request_detail = [{'pullRequests': [{'url': pr_url}]}]
        commit_detail = [{'repositories': [{'url': 'https://github.com/Percona-Lab/jenkins-pipelines',
            'commits': [{'id': 'abcdef7', 'message': 'Add Ubuntu package build', 'url': commit_url,
                        'authorTimestamp': '2026-12-03T12:00:00Z', 'files': ['Jenkinsfile']}]}]}]
        with patch.object(w, 'development_detail', side_effect=[pull_request_detail, commit_detail]):
            refs = w.development_pull_request_refs('436')
            commits = w.development_commits('436')
        self.assertEqual(refs, {('percona-lab/jenkins-pipelines', '4741')})
        self.assertEqual(commits[0]['repository'], 'percona-lab/jenkins-pipelines')
        self.assertTrue(commits[0]['repository_supported'])
        self.assertEqual(commits[0]['url'], commit_url)
        api_commit = {'sha': 'abcdef7000000000000000000000000000000000',
                      'commit': {'message': 'Add Ubuntu package build'},
                      'files': [{'filename': 'Jenkinsfile', 'patch': '@@ -1 +1 @@'}]}
        with patch.object(w, 'gh', return_value=api_commit) as github:
            enriched, gaps = w.development_commit_details(commits)
        github.assert_called_once_with('commits/abcdef7', source=True,
                                      source_repo='percona-lab/jenkins-pipelines')
        self.assertTrue(enriched[0]['details_available'])
        self.assertEqual(enriched[0]['files'][0]['filename'], 'Jenkinsfile')
        self.assertEqual(gaps, [])

    def test_unavailable_linked_pr_becomes_a_review_gap(self):
        pr_url = 'https://github.com/Percona-Lab/jenkins-pipelines/pull/4741'
        info = {'issue': {'key': 'PCSM-436', 'fields': {
            'summary': 'User-facing feature', 'description': 'Implementation: ' + pr_url}},
            'release': '1.2.0', 'base': '1.2.0'}
        with patch.object(w, 'paged_jira', return_value=[]), \
                patch.object(w, 'jira', return_value=[]), \
                patch.object(w, 'gh', side_effect=w.Blocked('GitHub access denied')):
            result = w.collect_sources(info)
        self.assertEqual(result['unavailable_source_pr_details'], [
            'https://github.com/percona-lab/jenkins-pipelines/pull/4741'])
        self.assertIn(pr_url.lower(), result['development_pr_gap'].lower())

    def test_ticket_claim_is_allowed_in_both_model_passes(self):
        url = w.SITE + '/browse/PCSM-436'
        evidence = {'jira': {'url': url, 'description': 'User intent'}, 'implementation_prs': []}
        proposal = {'blocker': '', 'edits': [{'path': 'docs/start.md', 'old': 'Old.', 'new': 'New.'}],
                    'claims': [{'claim': 'Intent', 'source': url, 'locator': 'Description: acceptance criteria'}]}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'docs/docs').mkdir(parents=True)
            (root / 'docs/docs/start.md').write_text('Old.')
            with patch.object(w, 'command'), patch.object(w, 'build_image'), patch.object(w, 'build_docs'), \
                    patch.object(w, 'validate_changed_markdown'), \
                    patch.object(w, 'model_response', return_value=proposal) as model:
                w.draft_and_build({'sha': 'base'}, evidence, root)
            self.assertEqual(model.call_count, 2)
            for payload in [model.call_args_list[0].args[0], model.call_args_list[1].args[0]['sources']]:
                self.assertEqual(payload['jira']['description'], 'User intent')
                self.assertIn(url, payload['allowed_claim_sources'])


class EditorialPolicy(unittest.TestCase):
    def alert(self, line, severity='error', span=(1, 5)):
        return ('docs/start.md', line, span, 'Google.Test', severity, 'Use another word', 'draft text')

    def validate(self, old, new, baseline, updated):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'docs').mkdir()
            (root / 'docs/start.md').write_text(old)
            with patch.object(w, 'vale_alerts', side_effect=[baseline, updated]), \
                    patch.object(w, 'command') as command, patch.object(w, 'job_summary') as summary:
                try:
                    w.validate_changed_markdown(root, {'docs/start.md': new})
                finally:
                    command.assert_not_called()  # In particular, no rule-download/sync step.
                    self.summary = summary.call_args.args[0]

    def test_reports_warnings_and_suggestions_without_blocking(self):
        self.validate('Old.', 'New.', [], [self.alert(1, 'warning'), self.alert(1, 'suggestion')])
        self.assertIn('New alerts: 2; blocking errors: 0', self.summary)
        self.assertNotIn('draft text', self.summary)

    def test_new_errors_block(self):
        with self.assertRaisesRegex(w.Blocked, 'error-level'):
            self.validate('Old.', 'New.', [], [self.alert(1)])

    def test_removed_alert_cannot_cancel_identical_alert_elsewhere(self):
        with self.assertRaises(w.Blocked):
            self.validate('Bad old text.\nClean old text.', 'Clean revised text.\nBad revised text.',
                          [self.alert(1)], [self.alert(2)])

    def test_baseline_alert_survives_unchanged_line_shift(self):
        self.validate('Bad baseline.\nKeep.', 'New introduction.\nBad baseline.\nKeep.',
                      [self.alert(1)], [self.alert(2)])
        self.assertIn('New alerts: 0', self.summary)

    def test_new_span_on_same_line_cannot_cancel_removed_alert(self):
        with self.assertRaises(w.Blocked):
            self.validate('Bad baseline.', 'Bad baseline.', [self.alert(1)], [self.alert(1, span=(9, 13))])

    def test_vale_parser_preserves_locations(self):
        response = type('Response', (), {'returncode': 0, 'stdout': json.dumps({
            'docs/start.md': [{'Line': 7, 'Span': [3, 8], 'Check': 'Google.Test',
                               'Severity': 'error', 'Message': 'message', 'Match': 'match'}]})})()
        with patch.object(w.subprocess, 'run', return_value=response):
            alerts = w.vale_alerts(Path('/tmp/checkout'), ['docs/start.md'])
        self.assertEqual(alerts[0][:3], ('docs/start.md', 7, (3, 8)))


class PersistedState(FixtureState):
    def __init__(self):
        super().__init__()
        self.saved_data = copy.deepcopy(self.data)

    def save(self):
        super().save()
        self.saved_data = copy.deepcopy(self.data)


class Recovery(unittest.TestCase):
    def setUp(self):
        self.state = PersistedState()
        self.info = {'issue': {'key': 'PCSM-436'}, 'sha': 'base', 'base': '1.2.0', 'release': '1.2.0'}
        self.pr = {'number': 42, 'html_url': 'https://github.com/percona/pcsm-docs/pull/42'}
        self.lock = 'automation/pcsm-lock-pcsm-436'

    def process_context(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, {'PCSM_DOCS_ENABLED': 'true',
            'OPENAI_API_KEY': 'key', 'PCSM_DOCS_MODEL': 'model'}))
        stack.enter_context(patch.object(w, 'ensure_state_branch'))
        stack.enter_context(patch.object(w, 'State', return_value=self.state))
        self.verify = stack.enter_context(patch.object(w, 'verify', return_value=self.info))
        stack.enter_context(patch.object(w, 'acquire_ticket_lock', return_value='owner'))
        self.release = stack.enter_context(patch.object(w, 'release_lock'))
        self.lookup = stack.enter_context(patch.object(w, 'existing_pr', return_value=self.pr))
        stack.enter_context(patch.object(w, 'followups'))
        self.notify = stack.enter_context(patch.object(w, 'notify'))
        self.summary = stack.enter_context(patch.object(w, 'job_summary'))

    def test_completed_replay_is_noop_when_new_event_owns_lock(self):
        self.process_context()
        self.state.data.update(status='completed', lock=self.lock, lock_sha='old-owner')
        self.release.side_effect = lambda *a, **kw: release(*a, **kw)
        with patch.object(w, 'current_lock_sha', return_value='new-owner'), patch.object(w, 'gh') as github:
            result = w.process(event())
        self.assertEqual(result['status'], 'completed')
        github.assert_not_called()
        self.verify.assert_not_called()
        self.notify.assert_not_called()

    def test_completed_replay_releases_owned_lock(self):
        self.process_context()
        self.state.data.update(status='completed', lock=self.lock, lock_sha='owner')
        self.assertEqual(w.process(event())['status'], 'completed')
        self.release.assert_called_once_with(self.lock, 'owner', missing_owner_ok=True)
        self.verify.assert_not_called()

    def test_unconfirmed_final_save_does_not_promise_replay_cleanup(self):
        self.process_context()
        ordinary_save = self.state.save
        def save():
            if self.state.data['status'] == 'completed':
                raise w.ApiError(409)
            ordinary_save()
        self.state.save = save
        self.state.confirm_saved = lambda: False
        with self.assertRaises(w.ApiError):
            w.process(event())
        self.assertEqual(self.state.saved_data['status'], 'running')
        self.release.assert_not_called()
        text = '\n'.join(c.args[0] for c in self.summary.call_args_list)
        self.assertIn('Completion checkpoint could not be verified', text)
        self.assertNotIn('Documentation processing completed:', text)
        self.assertNotIn('lock cleanup can be retried', text)

    def test_uncertain_final_save_is_read_back_before_release(self):
        self.process_context()
        ordinary_save = self.state.save
        def save():
            ordinary_save()
            if self.state.data['status'] == 'completed':
                raise TimeoutError('uncertain response')
        self.state.save = save
        confirmations = []
        def confirm():
            confirmations.append(copy.deepcopy(self.state.saved_data))
            return True
        self.state.confirm_saved = confirm
        result = w.process(event())
        self.assertEqual(confirmations[0]['status'], 'completed')
        self.assertEqual(result['status'], 'completed')
        self.release.assert_called_once_with(self.lock, 'owner')

    def test_failed_completion_readback_keeps_lock(self):
        self.process_context()
        ordinary_save = self.state.save
        def save():
            if self.state.data['status'] == 'completed':
                raise TimeoutError()
            ordinary_save()
        self.state.save = save
        def confirm():
            raise w.ApiError(503)
        self.state.confirm_saved = confirm
        with self.assertRaises(w.ApiError):
            w.process(event())
        self.release.assert_not_called()
        self.assertIn('could not be verified', self.summary.call_args.args[0])

    def test_retryable_failure_releases_before_failed_notification(self):
        self.process_context()
        ordinary_save = self.state.save
        attempts = []
        def save():
            attempts.append(self.state.data['status'])
            if len(attempts) == 2:  # Existing PR found; its preparation checkpoint fails.
                raise w.ApiError(409)
            ordinary_save()
        self.state.save = save
        def failed_notification(*args):
            self.release.assert_called_once_with(self.lock, 'owner')
            raise TimeoutError('notification failed')
        self.notify.side_effect = failed_notification
        with self.assertRaises(w.ApiError):
            w.process(event())
        self.assertEqual(self.state.saved_data['status'], 'retryable')
        self.notify.assert_called_once()
        self.release.assert_called_once_with(self.lock, 'owner')

    def test_retryable_replay_preserves_old_owner_until_release(self):
        for interrupted_at in ('after checkpoint', 'during notification'):
            with self.subTest(interrupted_at=interrupted_at):
                self.state.data.update(status='retryable', lock=self.lock, lock_sha='old-owner')
                if interrupted_at == 'during notification':
                    self.state.data['stages']['notification_comment'] = 'unverified'
                calls = []
                def github(path, method='GET', body=None):
                    calls.append((path, method, body))
                    if path == 'git/ref/heads/' + self.lock:
                        return {'object': {'sha': 'old-owner' if len(calls) == 1 else 'new-owner'}}
                    if path == 'git/commits/base':
                        return {'tree': {'sha': 'tree'}}
                    if path == 'git/commits':
                        self.assertEqual(self.state.data['lock_sha'], 'old-owner')
                        return {'sha': 'new-owner'}
                    return {}
                with patch.object(w, 'gh', side_effect=github), \
                        patch.object(w, 'current_lock_sha', side_effect=['old-owner', None, 'new-owner']):
                    self.assertEqual(w.acquire_ticket_lock(self.info, self.state, self.lock), 'new-owner')
                self.assertEqual(calls[0][:2], ('git/refs/heads/' + self.lock, 'DELETE'))
                self.assertEqual(self.state.saved_data['lock_sha'], 'new-owner')

    def test_retryable_replay_does_not_forget_owner_on_release_failure(self):
        self.state.data.update(status='retryable', lock=self.lock, lock_sha='old-owner')
        before = copy.deepcopy(self.state.data)
        with patch.object(w, 'current_lock_sha', return_value='another-owner'), patch.object(w, 'gh') as github:
            with self.assertRaises(w.Blocked):
                w.acquire_ticket_lock(self.info, self.state, self.lock)
        self.assertEqual(self.state.data, before)
        github.assert_not_called()

    def test_confirm_saved_requires_exact_persisted_contents(self):
        for status in ('running', 'completed'):
            desired = {'digest': w.digest(event()), 'status': 'completed', 'stages': {}}
            remote = {**desired, 'status': status}
            with patch.object(w, 'gh', side_effect=w.ApiError(404)):
                state = w.State(event())
            state.data = desired
            saved = {'sha': 'blob', 'content': base64.b64encode(json.dumps(remote).encode()).decode()}
            with patch.object(w, 'gh', return_value=saved):
                self.assertEqual(state.confirm_saved(), status == 'completed')

    def test_workflow_serializes_processing_and_cleanup_across_modes(self):
        workflow = Path(__file__).parents[2] / '.github/workflows/pcsm-documentation.yml'
        process = workflow.read_text().split('\n  process:', 1)[1]
        self.assertIn('group: pcsm-documentation-${{ fromJSON(inputs.event_json).issue_key }}', process)
        self.assertIn('cancel-in-progress: false', process)


release = w.release_lock

if __name__ == '__main__':
    unittest.main()
