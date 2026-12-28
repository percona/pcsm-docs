"""Build, stage and verify one pinned documentation draft. No production deployment path."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import time
from urllib.error import URLError
from urllib.request import build_opener

from check_version_preview import PREFIX, check, serve
from render_staging import (NoRedirect, SHA, automation_body, compare_snapshot,
                            read_staged_file, result, retry_window, updated_body)
from versioned_docs import RELEASE, build_versions, git
from worker import (RENDER_END, RENDER_PENDING, RENDER_START,
                    REPO, gh, job_summary, workflow_run_url)

STAGE = 'staging/pcsm-draft-previews'
META = """<meta name="robots" content="noindex,nofollow,noarchive">
<meta http-equiv="Content-Security-Policy" content="script-src 'self' 'unsafe-inline'; connect-src 'self'; form-action 'none'; frame-src 'none'; object-src 'none'; img-src 'self' data: blob:">
"""


def output(**values):
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        for name, value in values.items():
            print(f'{name}={value}', file=out)


def target(number, expected=''):
    if not re.fullmatch(r'[1-9]\d*', number):
        raise ValueError('Invalid PR number.')
    pr = gh(f'pulls/{number}')
    head, base = pr['head'], pr['base']
    if (pr['state'] != 'open' or pr['user']['login'] != 'percona-pcsm-docs-automation[bot]'
            or (head.get('repo') or {}).get('full_name') != REPO or not head['ref'].startswith('automation/')
            or not automation_body(pr.get('body'))
            or not re.fullmatch(SHA, head['sha']) or (expected and head['sha'] != expected)):
        raise ValueError('Expected an open, unchanged automation PR in the documentation repository.')
    release = base['ref']
    if head['ref'] == release + '-part-2' and release.startswith('automation/'):
        parents = gh(f'commits/{base["sha"]}/pulls')
        parent, = [p for p in parents if p['head']['ref'] == release and p['head']['sha'] == base['sha']]
        release = parent['base']['ref']
    if not RELEASE.fullmatch(release):
        raise ValueError('Expected a versioned documentation branch.')
    return pr, release


def previous_branch(release, branches):
    series = tuple(map(int, release.split('.')[:2]))
    candidates = [tuple(map(int, b.split('.'))) for b in branches if RELEASE.fullmatch(b)]
    earlier = [b for b in candidates if b[:2] < series]
    if not earlier:
        raise ValueError('No previous documentation series is available.')
    return '.'.join(map(str, max(earlier)))


def resolve():
    location_host = os.environ['PCSM_DRAFT_RENDER_URL']
    if not location_host:
        raise ValueError('Configure PCSM_DRAFT_RENDER_URL before requesting a preview.')
    number = os.environ['PR_NUMBER']
    pr, release = target(number, os.getenv('EXPECTED_HEAD', ''))
    refs = git('.', 'for-each-ref', '--format=%(refname:strip=3)', 'refs/remotes/origin').splitlines()
    previous = previous_branch(release, refs)
    baseline = git('.', 'rev-parse', 'refs/remotes/origin/' + previous).strip()
    head = pr['head']['sha']
    print(f'Preview PR #{number} at {head} as {release} with {previous} at {baseline}')
    output(head=head, baseline=baseline, previous=previous, release=release)


def slots():
    return tuple(os.environ[name].rsplit('.', 1)[0] + '.0' for name in ('PREVIOUS', 'RELEASE'))


def location():
    host = os.environ['PCSM_DRAFT_RENDER_URL'].rstrip('/')
    number, head = os.environ['PR_NUMBER'], os.environ['HEAD_SHA']
    if (not re.fullmatch(r'https://pcsm-draft-staging(?:-[a-z0-9]+)?\.onrender\.com', host)
            or not re.fullmatch(r'[1-9]\d*', number) or not re.fullmatch(SHA, head)):
        raise ValueError('Invalid draft staging destination.')
    path = f'pr-{number}/{head}/{PREFIX}'
    return 'public/' + path, f'{host}/{path}/'


def build():
    folder = Path(os.environ['RUNNER_TEMP']) / 'draft'
    build_versions(Path.cwd(), os.environ['BASELINE'], os.environ['HEAD_SHA'], 'previous', folder,
                   preview_release=os.environ['RELEASE'])
    with serve(folder / 'site.tar') as origin:
        check(origin, *slots(), 'previous')


def prepare(html):
    html = re.sub(r'<script\b[^>]*(?:src="(?:https?://|[^"]*/(?:rating|consent|kapa|init-algolia)\.js)'
                  r'|id="__analytics")[^>]*>.*?</script>', '', html, flags=re.S)
    tag = '<head>' if '<head>' in html else '<meta charset="utf-8">'
    if tag not in html:
        raise ValueError('Cannot disable indexing on a generated page.')
    return html.replace(tag, tag + META, 1)


def package(archive, destination, default):
    """Extract data files only. Materialize Mike's latest alias for Render."""
    with tarfile.open(archive) as site:
        for entry in site:
            if entry.name == 'latest' and entry.issym() and entry.linkname == default:
                continue
            if entry.name == '.nojekyll':
                continue
            parts = Path(entry.name).parts
            if (not (entry.isfile() or entry.isdir()) or entry.name.startswith('/')
                    or any(part.startswith('.') for part in parts)):
                raise ValueError('Unsafe preview archive entry.')
            site.extract(entry, destination, filter='data')
    for page in destination.rglob('*.html'):
        page.write_text(prepare(page.read_text(encoding='utf-8')), encoding='utf-8')
    shutil.copytree(destination / default, destination / 'latest')


def stage():
    path, _ = location()
    root = Path('staging')
    if git(root, 'branch', '--show-current').strip() != STAGE:
        raise ValueError('Expected the isolated staging checkout.')
    folder = root / path
    if folder.resolve() != root.resolve() / path:
        raise ValueError('Unexpected staging directory.')
    if folder.exists():
        shutil.rmtree(folder)
    package(Path(os.environ['RUNNER_TEMP']) / 'draft/site.tar', folder, slots()[0])
    # A unique token prevents a previous deployment or a CDN cache hit from passing.
    token = os.environ['GITHUB_RUN_ID'] + '-' + os.environ['GITHUB_RUN_ATTEMPT']
    (folder / 'revision.json').write_text(json.dumps({'head': os.environ['HEAD_SHA'],
                                                     'baseline': os.environ['BASELINE'], 'run': token}))
    git(root, 'add', '-f', '--', path)
    git(root, '-c', 'user.name=github-actions[bot]', '-c', 'user.email=41898282+github-actions[bot]@users.noreply.github.com',
        'commit', '-m', 'Refresh isolated preview for draft ' + os.environ['PR_NUMBER'])
    # Other PRs may finish their builds in parallel. Never force-push over another preview.
    for attempt in range(3):
        try:
            git(root, 'push', 'origin', 'HEAD:refs/heads/' + STAGE)
            break
        except subprocess.CalledProcessError:
            if attempt == 2:
                raise
            git(root, 'fetch', '--depth=25', 'origin', 'refs/heads/' + STAGE)
            git(root, 'rebase', 'FETCH_HEAD')
    output(revision=git(root, 'rev-parse', 'HEAD').strip())


def wait_for_deployment():
    path, base = location()
    revision = os.environ['REVISION']
    tree = git('.', 'rev-parse', f'{revision}:{path}').strip()
    marker = git('.', 'show', f'{tree}:revision.json')
    expected = json.loads(marker)
    if (expected['head'] != os.environ['HEAD_SHA'] or expected['baseline'] != os.environ['BASELINE']
            or not re.fullmatch(r'\d+-\d+', expected['run'])):
        raise ValueError('Staged sources changed.')
    for _ in range(45):
        try:
            with build_opener(NoRedirect).open(base + 'revision.json?run=' + expected['run'], timeout=8) as r:
                if r.read(1024).decode() == marker:
                    break
        except URLError:
            pass
        time.sleep(8)
    else:
        raise TimeoutError('The new Render preview did not become available.')
    return base, tree


def verify():
    base, tree = wait_for_deployment()
    count = compare_snapshot(base, tree, slots(), complete=True)
    fallback = check(base, *slots(), 'previous')
    job_summary(result(slots(), 'previous', count, fallback, base=base))
    output(pages=count, fallback=int(fallback))


def preview_check(*, final=False):
    """Attach links to the draft head, independent of the workflow's own branch."""
    _, base = location()
    head = os.environ['HEAD_SHA']
    run = workflow_run_url()
    check_id = os.environ.get('PREVIEW_CHECK_ID', '')
    passed = final and os.environ['VERIFICATION'] == 'success'
    links = ' · '.join(f'[PCSM {slot[:-2]}]({base}{slot}/)' for slot in slots())
    if passed:
        title = 'Both Render previews passed verification'
        summary = result(slots(), 'previous', int(os.environ['PAGES']),
                         os.environ['FALLBACK'] == '1', base=base)
    elif final:
        title = 'Render preview verification did not complete successfully'
        summary = ((links + '\n\nBoth home pages opened. ') if check_id else '')
        summary += f'Full verification did not pass. [Inspect the workflow]({run}).'
    else:
        title = 'Both Render previews are available'
        summary = f'{links}\n\nChecking files and navigation. [View progress]({run}).'
    payload = {'name': 'Render preview', 'details_url': run,
               'output': {'title': title, 'summary': summary},
               'status': 'completed' if final else 'in_progress'}
    if final:
        payload['conclusion'] = 'success' if passed else 'failure'
    if check_id:
        if not check_id.isdigit():
            raise ValueError('Invalid preview check ID.')
        gh('check-runs/' + check_id, 'PATCH', payload)
    else:
        created = gh('check-runs', 'POST', dict(payload, head_sha=head))
        output(check_id=created['id'])
    job_summary(summary)


def links():
    base, tree = wait_for_deployment()
    deadline = retry_window()
    for slot in slots():
        expected = subprocess.check_output(['git', 'show', f'{tree}:{slot}/index.html'])
        actual = read_staged_file(base, slot + '/', len(expected) + 1, deadline)
        if actual != expected:
            raise ValueError(f'Unexpected Render home page for {slot}.')
    preview_check()


def report():
    number, head = os.environ['PR_NUMBER'], os.environ['HEAD_SHA']
    _, base = location()
    pr, release = target(number, head)
    if release != os.environ['RELEASE']:
        raise ValueError('PR base changed after verification.')
    if os.environ['VERIFICATION'] == 'success':
        text = result(slots(), 'previous', int(os.environ['PAGES']), os.environ['FALLBACK'] == '1', base=base)
        body = updated_body(pr, head, text)
    else:
        # Never replace an earlier successful report or reviewer notes on a failed rerun.
        if pr['body'].count(RENDER_PENDING) != 1:
            return
        failed = (f'{RENDER_START}\n**Render preview checks did not pass.** '
                  f'[View the workflow run]({workflow_run_url()}).\n{RENDER_END}')
        body = pr['body'].replace(RENDER_PENDING, failed)
    if body == pr['body']:
        job_summary('The description already contains staging notes. Left it unchanged.')
        return
    # The per-PR job lock serializes automated reruns. Detect human edits made
    # while preparing the report and leave the latest description untouched.
    current, current_release = target(number, head)
    if current_release != release or current['body'] != pr['body']:
        raise ValueError('The PR changed while preparing the report. Rerun the preview.')
    saved = gh(f'pulls/{number}', 'PATCH', {'body': body})
    if saved['body'] != body or saved['head']['sha'] != head:
        raise ValueError('Could not confirm the updated description and head.')
    job_summary(f'Updated the Render preview status on #{number} for {head[:12]}.')


if __name__ == '__main__':
    {'resolve': resolve, 'build': build, 'stage': stage, 'verify': verify, 'report': report,
     'links': links, 'finish-check': lambda: preview_check(final=True)}[sys.argv[1]]()
