"""Package the Mike snapshot for an isolated, non-indexed Render preview."""
from pathlib import Path
from shutil import copytree, copy2
from urllib.parse import quote
import json
import re

output = Path('staging-site')
prefix = 'percona-clustersync-for-mongodb'
root = output / prefix
versions = json.loads(Path('versions.json').read_text())
default, = [v['version'] for v in versions if 'latest' in v['aliases']]
assert default == '1.2.0'
head = '''<meta name="robots" content="noindex,nofollow,noarchive">
<meta http-equiv="Content-Security-Policy" content="script-src 'self' 'unsafe-inline'; connect-src 'self'; form-action 'none'; frame-src 'none'; object-src 'none'; img-src 'self' data: blob:">
'''
def prepare(data):
    # Keep the selector and its assets. Do not load production analytics or feedback clients.
    data = re.sub(r'<script\b[^>]*(?:src="(?:https?://|[^"]*/(?:rating|consent|kapa|init-algolia)\.js)|id="__analytics")[^>]*>.*?</script>', '', data, flags=re.S)
    if '<head>' in data:
        return data.replace('<head>', '<head>' + head, 1)
    return data.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + head, 1)

root.mkdir(parents=True, exist_ok=True)
for version in versions:
    slot = version['version']
    copytree(slot, root / slot, dirs_exist_ok=True)
    for page in (root / slot).rglob('*.html'):
        page.write_text(prepare(page.read_text()))
copytree(root / default, root / 'latest', dirs_exist_ok=True)
for page in Path(default).rglob('*.html'):
    item = page.relative_to(default)
    if item.name == '404.html':
        continue
    data = item.read_text()
    assert item.as_posix() == 'index.html' or data.startswith('<!-- PCSM legacy page -->')
    dst = root / item
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(prepare(data))
for dst in [root, output]:
    copy2('versions.json', dst)
    (dst / 'robots.txt').write_text('User-agent: *\nDisallow: /\n')
for page in root.rglob('*.html'):
    relative = page.relative_to(root)
    target = '/' + prefix + '/' + quote(relative.as_posix().removesuffix('index.html') if page.name=='index.html' else relative.as_posix())
    alias = output / relative
    alias.parent.mkdir(parents=True, exist_ok=True)
    alias.write_text(f'<!doctype html><meta charset="utf-8">{head}<title>PCSM staging</title>'
                     f'<script>location.replace("{target}"+location.search+location.hash)</script>'
                     f'<noscript><meta http-equiv="refresh" content="0;url={target}"></noscript>'
                     f'<a href="{target}">Open PCSM staging</a>')
print('Staged version slots:', [v['version'] for v in versions], 'latest:', default)
