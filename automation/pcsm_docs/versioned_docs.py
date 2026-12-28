"""Prepare and preview the PCSM docs' PBM-style version selector."""

import argparse
import gzip
import json
from pathlib import Path
from urllib.parse import quote
import re
import subprocess
import tempfile


ABOUT = 'docs/about-docs.md'
DESIGN = 'docs/css/design.css'
OLD_GUIDE = (
    'We recommend you to run the latest version of {{pcsm.short}} to receive all bug fixes and '
    'benefit from the new features. For this reason, the documentation always reflects the latest '
    '{{pcsm.short}} version. \n\nTo track feature changes, an additional version indication is added '
    'where a feature appeared or a change was introduced. Please also take a look at the release '
    'notes for detailed information.'
)
PREVIOUS_GUIDE = (
    'Use the version selector at the top of the page to choose the documentation for your '
    '{{pcsm.short}} version. If the page is unavailable in that version, the selector opens '
    'the documentation home page for that version.\n\n'
    'See the [release notes](release-notes.md) for new features, changes, and bug fixes.'
)
VERSION_GUIDE = (
    'Use the version selector to choose the documentation for your {{pcsm.short}} version. '
    'A check mark identifies the current version. '
    "If a page doesn't exist in the selected version, the selector opens that version's home page.\n\n"
    'The `latest` link opens the documentation for the latest published release. '
    'See the [release notes](release-notes.md) for features, changes, and bug fixes.'
)
SELECTOR_ASSETS = {'extra_css': 'css/version-selector.css', 'extra_javascript': 'js/version-selector.js'}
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


def version_guide(content):
    """Replace only the known obsolete guidance. Keep unrelated editorial changes."""
    section = re.search(r'(?ms)^## Versions[ \t]*\n(.*?)(?=^## |\Z)', content)
    if not section:
        raise VersionedDocsError('Missing Versions section in about-docs.md.')
    old = section[1].strip()
    if old not in (OLD_GUIDE, PREVIOUS_GUIDE):
        if 'the documentation always reflects the latest' in old:
            raise VersionedDocsError('Review the modified Versions section in about-docs.md.')
        return content
    return content[:section.start(1)] + '\n' + VERSION_GUIDE + '\n\n' + content[section.end():]


def with_selector_assets(config):
    """Add one entry to each existing MkDocs asset list."""
    for key, asset in SELECTOR_ASSETS.items():
        block = re.search(rf'(?m)^{key}:[ \t]*\n((?:[ \t]+-[ \t]+[^\n]*\n)*)', config)
        if not block:
            if re.search(rf'(?m)^{key}:', config):
                raise VersionedDocsError(f'Review nonstandard {key} configuration.')
            config = config.rstrip() + f'\n\n{key}:\n  - {asset}\n'
        elif not re.search(rf'(?m)^\s*-\s+{re.escape(asset)}\s*$', block[1]):
            config = config[:block.start(1)] + f'  - {asset}\n' + config[block.start(1):]
    return config


def selector_changes(checkout, release):
    """Generate only release content. The manual preview workflow lives on main."""
    if not RELEASE.fullmatch(release):
        raise VersionedDocsError('A version selector draft requires a major.minor.patch Jira Fix Version.')
    originals = {}
    for name in ('mkdocs-base.yml', 'variables.yml', ABOUT, DESIGN,
                 *('docs/' + asset for asset in SELECTOR_ASSETS.values())):
        path = checkout / name
        if path.resolve() != checkout.resolve() / name:
            raise VersionedDocsError('Version selector files must be regular paths in the documentation checkout.')
        if path.is_file():
            originals[name] = path.read_text(encoding='utf-8')
    if not {'mkdocs-base.yml', 'variables.yml', ABOUT} <= originals.keys():
        raise VersionedDocsError('The release needs mkdocs-base.yml, variables.yml and docs/about-docs.md.')
    variables = originals['variables.yml']
    marked = release_value(variables)
    config = with_mike_provider(originals['mkdocs-base.yml'])
    for asset in ('css/percona.css', 'css/landing.css'):
        if not (checkout / 'docs' / asset).is_file():
            config = re.sub(r'(?m)^  - ' + re.escape(asset) + r'[ \t]*\n', '', config)
    candidates = {'mkdocs-base.yml': with_selector_assets(config),
                  'variables.yml': variables[:marked.start(2)] + release + variables[marked.end(2):],
                  ABOUT: version_guide(originals[ABOUT])}
    for asset in SELECTOR_ASSETS.values():
        path = 'docs/' + asset
        template = Path(__file__).with_name('selector') / Path(asset).name
        candidates[path] = template.read_text(encoding='utf-8')
        if path in originals and originals[path] != candidates[path]:
            raise VersionedDocsError(f'Review existing selector asset before replacing {path}.')
    if DESIGN in originals:
        # Keep installed fonts and the existing fallback stack. Avoid requests for missing files.
        def font_source(match):
            if (checkout / 'docs/fonts' / match[1]).is_file():
                return match[0]
            return 'src: local("' + match[1][:-4] + '");'
        candidates[DESIGN] = re.sub(r'src: url\("\.\./fonts/(Poppins-[A-Za-z]+\.ttf)"\);',
                                    font_source, originals[DESIGN])
    return {name: body for name, body in candidates.items() if body != originals.get(name)}


REDIRECT_MARKER = '<!-- PCSM legacy page -->'


def legacy_redirects(tree, default):
    """Map unversioned bookmarks to the same page under latest, relative to the site prefix."""
    for page in sorted((tree / default).rglob('*.html')):
        relative = page.relative_to(tree / default)
        if relative.as_posix() in ('index.html', '404.html') or page.is_symlink():
            continue
        path = tree / relative
        if (relative.parts[0] == 'latest' or RELEASE.fullmatch(relative.parts[0]) or
                path.resolve() != tree.resolve() / relative):
            raise VersionedDocsError('Legacy path overlaps a version or alias.')
        if path.exists() and not path.read_text(encoding='utf-8').startswith(REDIRECT_MARKER):
            raise VersionedDocsError(f'Refusing to replace an existing page at {relative}.')
        target = '../' * (len(relative.parts) - 1) + 'latest/' + quote(relative.as_posix())
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'{REDIRECT_MARKER}\n<!doctype html><meta charset="utf-8"><title>Redirecting</title>\n'
                        f'<script>location.replace("{target}" + location.search + location.hash)</script>\n'
                        f'<noscript><meta http-equiv="refresh" content="0; url={target}"></noscript>\n'
                        f'<a href="{target}">Open documentation</a>\n', encoding='utf-8')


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


def initialize_build_branch(checkout, *, isolated):
    if isolated:
        if git(checkout, 'branch', '--list', LOCAL_PUBLISH_BRANCH).strip():
            raise VersionedDocsError('Use a fresh checkout for isolated draft previews.')
    elif git(checkout, 'for-each-ref', '--format=%(refname)', 'refs/remotes/origin/publish').strip():
        git(checkout, 'branch', '--no-track', LOCAL_PUBLISH_BRANCH, 'refs/remotes/origin/publish')


def build_versions(checkout, previous_sha, release_sha, latest, output, *, preview_release=None):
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
            # A draft can target the new series before variables.yml has been bumped.
            if preview_release is not None:
                if not RELEASE.fullmatch(preview_release):
                    raise VersionedDocsError('Invalid preview release.')
                versions['release'] = tuple(map(int, preview_release.split('.')))
            if versions['previous'][:2] >= versions['release'][:2]:
                raise VersionedDocsError('The previous ref must contain an older documentation series.')
            initialize_build_branch(checkout, isolated=preview_release is not None)
            expected = {}
            for name, (source, _) in sources.items():
                # Apply shared navigation and asset fixes in temporary worktrees only.
                release = '.'.join(map(str, versions[name]))
                for path, content in selector_changes(source, release).items():
                    (source / path).write_text(content, encoding='utf-8')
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
            default = next(slot for slot, (_, active) in expected.items() if active)
            legacy_redirects(published_tree, default)
            git(published_tree, 'add', '--all')
            if git(published_tree, 'diff', '--cached', '--name-only'):
                git(published_tree, 'commit', '-m', 'Normalize sitemaps and preserve legacy documentation links')
            published = {entry['version']: entry for entry in json.loads(
                git(checkout, 'show', f'{LOCAL_PUBLISH_BRANCH}:versions.json'))}
            if preview_release is not None and set(published) != set(expected):
                raise VersionedDocsError('Unexpected release in a two-series draft preview.')
            for slot, (title, has_latest) in expected.items():
                entry = published.get(slot, {})
                if entry.get('title') != title or ('latest' in entry.get('aliases', [])) != has_latest:
                    raise VersionedDocsError(f'Mike generated unexpected metadata for {slot}.')
                git(checkout, 'cat-file', '-e', f'{LOCAL_PUBLISH_BRANCH}:{slot}/index.html')
            git(checkout, 'archive', '--format=tar', f'--output={output / "site.tar"}', LOCAL_PUBLISH_BRANCH)
            if preview_release is None:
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
