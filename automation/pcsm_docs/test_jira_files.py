"""Release-file selection and end-to-end proposal validation with offline fixtures."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import worker as w


class JiraFiles(unittest.TestCase):
    source = w.SITE + '/browse/PCSM-123'
    repo = 'https://github.com/percona/pcsm-docs/blob/main/'

    def proposal(self, paths):
        return {'summary': 'Correct commands', 'blocker': '', 'clarifications': [],
                'claims': [{'claim': 'Correct command', 'source': self.source, 'locator': 'Description'}],
                'edits': [{'path': p, 'old': 'Original.', 'new': 'Updated.'} for p in paths],
                'unchanged_pages': []}

    def test_both_passes_receive_all_named_release_pages_even_over_soft_limit(self):
        paths = [f'docs/install/page{i}.md' for i in range(12)]
        ticket = {'summary': '[Doc] Check the examples in CONTRIBUTING.md',
                  'description': {'type': 'doc', 'content': [
                      {'type': 'text', 'text': 'Example', 'marks': [
                          {'type': 'link', 'attrs': {'href': self.repo + path + '#L2'}}]}
                      for path in paths]}, 'url': self.source}
        info = {'issue': {'key': 'PCSM-123', 'fields': ticket}, 'release': '1.2.0',
                'base': 'main', 'sha': 'base'}
        with patch.object(w, 'PUBLIC_SOURCE_REPOSITORIES', {}), patch.object(w, 'OMITTED_GITHUB_IDENTIFIERS', set()), \
                patch.object(w, 'paged_jira', return_value=[]), patch.object(w, 'jira', return_value=[]), \
                patch.object(w, 'collect_upstream_references', return_value=[]):
            evidence = w.collect_sources(info)
        self.assertNotIn('page0.md', str(evidence['jira']))
        proposal = self.proposal(paths)
        proposal['unchanged_pages'] = [{'path': 'CONTRIBUTING.md', 'reason': 'Build instructions are current.',
                                        'quote': 'Build guide.'}]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkout = root / 'docs'
            (checkout / 'docs/install').mkdir(parents=True)
            (checkout / 'CONTRIBUTING.md').write_text('Build guide.')
            for path in paths:
                (checkout / path).write_text('Original.\n' + 'x' * 7000)
            (checkout / 'docs/background.md').write_text('Optional.')
            with patch.object(w, 'command'), patch.object(w, 'build_image'), patch.object(w, 'build_docs'), \
                    patch.object(w, 'estimate_draft'), patch.object(w, 'validate_changed_markdown'), \
                    patch.object(w, 'model_response', return_value=proposal) as model:
                reviewed, changes = w.draft_and_build(info, evidence, root)
            self.assertEqual(set(changes), set(paths))
            self.assertEqual(model.call_count, 2)
            for call in model.call_args_list:
                payload = call.args[0].get('sources', call.args[0])
                self.assertEqual(set(payload['documentation']), set(paths) | {'CONTRIBUTING.md'})
                for path in paths:
                    self.assertEqual(payload['documentation'][path], (checkout / path).read_text())
            self.assertIn('Build instructions are current.', w.draft_report(info, reviewed, 'a' * 40))

    def test_named_guide_can_be_the_only_edit_in_both_passes(self):
        guide = 'CONTRIBUTING.md'
        ticket = {'summary': '[Doc] Update build steps', 'description': self.repo + guide + '#L10',
                  'url': self.source}
        info = {'issue': {'key': 'PCSM-123', 'fields': ticket}, 'release': '1.2.0',
                'base': 'main', 'sha': 'base'}
        evidence = {'jira': ticket, 'documentation_only': True, 'implementation_prs': []}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkout = root / 'docs'
            (checkout / 'docs').mkdir(parents=True)
            (checkout / guide).write_text('Original.')
            with patch.object(w, 'command'), patch.object(w, 'build_image'), patch.object(w, 'build_docs'), \
                    patch.object(w, 'estimate_draft'), patch.object(w, 'vale_alerts', return_value=[]) as vale, \
                    patch.object(w, 'model_response', return_value=self.proposal([guide])) as model:
                _, changes = w.draft_and_build(info, evidence, root)
                self.assertEqual(changes, {guide: 'Updated.'})
                self.assertEqual((checkout / guide).read_text(), 'Updated.')
                self.assertEqual(model.call_count, 2)
                for call in model.call_args_list:
                    payload = call.args[0].get('sources', call.args[0])
                    self.assertEqual(payload['jira_documentation'], [guide])
                    self.assertEqual(payload['documentation'][guide], 'Original.')
                self.assertEqual([call.args[1] for call in vale.call_args_list], [[guide], [guide]])

                (checkout / guide).unlink()
                outside = root / 'outside.md'
                outside.write_text('Original.')
                (checkout / guide).symlink_to(outside)
                with self.assertRaisesRegex(w.Blocked, 'forbidden'):
                    w.draft_and_build(info, evidence, root)
                self.assertEqual(outside.read_text(), 'Original.')

    def test_guide_must_be_named_explicitly(self):
        guide = 'CONTRIBUTING.md'
        context = {guide: 'Original.'}
        for ref in ('CONTRIBUTING.html', '../' + guide, 'other/' + guide, self.repo + 'sub/' + guide,
                    'https://github.com/another/repo/blob/main/' + guide):
            with self.subTest(ref=ref):
                requested, _ = w.jira_documentation_paths({}, {'jira': {'description': ref}}, context)
                self.assertNotIn(guide, requested)
        requested, _ = w.jira_documentation_paths({}, {'jira': {'description': guide}}, context)
        self.assertEqual(requested, [guide])
        with self.assertRaisesRegex(w.Blocked, 'forbidden'):
            w.apply_edits(context, self.proposal([guide]), {self.source})
        with self.assertRaisesRegex(w.Blocked, 'forbidden'):
            w.apply_edits({}, self.proposal([guide]), {self.source}, requested)
        draft = self.proposal([guide])
        draft['edits'][0]['new'] = '```sh\ngit checkout -b <branch>\n```'
        with self.assertRaisesRegex(w.Blocked, 'Shell syntax'):
            w.apply_edits(context, draft, {self.source}, requested)

    def test_numeric_citations_trigger_correction_to_the_relevant_headings(self):
        ticket = {'url': self.source, 'description': (
            '## 1. Set up the target\n## 2. Configure access\n'
            '## 3. Filter the initial copy\n## 4. Reset replication and verify the remaining data')}
        files = {'docs/usage.md': 'Original.'}
        bad = self.proposal(files)
        bad['claims'][0].update(claim='Filter the copy and reset replication.', locator='Description §§1–4')
        names = 'Filter the initial copy / Reset replication and verify the remaining data'
        fixed = self.proposal(files)
        fixed['claims'][0].update(claim=bad['claims'][0]['claim'], locator=names)
        with patch.object(w, 'model_response', side_effect=[bad, fixed]) as model:
            result = w.validated_model_response(files, {'sources': {'jira': ticket}}, {self.source}, 'Review')
            self.assertIn('relevant section titles', model.call_args_list[1].args[0]['validation_error'])
        info = {'issue': {'key': 'PCSM-123'}, 'release': '1.2.0', 'sha': 'base'}
        for render in (w.draft_body, w.draft_report):
            body = render(info, result, 'a' * 40)
            self.assertIn(names, body)
            self.assertNotIn('Set up the target', body)
            self.assertNotIn('Configure access', body)
            self.assertNotIn('§', body)

    def test_jira_rich_text_heading_and_other_sources(self):
        ticket = {'url': self.source, 'description': {'type': 'doc', 'content': [
            {'type': 'heading', 'content': [{'type': 'text', 'text': '5. Import '},
                                            {'type': 'text', 'text': 'query settings'}]}]}}
        draft = self.proposal(['docs/usage.md'])
        draft['claims'][0]['locator'] = 'Import query settings'
        draft['requirements'] = [{'source': self.source, 'locator': 'Comment 123'},
                                 {'source': self.repo, 'locator': 'docs/usage.md lines 1–4'}]
        w.validate_jira_sections(draft, ticket)
        for invalid in ('§5', 'section 5', 'sections 3 and 4', '5. Import query settings',
                        'Invented title', 'Import query settings / Invented title'):
            draft['requirements'][0]['locator'] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(w.Blocked):
                w.validate_jira_sections(draft, ticket)

    def test_topic_and_comment_fallbacks_do_not_require_numbered_sections(self):
        draft = self.proposal(['docs/usage.md'])
        for description in ('Unstructured ticket', '## Private details'):
            for locator in ('Topic: Connection settings', 'Comment 456', 'Summary'):
                draft['claims'][0]['locator'] = locator
                w.validate_jira_sections(draft, {'url': self.source, 'description': description})

    def test_relative_paths_comments_manual_links_and_deduplication(self):
        files = {'docs/a.md': 'A', 'docs/install/b.md': 'B', 'docs/c.md': 'C', 'docs/d.md': 'D'}
        ticket = {'summary': 'Fix ./docs/a.md', 'description': 'a.md\ninstall/b.md',
                  'comments': [{'body': {'attrs': {'url':
                      'https://docs.percona.com/percona-clustersync-for-mongodb/c.html#status'}}},
                      {'body': 'docs/d.md and ' + self.repo + 'docs/d.md'}]}
        self.assertEqual(w.jira_documentation_paths(files, {'jira': ticket}, {}), (sorted(files), []))

    def test_untrusted_links_and_ambiguous_names_cannot_select_files(self):
        files = {'docs/a/usage.md': 'A', 'docs/b/usage.md': 'B', 'docs/api.md': 'C'}
        ticket = {'description': 'usage.md docs/missing.md ../docs/api.md docs/../docs/api.md '
                  'https://github.com/another/repo/blob/main/docs/api.md '
                  'https://example.org/docs/api.md ' + self.repo + 'docs/%2e%2e/secrets.md'}
        self.assertEqual(w.jira_documentation_paths(files, {'jira': ticket}, {}),
                         ([], ['docs/missing.md', 'usage.md']))

    def test_omitted_path_triggers_correction_and_repeated_omission_blocks(self):
        files = {'docs/a.md': 'Original.', 'docs/b.md': 'Original.'}
        evidence = {'documentation': files, 'jira_documentation': list(files)}
        partial = self.proposal(['docs/a.md'])
        with patch.object(w, 'model_response', side_effect=[partial, self.proposal(files)]) as model:
            corrected = w.validated_model_response(files, evidence, {self.source}, 'Draft')
            self.assertEqual(len(corrected['edits']), 2)
            self.assertIn('docs/b.md', model.call_args_list[1].args[0]['validation_error'])
        with patch.object(w, 'model_response', return_value=partial):
            with self.assertRaisesRegex(w.Blocked, 'docs/b.md'):
                w.validated_model_response(files, {'sources': evidence}, {self.source}, 'Review')

    def test_unchanged_reason_needs_evidence_from_the_right_release_file(self):
        files = {'docs/a.md': 'Original.', 'docs/b.md': 'Correct now.'}
        evidence = {'documentation': files, 'jira_documentation': list(files)}
        draft = self.proposal(['docs/a.md'])
        draft['unchanged_pages'] = [{'path': 'docs/b.md', 'reason': 'Already correct.', 'quote': 'Original.'}]
        with patch.object(w, 'model_response', return_value=draft):
            with self.assertRaisesRegex(w.Blocked, 'actual release text'):
                w.validated_model_response(files, evidence, {self.source}, 'Review')

    def test_named_files_do_not_override_write_guards_or_unrelated_edit_limit(self):
        files = {f'docs/p{i}.md': 'Original.' for i in range(11)}
        with self.assertRaisesRegex(w.Blocked, 'ten'):
            w.apply_edits(files, self.proposal(files), {self.source})
        for path in ('README.md', 'other/CONTRIBUTING.md', 'docs/../CONTRIBUTING.md', '.github/guide.md'):
            with self.subTest(path=path), self.assertRaisesRegex(w.Blocked, 'forbidden'):
                w.apply_edits({path: 'Original.'}, self.proposal([path]), {self.source}, [path])

    def test_hard_budget_reports_mandatory_files_instead_of_dropping_them(self):
        with patch.object(w, 'MAX_MODEL_INPUT_CHARS', 100):
            with self.assertRaisesRegex(w.Blocked, 'docs/b.md'):
                w.select_documentation({'docs/b.md': 'B' * 120},
                                       {'jira': {'description': 'docs/b.md'}, 'implementation_prs': []}, {})
