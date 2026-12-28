"""Prepare and preview the PCSM docs' PBM-style version selector."""

import argparse
import gzip
import json
from pathlib import Path
import re
import subprocess
import tempfile


WORKFLOW = '.github/workflows/publish-docs.yml'
WORKFLOW_TEMPLATE = Path(__file__).with_name('publish-versioned-docs.yml')
WORKFLOW_MARKER = '# Managed by PCSM documentation automation.'
LOCAL_PUBLISH_BRANCH = 'pcsm-versioned-docs-build'
RELEASE = re.compile(r'[0-9]+\.[0-9]+\.[0-9]+')
RELEASE_LINE = re.compile(r"(?m)^release:[ \t]*(['\"]?)([0-9]+\.[0-9]+\.[0-9]+)\1([ \t]*(?:#[^\n]*)?)$")


class VersionedDocsError(ValueError):
    """A configuration or release baseline needs review."""


def selector_requested(issue, description):
    summary = issue['fields'].get('summary', '')
    return (re.match(r'^\[Doc\]\s+.*\bversion selector\b', summary, re.IGNORECASE) is not None
            and all(path in description for path in ('mkdocs-base.yml', 'variables.yml', '.github/workflows/')))


def release_value(content):
    matches = list(RELEASE_LINE.finditer(content))
    if len(matches) != 1:
        raise VersionedDocsError('variables.yml must contain one major.minor.patch release value.')
    return matches[0]


def with_mike_provider(content):
    extra = list(re.finditer(r'(?m)^extra:[ \t]*(?:#[^\n]*)?\n', content))
    if not extra:
        if re.search(r'(?m)^extra:', content):
            raise VersionedDocsError('mkdocs-base.yml uses an unsupported extra mapping format.')
        return content.rstrip('\n') + '\n\nextra:\n  version:\n    provider: mike\n'
    if len(extra) != 1:
        raise VersionedDocsError('mkdocs-base.yml contains multiple extra mappings.')
    offset = extra[0].end()
    body = re.split(r'(?m)^[^\s#]', content[offset:], maxsplit=1)[0]
    version = re.search(r'(?m)^  version:[ \t]*(?:#[^\n]*)?\n', body)
    if version:
        version_body = re.split(r'(?m)^  \S', body[version.end():], maxsplit=1)[0]
        if re.search(r'(?m)^    provider:[ \t]*[\'\"]?mike[\'\"]?[ \t]*(?:#[^\n]*)?$', version_body):
            return content
        raise VersionedDocsError('Review the existing extra.version configuration before enabling Mike.')
    if re.search(r'(?m)^  version:', body):
        raise VersionedDocsError('mkdocs-base.yml uses an unsupported extra.version mapping format.')
    return content[:offset] + '  version:\n    provider: mike\n' + content[offset:]


def selector_changes(checkout, release):
    """Build the draft from fixed transformations and a reviewed workflow template."""
    if not RELEASE.fullmatch(release):
        raise VersionedDocsError('A version selector draft requires a major.minor.patch Jira Fix Version.')
    paths = ('mkdocs-base.yml', 'variables.yml', WORKFLOW)
    originals = {}
    for name in paths:
        path = checkout / name
        if not path.resolve().is_relative_to(checkout.resolve()) or path.is_symlink():
            raise VersionedDocsError('Version selector files must be regular paths in the documentation checkout.')
        if path.exists():
            originals[name] = path.read_text(encoding='utf-8')
    if any(name not in originals for name in paths[:2]):
        raise VersionedDocsError('The release checkout must contain mkdocs-base.yml and variables.yml.')
    workflow = WORKFLOW_TEMPLATE.read_text(encoding='utf-8')
    if WORKFLOW in originals and not originals[WORKFLOW].startswith(WORKFLOW_MARKER + '\n'):
        raise VersionedDocsError('A separately maintained publish-docs.yml workflow requires manual review.')
    variables = originals['variables.yml']
    marked = release_value(variables)
    candidates = {'mkdocs-base.yml': with_mike_provider(originals['mkdocs-base.yml']),
                  'variables.yml': variables[:marked.start(2)] + release + variables[marked.end(2):],
                  WORKFLOW: workflow}
    return {name: body for name, body in candidates.items() if body != originals.get(name)}


def git(checkout, *args):
    return subprocess.run(['git', '-C', str(checkout), *args], check=True, text=True, stdout=subprocess.PIPE).stdout


def normalize_homepage_sitemap(sitemap, slot):
    """Give Material a sitemap root for sites that use explicit .html URLs."""
    content = sitemap.read_text(encoding='utf-8')
    home = rf'(<loc>https?://[^<\s]+/{re.escape(slot)}/)'
    updated, count = re.subn(home + r'index\.html(</loc>)', r'\1\2', content)
    if count == 0 and re.search(home + r'</loc>', content):
        return
    if count != 1:
        raise VersionedDocsError(f'Expected one homepage entry in the sitemap for {slot}.')
    sitemap.write_text(updated, encoding='utf-8')
    compressed = sitemap.with_suffix('.xml.gz')
    if compressed.exists():
        compressed.write_bytes(gzip.compress(updated.encode('utf-8'), mtime=0))


def build_versions(checkout, previous_sha, release_sha, latest, output):
    """Build both pinned sources into a local Mike branch and export the preview."""
    if not all(re.fullmatch(r'[0-9a-f]{40}', sha) for sha in (previous_sha, release_sha)):
        raise VersionedDocsError('Use full reviewed documentation commit SHAs for both versions.')
    if latest not in {'previous', 'release'}:
        raise VersionedDocsError('Choose previous or release for the latest alias.')
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='pcsm-versioned-docs-') as temp:
        baseline = Path(temp) / 'previous'
        current = Path(temp) / 'release'
        sources = {'previous': (baseline, previous_sha), 'release': (current, release_sha)}
        worktrees = []
        try:
            versions = {}
            for name, (source, sha) in sources.items():
                git(checkout, 'worktree', 'add', '--detach', str(source), sha)
                worktrees.append(source)
                versions[name] = tuple(map(int, release_value(
                    (source / 'variables.yml').read_text(encoding='utf-8')).group(2).split('.')))
            if versions['previous'][:2] >= versions['release'][:2]:
                raise VersionedDocsError('The previous ref must contain an older documentation series.')
            if git(checkout, 'for-each-ref', '--format=%(refname)', 'refs/remotes/origin/publish').strip():
                git(checkout, 'branch', '--no-track', LOCAL_PUBLISH_BRANCH, 'refs/remotes/origin/publish')
            expected = {}
            for name, (source, _) in sources.items():
                config = source / 'mkdocs-base.yml'
                config.write_text(with_mike_provider(config.read_text(encoding='utf-8')), encoding='utf-8')
                major, minor, _ = versions[name]
                series = f'{major}.{minor}'
                slot = f'{series}.0'
                expected[slot] = series, name == latest
                aliases = ['latest', '--update-aliases'] if latest == name else []
                subprocess.run(['mike', 'deploy', slot, *aliases, '--title', series, '--allow-empty',
                                '--branch', LOCAL_PUBLISH_BRANCH, '--ignore-remote-status'], cwd=source, check=True)
            subprocess.run(['mike', 'set-default', 'latest', '--branch', LOCAL_PUBLISH_BRANCH,
                            '--ignore-remote-status', '--allow-empty'], cwd=current, check=True)
            published_tree = Path(temp) / 'published'
            git(checkout, 'worktree', 'add', str(published_tree), LOCAL_PUBLISH_BRANCH)
            worktrees.append(published_tree)
            for slot in expected:
                normalize_homepage_sitemap(published_tree / slot / 'sitemap.xml', slot)
            if git(published_tree, 'status', '--porcelain'):
                git(published_tree, 'commit', '-am', 'Normalize sitemap roots for the version selector')
            published = {entry['version']: entry for entry in json.loads(
                git(checkout, 'show', f'{LOCAL_PUBLISH_BRANCH}:versions.json'))}
            for slot, (title, has_latest) in expected.items():
                entry = published.get(slot, {})
                if entry.get('title') != title or ('latest' in entry.get('aliases', [])) != has_latest:
                    raise VersionedDocsError(f'Mike generated unexpected metadata for {slot}.')
                git(checkout, 'cat-file', '-e', f'{LOCAL_PUBLISH_BRANCH}:{slot}/index.html')
            git(checkout, 'archive', '--format=tar', f'--output={output / "site.tar"}', LOCAL_PUBLISH_BRANCH)
            git(checkout, 'bundle', 'create', str(output / 'publish.bundle'), LOCAL_PUBLISH_BRANCH)
        finally:
            for worktree in worktrees:
                git(checkout, 'worktree', 'remove', '--force', str(worktree))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous-sha', required=True)
    parser.add_argument('--release-sha', required=True)
    parser.add_argument('--latest', choices=('previous', 'release'), default='previous')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    build_versions(Path.cwd(), args.previous_sha, args.release_sha, args.latest, args.output.resolve())
