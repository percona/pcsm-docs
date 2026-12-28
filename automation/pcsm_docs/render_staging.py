"""Verify the PCSM Render snapshot and report only on its exact source revisions."""

from concurrent.futures import ThreadPoolExecutor
from functools import cache
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, build_opener

from check_version_preview import PREFIX, check
from versioned_docs import git
from worker import (AUTOMATION_PR_MARKER, RENDER_END as END, RENDER_START as START,
                    REPO, gh, job_summary, workflow_run_url)

BRANCH = 'staging/pcsm-version-preview'
SHA = r'[0-9a-f]{40}'


def staging_url():
    url = os.environ['PCSM_RENDER_STAGING_URL'].rstrip('/') + '/'
    if not re.fullmatch(r'https://pcsm-[a-z0-9-]*stag(?:e|ing)[a-z0-9-]*\.onrender\.com/' + PREFIX + '/', url):
        raise ValueError('Expected a PCSM staging site on Render with the documentation prefix.')
    return url


def sources(message):
    """Read the two source lines from the staging commit, including combined previews."""
    rows = re.findall(rf'^(\d+\.\d+) sources? ({SHA}(?: and {SHA})*)$', message, re.M)
    if len(rows) != 2 or rows[0][0] == rows[1][0]:
        raise ValueError('Expected two distinct staging series with full source commits.')
    return {series + '.0': revisions.split(' and ') for series, revisions in rows}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def page_content(data):
    # Render strips analytics and inserts noindex metadata around the documentation.
    main = re.search(rb'<main\b.*?</main>', data, re.S)
    if not main:
        raise ValueError('Missing documentation content.')
    return main[0]


def retry_window():
    # Count the shared retry window from the first error, not from the first file.
    @cache
    def deadline():
        return time.monotonic() + 120
    return deadline


def read_staged_file(base, path, limit, deadline):
    """A deployed revision marker can be available before every static file."""
    opener = build_opener(NoRedirect)
    delays = iter((3, 8, 20, 30))
    while True:
        try:
            with opener.open(base + path, timeout=30) as response:
                return response.read(limit)
        except HTTPError as error:
            error.close()
            delay = next(delays, None)
            if (error.code not in {404, 502, 503, 504} or delay is None
                    or time.monotonic() + delay > deadline()):
                raise RuntimeError(f'Render returned HTTP {error.code} for {path}.') from error
            print(f'Render returned HTTP {error.code} for {path}. Retrying in {delay}s.', flush=True)
            time.sleep(delay)


def compare_snapshot(base, revision, slots, *, complete=False):
    # The isolated tree already contains the exact HTML served by Render, including
    # the materialized latest alias, legacy redirects, assets and metadata.
    scope = [] if complete else list(slots)
    paths = git(Path.cwd(), 'ls-tree', '-r', '--name-only', revision, '--', *scope).splitlines()
    pages = [p for p in paths if p.endswith('.html') and p.split('/')[0] in slots]
    assets = [f'{slot}/{asset}' for slot in slots for asset in
              ('index.html', 'js/version-selector.js', 'css/version-selector.css', 'sitemap.xml')]
    if complete:
        assets.extend(['latest/index.html', 'revision.json', 'versions.json', 'index.html'])
    if not set(assets).issubset(paths):
        raise ValueError('Incomplete staging snapshot.')

    # Share a retry window across workers so widespread 404s cannot stall the job.
    deadline = retry_window()

    def compare(path):
        if not re.fullmatch(r'[\w./-]+', path) or '..' in path:
            raise ValueError('Unexpected staging path.')
        expected = subprocess.check_output(['git', 'show', f'{revision}:{path}'])
        limit = len(expected) + 1 if complete else 8 * 1024 * 1024
        actual = read_staged_file(base, path, limit, deadline)
        if not complete and path.endswith('.html'):
            expected, actual = page_content(expected), page_content(actual)
        if expected != actual:
            raise ValueError(f'Render differs from the staging snapshot at {path}.')

    checked = paths if complete else sorted(set(pages + assets + ['versions.json']))
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(compare, checked))
    print(f'Compared {len(checked)} deployed files, including {len(pages)} versioned HTML pages.')
    return len(pages)


def result(slots, latest, count, fallback, *, base=None):
    base = base or staging_url()
    links = ' · '.join(f'[PCSM {slot[:-2]}]({base}{slot}/)' for slot in slots)
    current = list(slots)[0 if latest == 'previous' else 1][:-2]
    checks = 'the active check mark, switching both ways and bookmarks'
    if fallback:
        checks += ', plus missing-page fallback'
    run = workflow_run_url()
    evidence = f' [Test run]({run})' if run else ''
    return (f'### Render staging\n\n{links}\n\n'
            f'**Passed.** {count} pages matched the staging snapshot. Chrome verified {checks}. '
            f'`latest` opens {current}.{evidence}')


def verify():
    base = staging_url()
    ref = 'refs/remotes/origin/' + BRANCH
    revision = git(Path.cwd(), 'rev-parse', ref).strip()
    slots = sources(git(Path.cwd(), 'log', '-1', '--format=%B', revision))
    previous, release = slots
    if os.getenv('RELEASE_SHA') and (os.environ['RELEASE_SHA'] not in slots[release]
                                    or os.environ['PREVIOUS_SHA'] not in slots[previous]):
        job_summary('Render staging has different source commits. Skipped the hosted checks and PR update.')
        return
    drafts = os.getenv('DRAFTS', '').split()
    if drafts and all(':' in entry and entry.split(':')[1] not in slots[release] for entry in drafts):
        job_summary('The new draft is not on Render staging yet. Skipped the PR update.')
        return
    latest = os.getenv('LATEST') or 'previous'
    count = compare_snapshot(base, revision, slots)
    fallback = check(base, previous, release, latest)
    report = result(slots, latest, count, fallback)
    print(report)
    job_summary(report)
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        print(f'revision={revision}\npages={count}\nfallback={int(fallback)}', file=out)


def automation_body(body):
    # Stacked drafts carry an additional event marker before the normal header.
    body = re.sub(r'\A<!-- pcsm-docs-stack:[0-9a-f]{64}:[12] -->\r?\n', '', body or '')
    return body.startswith(AUTOMATION_PR_MARKER)


def updated_body(pr, sha, report):
    body = pr.get('body') or ''
    if (pr['state'] != 'open' or pr['head']['sha'] != sha or
            (pr['head'].get('repo') or {}).get('full_name') != REPO or
            pr['user']['login'] != 'percona-pcsm-docs-automation[bot]' or
            not automation_body(body)):
        return body
    section = f'{START}\n{report} · Tested `{sha[:12]}`\n{END}'
    if START not in body and END not in body:
        if '### Render staging' in body:
            return body  # Preserve hand-written staging notes.
        return body.rstrip() + '\n\n' + section
    before, _, rest = body.partition(START)
    _, closing, after = rest.partition(END)
    if not closing or body.count(START) != 1 or body.count(END) != 1:
        raise ValueError('Ambiguous Render staging section. Leaving the description unchanged.')
    return before + section + after


def publish():
    if os.environ['GITHUB_REF'] != 'refs/heads/main' or os.environ['GITHUB_REPOSITORY'] != REPO:
        raise ValueError('Only the default branch can update PR descriptions.')
    revision = os.environ['REVISION']
    snapshot = gh('commits/' + BRANCH)
    if snapshot['sha'] != revision:
        raise ValueError('Staging changed after verification. Rerun the preview.')
    slots = sources(snapshot['commit']['message'])
    report = result(slots, os.getenv('LATEST') or 'previous', int(os.environ['PAGES']),
                    os.environ['FALLBACK'] == '1')
    drafts = {int(s.split(':')[0]) for s in os.getenv('DRAFTS', '').split()}
    for sha in list(slots.values())[1]:
        if os.getenv('RELEASE_SHA') and sha != os.environ['RELEASE_SHA']:
            continue
        for candidate in gh(f'commits/{sha}/pulls'):
            number = candidate['number']
            if drafts and number not in drafts:
                continue
            path = f'pulls/{number}'
            pr = gh(path)
            body = updated_body(pr, sha, report)
            if body != (pr.get('body') or ''):
                gh(path, 'PATCH', {'body': body})
                job_summary(f'Updated Render checks in #{number} for `{sha[:12]}`.')


if __name__ == '__main__':
    {'verify': verify, 'publish': publish}[sys.argv[1]]()
