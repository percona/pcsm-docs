import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import draft_preview as draft
import render_staging
import versioned_docs

SHA = 'a' * 40
HOST = 'https://pcsm-draft-staging.onrender.com'


def pr():
    return {'body': render_staging.AUTOMATION_PR_MARKER + '\nOriginal notes', 'state': 'open',
            'user': {'login': 'percona-pcsm-docs-automation[bot]'},
            'base': {'ref': '1.3.0'}, 'head': {'repo': {'full_name': draft.REPO},
                                             'ref': 'automation/example', 'sha': SHA}}


@patch.dict(os.environ, PR_NUMBER='12', HEAD_SHA=SHA, BASELINE='b' * 40, PREVIOUS='1.2.0',
            RELEASE='1.3.0', PCSM_DRAFT_RENDER_URL=HOST, PAGES='103', FALLBACK='1',
            GITHUB_RUN_ID='100', VERIFICATION='success', REVISION='c' * 40)
class DraftPreviewTests(unittest.TestCase):
    def test_baseline_uses_version_order_and_excludes_target_series(self):
        self.assertEqual(draft.previous_branch('1.11.1', ['1.9.0', '1.10.0', '1.11.0', '1.12.0', 'main']), '1.10.0')
        with self.assertRaises(ValueError):
            draft.previous_branch('1.2.0', ['1.2.0', '1.3.0'])

    @patch.object(draft, 'gh')
    def test_reject_untrusted_or_outdated_draft(self, api):
        api.return_value = pr()
        self.assertEqual(draft.target('12', SHA)[1], '1.3.0')
        for key, value in [('state', 'closed'), ('user', {'login': 'someone'}), ('body', 'Other'),
                           ('base', {'ref': 'main'}), ('head', dict(pr()['head'], repo=None))]:
            api.return_value = dict(pr(), **{key: value})
            with self.assertRaises(ValueError):
                draft.target('12')
        api.return_value = pr()
        with self.assertRaises(ValueError):
            draft.target('12', 'b' * 40)

    def test_staging_path_is_scoped_to_revision(self):
        path, url = draft.location()
        self.assertEqual(path, f'public/pr-12/{SHA}/{draft.PREFIX}')
        self.assertEqual(url, f'{HOST}/pr-12/{SHA}/{draft.PREFIX}/')
        for key, value in [('PR_NUMBER', '../main'), ('HEAD_SHA', 'main'),
                           ('PCSM_DRAFT_RENDER_URL', 'https://docs.percona.com'),
                           ('PCSM_DRAFT_RENDER_URL', HOST + '.example.org')]:
            with patch.dict(os.environ, {key: value}), self.assertRaises(ValueError):
                draft.location()

    def test_archive_copies_latest_without_analytics(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / 'site.tar'
            dest = Path(tmp) / 'public'
            with tarfile.open(archive, 'w') as t:
                data = b'<head><script id="__analytics">tracking()</script></head>'
                page = tarfile.TarInfo('1.2.0/index.html')
                page.size = len(data)
                t.addfile(page, io.BytesIO(data))
                alias = tarfile.TarInfo('latest')
                alias.type, alias.linkname = tarfile.SYMTYPE, '1.2.0'
                t.addfile(alias)
            draft.package(archive, dest, '1.2.0')
            html = (dest / 'latest/index.html').read_text()
            self.assertIn('noindex', html)
            self.assertNotIn('tracking()', html)
            self.assertFalse((dest / 'latest').is_symlink())

    def test_reject_traversal_and_unexpected_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / 'site.tar'
            for name in ('../bad', '.git/config', 'latest'):
                with tarfile.open(archive, 'w') as t:
                    item = tarfile.TarInfo(name)
                    if name == 'latest':
                        item.type, item.linkname = tarfile.SYMTYPE, '../elsewhere'
                    t.addfile(item)
                with self.assertRaises(ValueError):
                    draft.package(archive, Path(tmp) / 'public', '1.2.0')

    @patch.object(draft, 'git', return_value='main\n')
    def test_refuse_non_staging_checkout(self, git):
        with self.assertRaises(ValueError):
            draft.stage()
        git.assert_called_once()

    @patch.object(draft, 'git')
    @patch.object(draft, 'build_opener')
    @patch.object(draft.time, 'sleep')
    @patch.object(draft, 'check')
    def test_old_deployment_never_passes(self, check, sleep, opener, git):
        git.side_effect = ['tree', json.dumps({'head': SHA, 'baseline': 'b' * 40, 'run': '100-1'})]
        opener.return_value.open.return_value.__enter__.return_value.read.return_value = b'{}'
        with self.assertRaises(TimeoutError):
            draft.verify()
        check.assert_not_called()

    @patch.object(draft, 'gh')
    def test_only_report_on_unchanged_head(self, api):
        def respond(path, method='GET', data=None):
            self.assertEqual(path, 'pulls/12')
            if method == 'PATCH':
                self.assertEqual(list(data), ['body'])
                self.assertIn('Original notes', data['body'])
                self.assertIn('103 pages', data['body'])
                self.assertIn(f'{HOST}/pr-12/{SHA}/', data['body'])
                self.assertIn('actions/runs/100', data['body'])
                return dict(pr(), **data)
            return pr()
        api.side_effect = respond
        draft.report()
        self.assertEqual(api.call_count, 3)
        with patch.dict(os.environ, HEAD_SHA='d' * 40), self.assertRaises(ValueError):
            draft.report()
        self.assertEqual(api.call_count, 4)

    @patch.object(draft, 'gh')
    def test_pending_block_replaced_on_failure_and_later_success(self, api):
        current = pr()
        current['body'] += '\n\n' + draft.RENDER_PENDING + '\n\nReview notes.'

        def github(path, method='GET', data=None):
            if method == 'PATCH':
                current.update(data)
            return dict(current)

        api.side_effect = github
        with patch.dict(os.environ, VERIFICATION='failure', PAGES=''):
            draft.report()
        self.assertNotIn(draft.RENDER_PENDING, current['body'])
        self.assertIn('checks did not pass', current['body'])
        self.assertIn('actions/runs/100', current['body'])
        self.assertNotIn(HOST, current['body'])
        draft.report()
        self.assertNotIn('checks did not pass', current['body'])
        self.assertEqual(current['body'].count('### Render staging'), 1)
        self.assertEqual(current['body'].count(HOST), 2)
        self.assertTrue(current['body'].endswith('Review notes.'))
        completed = current['body']
        with patch.dict(os.environ, VERIFICATION='skipped', PAGES=''):
            draft.report()
        self.assertEqual(completed, current['body'])

    @patch.object(draft, 'gh')
    def test_pending_replacement_on_stacked_draft(self, api):
        current = pr()
        marker = '<!-- pcsm-docs-stack:' + 'e' * 64 + ':1 -->\n'
        current['body'] = marker + current['body'] + '\n\n' + draft.RENDER_PENDING
        api.return_value = current
        draft.target('12', SHA)
        body = render_staging.updated_body(current, SHA, 'Verified')
        self.assertTrue(body.startswith(marker + render_staging.AUTOMATION_PR_MARKER))
        self.assertNotIn(draft.RENDER_PENDING, body)
        self.assertIn('Verified', body)

    @patch.object(draft, 'gh')
    def test_concurrent_notes_block_update(self, api):
        api.side_effect = [pr(), dict(pr(), body=pr()['body'] + '\nAdditional reviewer notes')]
        with self.assertRaisesRegex(ValueError, 'changed while preparing'):
            draft.report()
        self.assertEqual([call.args for call in api.call_args_list], [('pulls/12',), ('pulls/12',)])

    @patch.object(versioned_docs, 'git')
    def test_draft_never_seeds_mike_from_publish(self, git):
        git.return_value = ''
        versioned_docs.initialize_build_branch('.', isolated=True)
        git.assert_called_once_with('.', 'branch', '--list', versioned_docs.LOCAL_PUBLISH_BRANCH)
        git.return_value = 'existing'
        with self.assertRaises(versioned_docs.VersionedDocsError):
            versioned_docs.initialize_build_branch('.', isolated=True)
        versioned_docs.initialize_build_branch('.', isolated=False)
        git.assert_called_with('.', 'branch', '--no-track', versioned_docs.LOCAL_PUBLISH_BRANCH,
                               'refs/remotes/origin/publish')

    @patch.object(render_staging, 'git')
    @patch.object(render_staging.subprocess, 'check_output', return_value=b'expected')
    @patch.object(render_staging, 'build_opener')
    def test_full_comparison_includes_alias_and_images(self, opener, read, git):
        slots = ('1.2.0', '1.3.0')
        files = ['index.html', 'versions.json', 'revision.json', 'latest/index.html',
                 'latest/usage.html', '1.3.0/logo.png']
        files += [slot + '/' + name for slot in slots for name in
                  ('index.html', 'js/version-selector.js', 'css/version-selector.css', 'sitemap.xml')]
        git.return_value = '\n'.join(files)
        for bad in ['latest/usage.html', '1.3.0/logo.png', 'index.html']:
            opener.return_value.open.side_effect = lambda url, timeout: io.BytesIO(
                b'stale' if url == HOST + '/' + bad else b'expected')
            with self.assertRaisesRegex(ValueError, bad):
                render_staging.compare_snapshot(HOST + '/', SHA, slots, complete=True)
        html = '<head></head><main>Same page</main>'
        read.return_value = draft.prepare(html).encode()
        opener.return_value.open.side_effect = lambda url, timeout: io.BytesIO(
            html.encode() if url.endswith('/1.2.0/index.html') else read.return_value)
        with self.assertRaisesRegex(ValueError, '1.2.0/index.html'):
            render_staging.compare_snapshot(HOST + '/', SHA, slots, complete=True)

    @patch.object(draft, 'output')
    @patch.object(draft, 'gh', return_value={'id': 45})
    def test_preview_check_on_draft_head(self, api, output):
        draft.preview_check()
        endpoint, method, data = api.call_args.args
        self.assertEqual((endpoint, method), ('check-runs', 'POST'))
        self.assertEqual(data['head_sha'], SHA)
        self.assertEqual(data['status'], 'in_progress')
        self.assertNotIn('conclusion', data)
        for slot in ('1.2.0/', '1.3.0/'):
            self.assertIn(f'{HOST}/pr-12/{SHA}/{draft.PREFIX}/{slot}', data['output']['summary'])
        output.assert_called_once_with(check_id=45)

    @patch.object(draft, 'gh')
    def test_check_retains_links_on_later_failure(self, api):
        for result in ('success', 'failure', 'cancelled'):
            with patch.dict(os.environ, PREVIEW_CHECK_ID='45', VERIFICATION=result):
                draft.preview_check(final=True)
            endpoint, method, data = api.call_args.args
            self.assertEqual((endpoint, method), ('check-runs/45', 'PATCH'))
            self.assertEqual(data['status'], 'completed')
            self.assertEqual(data['conclusion'], 'success' if result == 'success' else 'failure')
            summary = data['output']['summary']
            self.assertIn(HOST, summary)
            self.assertEqual('103 pages' in summary, result == 'success')

    @patch.object(draft, 'output')
    @patch.object(draft, 'gh', return_value={'id': 46})
    def test_no_links_if_deployment_failed(self, api, output):
        with patch.dict(os.environ, PREVIEW_CHECK_ID='', VERIFICATION='skipped'):
            draft.preview_check(final=True)
        data = api.call_args.args[2]
        self.assertEqual(data['conclusion'], 'failure')
        self.assertNotIn(HOST, data['output']['summary'])

    @patch.object(draft, 'wait_for_deployment', return_value=(HOST + '/', 'tree'))
    @patch.object(draft.subprocess, 'check_output', return_value=b'expected')
    @patch.object(draft, 'read_staged_file', side_effect=[b'expected', b'stale'])
    @patch.object(draft, 'preview_check')
    def test_links_require_both_live_homepages(self, check, get, read, wait):
        with self.assertRaisesRegex(ValueError, '1.3.0'):
            draft.links()
        check.assert_not_called()

    def test_workflow_isolation(self):
        workflows = Path(__file__).parents[2] / '.github/workflows'
        flow = (workflows / 'draft-preview.yml').read_text()
        self.assertNotIn('publish-docs', flow)
        self.assertNotIn('refs/heads/publish', flow)
        self.assertIn('ref: staging/pcsm-draft-previews', flow)
        self.assertIn('needs: [resolve, verify]', flow)
        self.assertEqual(flow.count('contents: write'), 1)
        self.assertEqual(flow.count('pull-requests: write'), 1)
        self.assertIn('gh workflow run render-staging.yml', (workflows / 'pcsm-documentation.yml').read_text())
