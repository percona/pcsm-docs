"""Repository-wide discovery and repeatable release cleanup without external services."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import page_scan as scan
import worker as w


NOTICE = '!!! admonition "Version added: 1.2.0"\n'
TICKET = {'summary': '[Doc] Remove redundant 1.2.0 admonitions from PCSM documentation',
          'description': '## Scope\nScan all Markdown pages. Remove standalone `Version added: 1.2.0` notices.',
          'url': w.SITE + '/browse/PCSM-123'}


class PageScan(unittest.TestCase):
    def test_literal_hits_are_mandatory_even_without_paths(self):
        files = {f'docs/nested/file{i}.md': 'Old (setting).*' for i in range(18)}
        files['docs/others.md'] = 'Old setting.'
        ticket = {'summary': 'Search every page', 'description': {
            'type': 'doc', 'content': [{'type': 'text', 'text': 'Old (setting).*', 'marks': [{'type': 'code'}]}]}}
        context = {}
        evidence = {'jira': ticket, 'implementation_prs': []}
        with patch.object(w, 'MAX_DOCUMENTATION_CONTEXT_CHARS', 1):
            w.select_documentation(files, evidence, context)
        self.assertEqual(set(context), set(files) - {'docs/others.md'})
        self.assertEqual(sorted(context), evidence['jira_documentation'])

    def test_quoted_targets_and_titles_are_scoped(self):
        files = {'docs/deep/page.md': '# Usage\nOld wording', 'docs/auth.md': '# Authentication\nOther',
                 'CONTRIBUTING.md': 'Old wording'}
        ticket = {'description': 'Scan all pages for "Old wording". Check Authentication too.'}
        self.assertEqual(scan.scan_targets(ticket, files), {'docs/deep/page.md', 'docs/auth.md'})
        self.assertFalse(scan.scan_targets({'description': 'Change "Old wording" in Usage.'}, files))

    def test_cleanup_on_nested_pages_is_complete_and_preserves_examples(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkout = root / 'docs'
            pages = checkout / 'docs' / 'nested'
            pages.mkdir(parents=True)
            original = '# Title\n\n' + NOTICE + '\nText about 1.2.0.\n\n    ' + NOTICE + '    \n    More text.\n'
            for i in range(8):
                (pages / f'{i}.md').write_text(original)
            keep = '~~~md\n' + NOTICE + '~~~\n' + NOTICE.replace('1.2.0', '1.1.0')
            (pages / 'keep.md').write_text(keep)
            outside = root / 'external.md'
            outside.write_text(original)
            (pages / 'link.md').symlink_to(outside)
            info = {'issue': {'fields': TICKET}, 'sha': 'release'}
            with patch.object(w, 'command'), patch.object(w, 'build_image'), patch.object(w, 'build_docs') as build, \
                    patch.object(w, 'vale_alerts', return_value=[]), patch.object(w, 'model_response') as draft:
                report, changes = w.draft_and_build(info, {'jira': TICKET, 'documentation_only': True}, root)
            draft.assert_not_called()
            self.assertEqual(build.call_count, 2)
            self.assertEqual(len(changes), 8)
            self.assertEqual(set(changes.values()), {'# Title\n\nText about 1.2.0.\n\n    More text.\n'})
            self.assertIn('Removed 16 empty notices', report['_checks'])
            self.assertEqual((pages / 'keep.md').read_text(), keep)
            self.assertEqual(outside.read_text(), original)
            self.assertEqual(scan.notice_changes(scan.release_pages(checkout), '1.2.0'), ({}, 0))

    def test_substantive_notices_and_restricted_requests_need_editorial_review(self):
        self.assertIsNone(scan.notice_changes({'docs/a.md': NOTICE + '\n    Preserve this guidance.'}, '1.2.0'))
        self.assertIsNone(scan.cleanup_version(dict(TICKET, comments=[{'body': 'Updated scope'}])))
        self.assertIsNone(scan.cleanup_version(dict(TICKET, description=TICKET['description'] + ' Skip Usage.')))
        self.assertIsNone(scan.cleanup_version(dict(TICKET, description='Remove the notice on one page.')))

    def test_incomplete_cleanup_blocks_publication(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'docs').mkdir()
            (root / 'docs/test.md').write_text('# Test\n' + NOTICE)
            files = scan.release_pages(root)
            with patch.object(w, 'build_image'), patch.object(w, 'build_docs'), \
                    patch.object(w, 'validate_changed_markdown'), self.assertRaisesRegex(w.Blocked, 'left matches'):
                w.draft_notice_cleanup(root, root, files, TICKET, '1.2.0', scan.notice_changes(files, '1.2.0'))

    def test_read_only_event_skips_jira_backlink_and_rejects_writes(self):
        state = Mock(data={'stages': {}})
        with patch.dict(os.environ, {'PCSM_MODE': 'process', 'PCSM_JIRA_READ_ONLY': 'true'}), \
                patch.object(w, 'api') as api:
            w.followups({}, {}, state)
            self.assertIn('skipped', state.data['stages']['backlink'])
            with self.assertRaisesRegex(w.Blocked, 'read-only'):
                w.jira('/rest/api/3/issue/PCSM-123/remotelink', 'POST', {})
            api.assert_not_called()
