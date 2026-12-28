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
        (self.checkout / 'docs/css').mkdir(parents=True)
        (self.checkout / 'docs/js').mkdir()
        (self.checkout / versioned.ABOUT).write_text(
            '# About\n\n## Versions\n\n' + versioned.OLD_GUIDE + '\n\n## Report\n\nKeep this.\n')
        self.info = {'release': '1.3.0', 'sha': 'base', 'issue': {'key': 'PCSM-517', 'fields': {
            'summary': '[Doc] Implement version selector for PCSM'}}}
        self.evidence = {'documentation_only': True, 'implementation_prs': [], 'jira': {
            'url': worker.SITE + '/browse/PCSM-517', 'description': {
                'type': 'doc', 'content': [{'type': 'text', 'text': 'Update mkdocs-base.yml, variables.yml, and .github/workflows/.'}]}}}

    def test_doc_only_selector_draft_builds_and_includes_configuration(self):
        snapshots = []

        def build(checkout, destination, image):
            snapshots.append((checkout / 'mkdocs-base.yml').read_text())

        with patch.object(worker, 'vale_alerts', return_value=[]), patch.object(worker, 'command'), patch.object(worker, 'build_image', return_value='image'), \
                patch.object(worker, 'build_docs', side_effect=build), patch.object(worker, 'validate_rendered_links') as links, \
                patch.object(worker, 'model_response') as model:
            proposal, changes = worker.draft_and_build(self.info, self.evidence, self.root)
        model.assert_not_called()
        links.assert_called_once_with(self.root / 'baseline', self.root / 'site')
        self.assertTrue(proposal['_versioned_docs'])
        self.assertEqual(set(changes), {'mkdocs-base.yml', 'variables.yml', versioned.ABOUT,
                                        'docs/css/version-selector.css', 'docs/js/version-selector.js'})
        self.assertEqual(snapshots, ['site_name: PCSM\nextra:\n  analytics: enabled\n', changes['mkdocs-base.yml']])
        self.assertIn('  version:\n    provider: mike\n  analytics: enabled\n', snapshots[1])
        self.assertEqual(changes['variables.yml'], "release: '1.3.0' # current\ndate:\n  v1_2_0: '2026-12-21'\n")
        self.assertTrue(changes[versioned.ABOUT].endswith('## Report\n\nKeep this.\n'))
        self.assertIn('[release notes](release-notes.md)', changes[versioned.ABOUT])
        workflow = (Path(__file__).resolve().parents[2] / '.github/workflows/publish-docs.yml').read_text()
        self.assertIn('workflow_dispatch:', workflow)
        self.assertIn("if: github.ref == 'refs/heads/main' && inputs.mode == 'publish'", workflow)
        self.assertIn('default: preview', workflow)
        self.assertIn('check_version_preview.py', workflow)
        self.assertLess(workflow.index('check_version_preview.py'), workflow.index('actions/upload-artifact'))
        self.assertIn("inputs.mode == 'preview' || github.ref == 'refs/heads/main'", workflow)
        self.assertEqual(versioned.selector_changes(self.checkout, '1.3.0'), {})

    def test_unrelated_requests_keep_the_normal_docs_scope(self):
        description = 'Update mkdocs-base.yml, variables.yml, and .github/workflows/.'
        for summary, requirements in [('[Doc] Describe the version selector', 'Update docs/about-docs.md.'),
                                      ('Implement version selector', description),
                                      ('[Doc] Fix links', description)]:
            with self.subTest(summary=summary):
                self.assertFalse(versioned.selector_requested({'fields': {'summary': summary}}, requirements))

    def test_workflow_files_are_never_part_of_release_drafts(self):
        workflow = self.checkout / '.github/workflows/publish-docs.yml'
        workflow.parent.mkdir(parents=True)
        workflow.write_text('name: Existing custom deployment\n')
        self.assertFalse(any(name.startswith('.github/') for name in
                             versioned.selector_changes(self.checkout, '1.3.0')))

    def test_missing_assets_and_existing_fonts(self):
        (self.checkout / 'docs/fonts').mkdir()
        (self.checkout / 'docs/fonts/Poppins-Regular.ttf').touch()
        (self.checkout / 'docs/css/percona.css').touch()
        (self.checkout / 'mkdocs-base.yml').write_text(
            'extra_css:\n  - css/landing.css\n  - css/percona.css\n  - css/other.css\n')
        (self.checkout / versioned.DESIGN).write_text(
            'src: url("../fonts/Poppins-Regular.ttf");\nsrc: url("../fonts/Poppins-SemiBold.ttf");')
        changes = versioned.selector_changes(self.checkout, '1.3.0')
        self.assertIn('css/percona.css', changes['mkdocs-base.yml'])
        self.assertIn('css/other.css', changes['mkdocs-base.yml'])
        self.assertNotIn('css/landing.css', changes['mkdocs-base.yml'])
        self.assertIn('Poppins-Regular.ttf', changes[versioned.DESIGN])
        self.assertIn('local("Poppins-SemiBold")', changes[versioned.DESIGN])

    def test_preserve_custom_versions_guidance(self):
        text = '## Versions\n\nSelect a version.\n'
        self.assertEqual(versioned.version_guide(text), text)
        old = '## Versions\n\n' + versioned.OLD_GUIDE.replace('bug fixes', 'custom fixes')
        with self.assertRaises(versioned.VersionedDocsError):
            versioned.version_guide(old)

    def test_legacy_redirects_preserve_paths_and_do_not_change_slots(self):
        slot = self.root / '1.2.0'
        (slot / 'install').mkdir(parents=True)
        (self.root / 'latest').symlink_to(slot)
        (self.root / 'index.html').write_text('Mike root')
        for name in ('index.html', '404.html', 'install/usage.html', 'about-docs.html'):
            (slot / name).write_text('page')
        for _ in range(2):
            versioned.legacy_redirects(self.root, slot.name)
        redirect = (self.root / 'install/usage.html').read_text()
        self.assertIn('../latest/install/usage.html', redirect)
        self.assertIn('location.search + location.hash', redirect)
        self.assertIn('"latest/about-docs.html"', (self.root / 'about-docs.html').read_text())
        self.assertEqual((self.root / 'latest/install/usage.html').read_text(), 'page')
        self.assertEqual((self.root / 'index.html').read_text(), 'Mike root')
        self.assertFalse((self.root / '404.html').exists())
        (self.root / 'install/usage.html').write_text('maintained page')
        with self.assertRaises(versioned.VersionedDocsError):
            versioned.legacy_redirects(self.root, slot.name)

    def test_previous_selector_draft_and_custom_editorial_changes(self):
        previous = '## Versions\n\n' + versioned.PREVIOUS_GUIDE
        updated = versioned.version_guide(previous)
        self.assertIn('check mark', updated)
        self.assertIn('latest published release', updated)
        self.assertNotIn('at the top', updated)
        self.assertNotIn('new features', updated)
        self.assertEqual(versioned.version_guide(updated), updated)
        self.assertEqual(versioned.version_guide(previous + ' Custom.'), previous + ' Custom.')

    def test_repeated_asset_injection_and_conflicts(self):
        original = 'extra_css:\n  - css/site.css\nextra_javascript:\n  - js/site.js\n'
        config = versioned.with_selector_assets(original)
        self.assertEqual(versioned.with_selector_assets(config), config)
        for asset in ['css/site.css', 'js/site.js', *versioned.SELECTOR_ASSETS.values()]:
            self.assertEqual(config.count(asset), 1)
        (self.checkout / 'docs/js/version-selector.js').write_text('custom')
        with self.assertRaisesRegex(versioned.VersionedDocsError, 'existing selector asset'):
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
