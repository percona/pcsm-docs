import unittest
from unittest.mock import patch

import assessment as a
import review_feedback as feedback
import worker

URL = 'https://github.com/percona/percona-clustersync-mongodb/pull/1'
PATH = 'docs/start.md'
EXAMPLE = 'export PCSM_SOURCE_URI='
PROOF = 'viper.BindEnv("source", "PCSM_SOURCE_URI")'
SHA = 'b' * 40


class Assessment(unittest.TestCase):
    def setUp(self):
        self.evidence = {'jira': {'url': 'jira'}, 'allowed_claim_sources': [URL, 'jira'],
                         'implementation_prs': [{'pr': {'html_url': URL},
                                                 'files': [{'patch': '+' + PROOF}]}]}
        self.proposal = {'claims': [{'claim': 'Source variable', 'source': URL,
                                     'locator': 'config/config.go'}], 'summary': 'Example'}
        self.changes = {PATH: 'Start\n' + EXAMPLE + 'value'}
        self.verdict = {'rating': 'supported', 'file': PATH, 'excerpt': EXAMPLE,
                        'source_excerpt': PROOF, 'reason': 'Matches the variable name', 'critical': False}

    def model(self, data, prompt, schema):
        return {k: dict(self.verdict) for k in data['checks']}

    def rows(self):
        return a.predict(self.model, self.proposal, self.evidence, self.changes)

    def test_proof_and_no_checklist(self):
        self.proposal['_estimate'] = self.rows()
        text = worker.draft_report({'issue': {'key': 'PCSM-1'}, 'release': '1.2.0', 'sha': 'base'},
                                 self.proposal, SHA)
        for part in (f'/blob/{SHA}/{PATH}#L2', PROOF, URL, '1/1', '5/5'):
            self.assertIn(part, text)
        self.assertNotIn('[ ]', text)

    def test_missing_or_wrong_evidence(self):
        for patch_text in ['-' + PROOF, '+a different setting']:
            self.evidence['implementation_prs'][0]['files'][0]['patch'] = patch_text
            self.assertEqual(self.rows()[0]['rating'], 'unverified')
            self.assertNotIn(PROOF, a.scorecard(self.rows(), SHA))
        self.proposal['claims'][0]['source'] = 'jira'
        self.evidence['jira']['description'] = PROOF
        self.assertEqual(self.rows()[0]['rating'], 'unverified')

    def test_no_draft_match_no_points(self):
        for excerpt in ['pretend evidence', 'Start']:
            self.verdict['excerpt'] = excerpt
            self.assertTrue(all(r['rating'] == 'unverified' for r in self.rows()))
            self.assertIn('Pending', a.scorecard(self.rows(), SHA))

    def test_partial_unknown_and_critical(self):
        rows = self.rows()
        rows[0].update(rating='partial', critical=True)
        rows[1]['rating'] = 'contradicted'
        text = a.scorecard(rows, SHA)
        self.assertIn('0.5/1 (50.00%)', text)
        self.assertIn('4/5 (80.00%)', text)
        self.assertIn('critical issue', text)
        rows[2]['rating'] = 'unverified'
        self.assertIn('60.00% to 80.00%', a.scorecard(rows, SHA))

    def test_estimation_failure_does_not_block(self):
        with patch.object(worker, 'model_response', side_effect=TimeoutError):
            worker.estimate_draft(self.proposal, self.evidence, self.changes)
        self.assertIsNone(self.proposal['_estimate'])
        self.assertIn('unavailable', a.scorecard(None, SHA))


    def test_coverage_has_its_own_inventory_and_does_not_dilute_accuracy(self):
        scope = 'Update the parameter reference'
        stale = 'Use the deprecated flag'
        self.proposal['requirements'] = [
            {'claim': scope, 'source': 'jira', 'locator': 'Description'},
            {'claim': scope.upper() + '.', 'source': 'jira', 'locator': 'Description'}]
        self.evidence['jira']['description'] = {'content': [{'text': scope}]}
        self.evidence['documentation'] = {'docs/reference.md': 'Options\n' + stale}

        def model(data, prompt, schema):
            result = self.model(data, prompt, schema)
            result['R1'].update(rating='missing', file='docs/reference.md', excerpt=stale,
                                source_excerpt=scope, reason='Old flag still present')
            return result

        def evaluate():
            return a.predict(model, self.proposal, self.evidence, self.changes)

        rows = evaluate()
        self.assertEqual(len(rows), 7)
        self.assertEqual(rows[1]['line'], 2)
        self.assertEqual(rows[1]['proof'], '')
        body = a.scorecard(rows, SHA)
        for part in ('Technical accuracy: 1/1', 'Requirement coverage: 0/1', 'Editorial quality: 5/5'):
            self.assertIn(part, body)
        self.changes['docs/reference.md'] = 'Updated flag'
        self.assertEqual(evaluate()[1]['rating'], 'unverified')
        del self.changes['docs/reference.md']
        self.evidence['jira']['description'] = 'Unrelated work'
        self.assertEqual(evaluate()[1]['rating'], 'unverified')

    def test_no_requirements_no_invented_coverage(self):
        self.assertIn('Requirement coverage: Pending', a.scorecard(self.rows(), SHA))
        self.verdict['rating'] = 'missing'
        self.assertTrue(all(r['rating'] == 'unverified' for r in self.rows()))

    def test_coverage_target_is_inclusive_and_requires_verified_scope(self):
        self.proposal['requirements'] = [dict(self.proposal['claims'][0], claim=str(i)) for i in range(10)]
        rows = self.rows()
        coverage = [r for r in rows if r['dimension'] == 'coverage']
        for rating, expected in [('partial', 'meets target'), ('missing', 'below target'),
                                 ('unverified', 'pending verification')]:
            coverage[-1]['rating'] = rating
            self.assertIn(f'Target 95% ({expected})', a.scorecard(rows, SHA))
        self.assertIn('95% requirement coverage', a.scorecard(None, SHA))
        self.assertIn('pending verification', a.scorecard(rows[:1], SHA))

    def test_incomplete_coverage_and_unknown(self):
        self.proposal['requirements'] = [dict(self.proposal['claims'][0], claim=name)
                                         for name in ('Source', 'Target')]
        self.verdict['rating'] = 'partial'
        rows = self.rows()
        self.assertEqual(a.score(rows[1:3]), '1/2 (50.00%)')
        rows[2]['rating'] = 'unverified'
        self.assertIn('25.00% to 75.00%', a.scorecard(rows, SHA))

    def test_release_source_corroborates_jira_without_mutating_drafting_inputs(self):
        self.evidence.update(documentation_only=True, release='1.2.0', implementation_prs=[])
        self.proposal['claims'][0]['source'] = 'jira'
        self.verdict['source_url'] = f'https://github.com/{worker.SOURCE_REPO}/blob/{SHA}/config/config.go'
        file = {'type': 'file', 'encoding': 'base64',
                'content': worker.base64.b64encode(('package config\n' + PROOF).encode()).decode()}
        with patch.object(worker, 'api', side_effect=[{'sha': SHA}, OSError(), file]) as api, \
                patch.object(worker, 'model_response', side_effect=self.model):
            worker.estimate_draft(self.proposal, self.evidence, self.changes)
        self.assertIn('/commits/v1.2.0', api.call_args_list[0].args[0])
        self.assertTrue(all(call.args[1] == '' for call in api.call_args_list))
        self.assertNotIn('implementation_docs', self.evidence)
        self.assertIn('config.go#L2', a.scorecard(self.proposal['_estimate'], SHA))

    def test_missing_tag_does_not_guess_revision_or_block_coverage(self):
        self.evidence.update(documentation_only=True, release='1.2.0')
        with patch.object(worker, 'api', side_effect=OSError()) as api:
            self.assertIs(worker.scoring_evidence(self.evidence), self.evidence)
            api.assert_called_once()
        self.evidence['release'] = 'main'
        with patch.object(worker, 'api') as api:
            self.assertIs(worker.scoring_evidence(self.evidence), self.evidence)
            api.assert_not_called()


class ReviewFeedback(unittest.TestCase):
    note = {'id': 82, 'body': 'Check the default.', 'user': {'type': 'User', 'login': 'dev'}}
    pr = {'head': {'repo': {'full_name': worker.REPO}, 'ref': 'automation/pcsm-1-x'},
          'body': worker.AUTOMATION_PR_MARKER}
    prior = {'id': 99, 'user': {'type': 'Bot', 'login': 'github-actions[bot]'},
             'body': a.MARKER + '\nold'}

    def test_ignore_bots_dismissed_reviews_and_empty_approvals(self):
        with patch.object(feedback, 'gh_pages', side_effect=[
                [dict(self.note, state='DISMISSED'), dict(self.note, id=83, body='', state='APPROVED')],
                [dict(self.note, pull_request_review_id=82)]]):
            self.assertEqual(feedback.collect(7, [self.prior]), [])

    def test_existing_summary_updated_with_link(self):
        verdict = {'area': 'behavior', 'kind': 'question', 'excerpt': self.note['body']}
        with patch.object(feedback, 'gh', return_value=self.pr) as gh, \
                patch.object(feedback, 'gh_pages', side_effect=[[self.prior], [], [self.note]]), \
                patch.object(feedback, 'model_response', return_value={'C0': verdict}):
            feedback.update(7)
            path, method, data = gh.call_args.args
            self.assertEqual((path, method), ('issues/comments/99', 'PATCH'))
            self.assertIn('/pull/7#discussion_r82', data['body'])
            self.assertIn(self.note['body'], data['body'])

    def test_reject_invented_comment(self):
        with patch.object(feedback, 'model_response', return_value={
                'C0': {'area': 'coverage', 'kind': 'positive', 'excerpt': 'Approved'}}):
            text = feedback.summarize(7, [dict(self.note, anchor='issuecomment-82')])
            self.assertIn('unverified', text)
            self.assertNotIn('Approved', text)

    def test_unrelated_pr_skipped(self):
        with patch.object(feedback, 'gh', return_value=dict(self.pr, body='Other')), \
                patch.object(feedback, 'gh_pages') as pages:
            feedback.update(7)
            pages.assert_not_called()
