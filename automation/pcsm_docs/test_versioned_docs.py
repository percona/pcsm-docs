import gzip
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import versioned_docs as versioned
import worker


class VersionedDocsTests(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(root)
        self.checkout = self.root / 'docs'
        self.checkout.mkdir()
        (self.checkout / 'mkdocs-base.yml').write_text('site_name: PCSM\nextra:\n  analytics: enabled\n')
        (self.checkout / 'variables.yml').write_text("release: '1.2.0' # current\ndate:\n  v1_2_0: '2026-12-21'\n")
        self.info = {'release': '1.3.0', 'sha': 'base', 'issue': {'key': 'PCSM-517', 'fields': {
            'summary': '[Doc] Implement version selector for PCSM'}}}
        self.evidence = {'documentation_only': True, 'implementation_prs': [], 'jira': {
            'url': worker.SITE + '/browse/PCSM-517', 'description': {
                'type': 'doc', 'content': [{'type': 'text', 'text': 'Update mkdocs-base.yml, variables.yml, and .github/workflows/.'}]}}}

    def test_doc_only_selector_draft_builds_and_includes_configuration(self):
        snapshots = []

        def build(checkout, destination, image):
            snapshots.append((checkout / 'mkdocs-base.yml').read_text())

        with patch.object(worker, 'command'), patch.object(worker, 'build_image', return_value='image'), \
                patch.object(worker, 'build_docs', side_effect=build), patch.object(worker, 'validate_rendered_links') as links, \
                patch.object(worker, 'model_response') as model:
            proposal, changes = worker.draft_and_build(self.info, self.evidence, self.root)
        model.assert_not_called()
        links.assert_called_once_with(self.root / 'baseline', self.root / 'site')
        self.assertTrue(proposal['_versioned_docs'])
        self.assertEqual(set(changes), {'mkdocs-base.yml', 'variables.yml', versioned.WORKFLOW})
        self.assertEqual(snapshots, ['site_name: PCSM\nextra:\n  analytics: enabled\n', changes['mkdocs-base.yml']])
        self.assertIn('  version:\n    provider: mike\n  analytics: enabled\n', snapshots[1])
        self.assertEqual(changes['variables.yml'], "release: '1.3.0' # current\ndate:\n  v1_2_0: '2026-12-21'\n")
        workflow = changes[versioned.WORKFLOW]
        self.assertIn('workflow_dispatch:', workflow)
        self.assertIn("if: github.ref == 'refs/heads/main' && inputs.mode == 'publish'", workflow)
        self.assertIn('default: preview', workflow)
        self.assertEqual(versioned.selector_changes(self.checkout, '1.3.0'), {})

    def test_unrelated_requests_keep_the_normal_docs_scope(self):
        description = 'Update mkdocs-base.yml, variables.yml, and .github/workflows/.'
        for summary, requirements in [('[Doc] Describe the version selector', 'Update docs/about-docs.md.'),
                                      ('Implement version selector', description),
                                      ('[Doc] Fix links', description)]:
            with self.subTest(summary=summary):
                self.assertFalse(versioned.selector_requested({'fields': {'summary': summary}}, requirements))

    def test_existing_maintained_workflow_requires_review(self):
        workflow = self.checkout / versioned.WORKFLOW
        workflow.parent.mkdir(parents=True)
        workflow.write_text('name: Existing custom deployment\n')
        with self.assertRaisesRegex(versioned.VersionedDocsError, 'separately maintained'):
            versioned.selector_changes(self.checkout, '1.3.0')

    def test_existing_provider_and_version_metadata_are_preserved(self):
        content = 'site_name: PCSM\nextra:\n  version:\n    provider: mike\n    default: latest\n'
        self.assertEqual(versioned.with_mike_provider(content), content)
        with self.assertRaises(versioned.VersionedDocsError):
            versioned.with_mike_provider(content.replace('mike', 'custom'))
        with self.assertRaises(versioned.VersionedDocsError):
            versioned.selector_changes(self.checkout, '1.3')

    def test_previews_require_pinned_commits(self):
        with self.assertRaisesRegex(versioned.VersionedDocsError, 'full reviewed documentation commit SHAs'):
            versioned.build_versions(self.checkout, 'main', 'b' * 40, 'previous', self.root / 'preview')

    def test_sitemap_root_preserves_explicit_html_links_for_other_pages(self):
        sitemap = self.root / 'sitemap.xml'
        compressed = sitemap.with_suffix('.xml.gz')
        root = 'https://docs.percona.com/percona-clustersync-for-mongodb/1.2.0/'
        content = f'<urlset><loc>{root}index.html</loc><loc>{root}usage/index.html</loc></urlset>'
        sitemap.write_text(content)
        compressed.write_bytes(gzip.compress(content.encode()))
        versioned.normalize_homepage_sitemap(sitemap, '1.2.0')
        versioned.normalize_homepage_sitemap(sitemap, '1.2.0')
        expected = f'<urlset><loc>{root}</loc><loc>{root}usage/index.html</loc></urlset>'
        self.assertEqual(sitemap.read_text(), expected)
        self.assertEqual(gzip.decompress(compressed.read_bytes()).decode(), expected)
