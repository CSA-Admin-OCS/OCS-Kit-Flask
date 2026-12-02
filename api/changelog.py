"""The Changelog page: CHANGELOG.md shown on the site.

GET /changelog/   what changed in each release, newest first; open to anyone, like the Q&A and JumpStart pages

CHANGELOG.md is the one copy: people read it on GitHub before they install a release, and on this page afterwards.
The file follows the usual changelog conventions. A release is headed '## version · date · title' (the version is a
tag such as v0.2.0, or Unreleased), then 'Areas: ...', then one '### kind' per sort of change (see KINDS). An item
that may need action starts with '**Breaking:**'. A '## ' heading in any other form is a note, shown as it is.

render() handles only what that file uses: those headings, one-level '- ' lists, one-line paragraphs, `code`,
**bold** and [links](address). All text is escaped first. Keep each paragraph and list item on one line (a test checks
that no Markdown is left showing).
"""
import os
import re

from flask import Blueprint, abort, render_template, url_for
from markupsafe import Markup, escape

changelog = Blueprint('changelog', __name__)

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'CHANGELOG.md')

# Links that work in the repository, and the JumpStart chapter that says the same thing on the site
CHAPTER_FOR = {'README.md#upgrading': 'data', 'permissions.json': 'permissions-file'}

# The sorts of change a release lists, and the style of each one's label
KINDS = {'Added': 'added', 'Changed': 'changed', 'Fixed': 'fixed', 'Removed': 'removed', 'Security': 'security',
         'Known issues': 'known'}
BREAKING = '**Breaking:** '


def _inline(text, links):
    html = str(escape(text))
    html = re.sub(r'`([^`]+)`', r'<code>\1</code>', html)
    html = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', html)

    def link(match):
        label, target = match.group(1), match.group(2)
        href = target if target.startswith(('https://', 'http://')) else links.get(target)
        return f'<a href="{href}">{label}</a>' if href else label    # a file that is not on the site: just its name

    return re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', link, html)


def _section(heading, links):
    """What a '## ' heading starts: a release (version, date, title) or a note."""
    parts = heading.split(' · ')
    version, date, title = parts if len(parts) == 3 else (None, None, heading)
    # the date and the title: a day can have several entries, and a link keeps working when another is added
    anchor = re.sub(r'[^a-z0-9]+', '-', f'{date or ""} {title}'.lower()).strip('-')
    return {'id': anchor, 'version': version, 'date': date, 'title': Markup(_inline(title, links)),
            'areas': [], 'breaking': 0, 'body': []}


def render(text, links):
    """(introduction, sections): safe HTML; the sections are the releases and notes in the file's order."""
    introduction, sections, in_list = [], [], False
    section, body = None, introduction
    for line in text.splitlines():
        item = line.startswith('- ')
        if in_list and not item:
            if line.strip():
                body.append('</ul>')
                in_list = False
            else:
                continue        # a blank line does not end a list
        if line.startswith('## '):
            section = _section(line[3:], links)
            sections.append(section)
            body = section['body']
        elif line.startswith('### '):
            kind = line[4:]
            style = KINDS.get(kind, 'other')
            body.append(f'<h3><span class="cl-tag cl-{style}">{_inline(kind, links)}</span></h3>')
        elif line.startswith('Areas: ') and section:
            section['areas'] = [area.strip() for area in line[len('Areas: '):].split(',')]
        elif item:
            if not in_list:
                body.append('<ul>')
                in_list = True
            words, flag = line[2:], ''
            if words.startswith(BREAKING):
                words, flag = words[len(BREAKING):], '<span class="cl-tag cl-breaking">Breaking</span> '
                section['breaking'] += 1
            body.append(f'<li>{flag}{_inline(words, links)}</li>')
        elif line.strip() and not line.startswith('# '):     # the file's title: the page has its own
            body.append(f'<p>{_inline(line, links)}</p>')
    if in_list:
        body.append('</ul>')
    for section in sections:
        section['body'] = Markup('\n'.join(section['body']))
    return Markup('\n'.join(introduction)), sections


@changelog.route('/changelog/')
def page():
    try:
        with open(PATH, encoding='utf-8') as file:
            text = file.read()
    except FileNotFoundError:
        abort(404)
    links = {target: url_for('jumpstart.chapter', chapter=slug) for target, slug in CHAPTER_FOR.items()}
    introduction, sections = render(text, links)
    return render_template('changelog.html', introduction=introduction, sections=sections)
