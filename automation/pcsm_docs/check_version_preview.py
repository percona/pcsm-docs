"""Check the generated site under the same URL prefix used by the PCSM docs."""

import argparse
import os
import re
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tarfile
import tempfile
from threading import Thread

PREFIX = 'percona-clustersync-for-mongodb'
HOSTED = f'https://docs.percona.com/{PREFIX}/'


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@contextmanager
def serve(archive):
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(archive) as site:
            site.extractall(Path(tmp) / PREFIX, filter='data')
        handler = partial(QuietHandler, directory=tmp)
        with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                yield f'http://127.0.0.1:{server.server_port}/{PREFIX}/'
            finally:
                server.shutdown()
                thread.join()


def check(base, previous, release, latest):
    from playwright.sync_api import expect, sync_playwright

    slots = {s: '.'.join(s.split('.')[:2]) for s in (previous, release)}
    default = previous if latest == 'previous' else release
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='chrome')
        page = browser.new_page(viewport={'width': 1440, 'height': 960})
        page.set_default_timeout(10000)
        page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        errors = []
        page.on('response', lambda r: errors.append((r.status, r.url)) if r.status >= 400 else None)
        metadata = page.request.get(base + 'versions.json', max_redirects=0)
        if metadata.status != 200:
            raise RuntimeError(f'Expected versions.json at {base}, got HTTP {metadata.status}')
        versions = {v['version']: v for v in metadata.json()}
        if [key for key, v in versions.items() if 'latest' in v.get('aliases', [])] != [default]:
            raise RuntimeError('Incorrect latest alias')
        for slot, label in slots.items():
            if versions[slot]['title'] != label:
                raise RuntimeError(f'Incorrect selector title for {slot}')

        menu = page.locator('.md-version')
        active = menu.locator('[aria-current="true"]')

        def verify(path, slot):
            expect(page).to_have_url(base + path)
            expect(menu.locator('.md-version__current')).to_have_text(slots[slot])
            expect(active).to_have_count(1)
            expect(active).to_have_text(slots[slot])
            print(f'Verified {path} with {slots[slot]} selected')

        def switch(slot):
            menu.hover()
            target = menu.get_by_role('link', name=slots[slot], exact=True)
            target.hover()
            expect(active).to_be_visible()
            if active.evaluate("a => getComputedStyle(a, '::after').content") in ('none', 'normal'):
                raise RuntimeError('Active selector check mark is missing')
            target.click()

        for path in ('', 'latest/', previous + '/', release + '/', 'install/usage.html?ref=test#bookmark',
                     'release-notes/1.2.0.html'):
            page.goto(base + path, wait_until='commit')
            if path in (previous + '/', release + '/'):
                verify(path, path.rstrip('/'))
            else:
                verify('latest/' + ('' if path == 'latest/' else path), default)
        usage = '/install/usage.html'
        page.goto(base + release + usage)
        verify(release + usage, release)
        for slot in (previous, release):
            switch(slot)
            verify(slot + usage, slot)

        # Use an actual release-only page, when one exists, to test Material's fallback.
        from xml.etree import ElementTree

        def sitemap(slot):
            url = base + slot + '/sitemap.xml'
            root = ElementTree.fromstring(page.request.get(url).body())
            return {entry.text.split('/' + slot + '/', 1)[1] for entry in root.findall('.//{*}loc')
                    if entry.text and '/' + slot + '/' in entry.text and entry.text.endswith('.html')}

        unique = sorted(sitemap(release) - sitemap(previous))
        if unique:
            page.goto(base + release + '/' + unique[0])
            verify(release + '/' + unique[0], release)
            switch(previous)
            verify(previous + '/', previous)
        else:
            print('No release-only page in the sitemaps. Fallback not exercised.')
        browser.close()
        if errors:
            raise RuntimeError(f'Preview resource errors: {errors[:5]}')
        return bool(unique)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--archive', type=Path)
    source.add_argument('--hosted', action='store_true')
    parser.add_argument('--latest', choices=['previous', 'release'], default='previous')
    args = parser.parse_args()
    # Read the actual version slots from the two pinned inputs, independent of the generated metadata.
    from versioned_docs import git, release_value

    def source_slot(name):
        sha = os.environ[name]
        if not re.fullmatch('[0-9a-f]{40}', sha):
            raise ValueError(f'{name} must be a full reviewed commit SHA')
        version = release_value(git(Path.cwd(), 'show', sha + ':variables.yml')).group(2)
        return version.rsplit('.', 1)[0] + '.0'

    inputs = (source_slot('PREVIOUS_SHA'), source_slot('RELEASE_SHA'), args.latest)
    if args.hosted:
        check(HOSTED, *inputs)
    else:
        with serve(args.archive) as origin:
            check(origin, *inputs)
