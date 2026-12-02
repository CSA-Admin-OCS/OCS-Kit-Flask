"""The Changelog page (/changelog/): CHANGELOG.md shown on the site."""
import datetime
import os
import re

from api import changelog
from tests.conftest import ADMIN, login

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _file():
    with open(changelog.PATH, encoding='utf-8') as file:
        return file.read()


def _page(app, uid=None):
    response = login(app, uid).get('/changelog/')
    assert response.status_code == 200
    return response.get_data(as_text=True)


def _releases():
    """(version, date, title) of every dated entry in the file."""
    return [tuple(heading.split(' · ')) for heading in re.findall(r'^## (.+)$', _file(), re.M) if ' · ' in heading]


def test_anyone_can_read_it_and_every_entry_is_there_with_its_date(app):
    page = _page(app)
    releases = _releases()
    assert len(releases) >= 3
    anchors = re.findall(r'<h2 id="([^"]+)">', page)
    assert len(anchors) == len(set(anchors)), 'two entries share a link'
    positions = [page.index(f'>{title}<a class="cl-anchor"') for _, _, title in releases if '`' not in title]
    assert positions == sorted(positions)
    for _, date, _ in releases:
        assert f'<time datetime="{date}">' in page and any(anchor.startswith(date) for anchor in anchors)
    assert '<title>' in page and 'Changelog' in page.split('</title>')[0]


def test_the_jump_buttons_go_to_each_days_first_entry_newest_first(app):
    page = _page(app)
    buttons = re.findall(r'href="#([^"]+)">(\d{4}-\d\d-\d\d)</a>', page.split('class="cl-jump')[1].split('</nav>')[0])
    anchors = re.findall(r'<h2 id="([^"]+)">', page)
    dates = [date for _, date in buttons]
    assert dates == sorted({date for _, date, _ in _releases()}, reverse=True)
    assert all(anchor == next(a for a in anchors if a.startswith(date)) for anchor, date in buttons)


def test_the_entries_follow_the_conventions():
    releases = _releases()
    dates = [datetime.date.fromisoformat(date) for _, date, _ in releases]      # year-month-day, and real days
    assert dates == sorted(dates, reverse=True), 'newest first'
    assert len({(date, title) for _, date, title in releases}) == len(releases), 'the same entry twice'
    assert all(version == 'Unreleased' or re.fullmatch(r'v\d+\.\d+\.\d+', version) for version, _, _ in releases)
    kinds = set(re.findall(r'^### (.+)$', _file(), re.M))
    assert kinds <= set(changelog.KINDS), f'not a sort of change: {kinds - set(changelog.KINDS)}'


def test_breaking_changes_are_labelled_and_counted(app):
    page = _page(app)
    marked = len(re.findall(r'^- \*\*Breaking:\*\* ', _file(), re.M))
    assert marked and page.count('<li><span class="cl-tag cl-breaking">Breaking</span>') == marked
    assert sum(int(count) for count in re.findall(r'(\d+) breaking</span>', page)) == marked


def test_every_line_of_the_file_is_on_the_page_with_no_markdown_left(app):
    page = _page(app)
    body = page.split('cl-wrap py-4')[1].split('<canvas')[0]
    for leftover in ('**', '](', '`', '\n## ', '\n### ', '\n- ', 'Areas:'):
        assert leftover not in body, f'Markdown is showing: {leftover!r}'
    lines = _file().splitlines()
    assert body.count('<li>') == sum(line.startswith('- ') for line in lines)
    assert body.count('<p>') == sum(bool(line.strip()) and not line.startswith(('#', '- ', 'Areas: ')) for line in lines)


def test_links_to_repository_files_point_at_pages_on_the_site(app):
    targets = {target for target in re.findall(r'\]\(([^)\s]+)\)', _file()) if not target.startswith('http')}
    assert targets <= set(changelog.CHAPTER_FOR), f'give these a page in CHAPTER_FOR: {targets - set(changelog.CHAPTER_FOR)}'
    client = login(app, None)
    page = _page(app)
    for target in targets:
        slug = changelog.CHAPTER_FOR[target]
        assert f'href="/jumpstart/{slug}/"' in page and client.get(f'/jumpstart/{slug}/').status_code == 200


def test_text_in_the_file_cannot_become_markup():
    introduction, sections = changelog.render(
        '## <script>x</script>\n- a <b>tag</b> and `<i>` and [bad](javascript:alert(1))\n', {})
    html = str(introduction) + str(sections[0]['title']) + str(sections[0]['body'])
    assert '<script>' not in html and '<b>' not in html and 'javascript:' not in html.split('href=')[-1]
    assert 'href=' not in html and '<code>&lt;i&gt;</code>' in html


def test_the_navbar_links_to_it(app):
    assert 'href="/changelog/"' in login(app, ADMIN).get('/').get_data(as_text=True)


def test_the_docker_image_includes_the_file():
    """.dockerignore leaves out *.md, so the changelog needs an exception after that line."""
    with open(os.path.join(ROOT, '.dockerignore')) as file:
        lines = [line.strip() for line in file]
    assert lines.index('!CHANGELOG.md') > lines.index('*.md')
