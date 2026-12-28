"""Discover documentation targets across the pinned release checkout."""

import re

from assessment import jira_text


def release_pages(checkout):
    docs = checkout / 'docs'
    if docs.is_symlink():
        raise ValueError('The documentation directory must be part of the checkout.')
    return {p.relative_to(checkout).as_posix(): p.read_text(encoding='utf-8')
            for p in sorted(docs.rglob('*.md')) if p.is_file() and not p.is_symlink()}


def code_spans(node):
    """Jira stores inline code as text marks, while Markdown uses backticks."""
    if isinstance(node, dict):
        if node.get('type') == 'text' and any(m.get('type') == 'code' for m in node.get('marks', [])):
            yield node['text']
        yield from code_spans(node.get('content'))
    elif isinstance(node, list):
        for child in node:
            yield from code_spans(child)


def repository_wide(text):
    return re.search(r'\b(?:(?:all|every|each)\s+(?:markdown\s+|documentation\s+|docs?\s+)?'
                     r'(?:pages?|files?|occurrences?|instances?|matches)|(?:repo(?:sitory)?|site)[ -]wide'
                     r'|(?:entire|whole)\s+(?:repository|repo|documentation))\b', text, re.I)


def scan_targets(ticket, files):
    """Search all pages locally before ranking optional context."""
    text = '\n'.join(jira_text([ticket.get('summary'), ticket.get('description'), ticket.get('comments')]))
    if not repository_wide(text):
        return set()
    terms = set(re.findall(r'[`"“]([^`"”\n]{3,160})[`"”]', text))
    terms.update(code_spans(ticket.get('description')))
    terms.update(code_spans(ticket.get('comments')))
    terms.update(re.findall(r'Version added: \d+\.\d+\.\d+', text))
    terms = {t.casefold() for t in terms if t.strip() and t != 'percona/pcsm-docs' and not t.endswith(('/', '.md'))
             and not re.fullmatch(r'v?\d+(?:\.\d+)*', t)}
    matches = set()
    text = text.casefold()
    for path, content in files.items():
        if not path.startswith('docs/'):
            continue
        title = re.search(r'^#[ \t]+(.+)$', content, re.M)
        if title and len(title[1]) >= 5 and title[1].casefold() in text:
            matches.add(path)
        folded = content.casefold()
        if any(term in folded for term in terms):
            matches.add(path)
    return matches


def cleanup_version(ticket):
    """Recognize single-purpose requests to remove standalone version notices."""
    summary = ticket.get('summary', '')
    match = re.fullmatch(r'\[Doc\]\s+Remove (?:redundant |standalone )?(?:version )?(\d+\.\d+\.\d+) '
                         r'admonitions(?: from (?:PCSM )?(?:docs|documentation))?\.?', summary.strip(), re.I)
    if not match or ticket.get('comments'):
        return None
    description = ' '.join(jira_text(ticket.get('description')))
    labels = set(re.findall(r'Version added: (\d+\.\d+\.\d+)', description))
    if re.search(r'\b(?:except|exclude|excluding|only on|do not remove|skip)\b', description, re.I):
        return None
    if repository_wide(description) and labels == {match[1]} and re.search(r'\bstandalone\b', description, re.I):
        return match[1]
    return None


def notice_changes(files, version):
    """Remove empty notices only. Defer the entire request if any notice contains guidance."""
    header = re.compile(r"""^( *)!!![ \t]+admonition[ \t]+(["'])Version added: """ + re.escape(version) + r'\2[ \t]*$')
    changes = {}
    total = 0
    for path, content in files.items():
        if not path.startswith('docs/'):
            continue
        lines = content.splitlines(keepends=True)
        deleted = set()
        fence = None
        for i, line in enumerate(lines):
            if fence:
                if re.fullmatch(re.escape(fence[0]) + '{' + str(len(fence)) + ',}', line.strip()):
                    fence = None
                continue
            opening = re.match(r'^[ \t]*(`{3,}|~{3,})', line)
            if opening:
                fence = opening[1]
                continue
            match = header.fullmatch(line.rstrip('\r\n'))
            if not match:
                continue
            following = next((lines[j] for j in range(i + 1, len(lines)) if lines[j].strip()), '')
            if following.expandtabs(4).startswith(' ' * (len(match[1]) + 4)):
                return None
            deleted.add(i)
            if i + 1 < len(lines) and not lines[i + 1].strip():
                deleted.add(i + 1)
            total += 1
        if deleted:
            updated = ''.join(s for i, s in enumerate(lines) if i not in deleted)
            if not updated.strip():
                return None
            changes[path] = updated
    return changes, total
