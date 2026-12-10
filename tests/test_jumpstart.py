"""OCS JumpStart, the guide at /jumpstart/: every chapter renders for anyone, the links between them work, and everything
the chapters say about the code is checked against the code, so the guide fails the build the day it stops being true."""
import html
import json
import os
import re
from html.parser import HTMLParser

import pytest

import permissions
from conftest import ADMIN, ROOT, login

FOLDER = os.path.join(ROOT, 'templates', 'jumpstart')
NOT_CHAPTERS = {'layout.html', 'macros.html', 'index.html',
                'early.html', 'hud.html', 'mission.html', 'mode.html', 'play.html', 'quest.html', 'sprintbar.html'}


def _registry():
    with open(os.path.join(FOLDER, 'chapters.json'), encoding='utf-8') as fh:
        return json.load(fh)


SLUGS = [c['slug'] for c in _registry()['chapters']]


def _exists(name):
    """A file the guide names is in the repository. Two kinds are made when the backend is set up or run, so a fresh
    clone (CI) does not have them: .env, copied from .env.example, and the data under instance/."""
    if name == '.env':
        name = '.env.example'
    if name.startswith('instance/'):
        return True
    return os.path.exists(os.path.join(ROOT, name))


def _source(slug):
    with open(os.path.join(FOLDER, f'{slug}.html'), encoding='utf-8') as fh:
        return fh.read()


def _all_sources():
    return {slug: _source(slug) for slug in SLUGS}


def _marked(source, kind):
    """The text of every <code class="kind">...</code> in a template, HTML-unescaped."""
    return [html.unescape(text).strip() for text in re.findall(rf'<code class="{kind}">(.*?)</code>', source, re.S)]


def _page(app, url, uid=None):
    r = login(app, uid).get(url)
    assert r.status_code == 200, f'{url} answered {r.status_code}'
    return r.get_data(as_text=True)


# --- the chapters ------------------------------------------------------------------------------------------------

def test_the_contents_and_the_templates_agree():
    data = _registry()
    assert len(SLUGS) == len(set(SLUGS)), 'a chapter is listed twice'
    read = [slug for sprint in data['sprints'] for day in sprint['days'] for slug in day['chapters']]
    assert read == SLUGS, 'every chapter is read on exactly one day, in the order the chapters are listed'
    for slug in SLUGS:
        assert os.path.exists(os.path.join(FOLDER, f'{slug}.html')), f'chapter {slug} has no template'
    on_disk = {name for name in os.listdir(FOLDER) if name.endswith('.html')} - NOT_CHAPTERS
    assert on_disk == {f'{slug}.html' for slug in SLUGS}, 'a template is not listed in chapters.json, or the reverse'


@pytest.mark.parametrize('slug', SLUGS)
def test_every_chapter_renders_for_anyone_with_its_parts(app, slug):
    page = _page(app, f'/jumpstart/{slug}/')
    chapter = next(c for c in _registry()['chapters'] if c['slug'] == slug)
    assert html.escape(chapter['title'], quote=False) in page or chapter['title'] in page
    assert '<title>' in page and 'OCS JumpStart' in page.split('</title>')[0]
    assert 'class="js-short"' in page                                  # the summary box
    assert page.count('class="js-section"') >= 3                       # topic sections
    assert '<details' not in page.split('<main')[1].split('</main>')[0]   # topics are always open; only the sidebar folds
    assert 'class="js-files"' in page                                  # the files to read


def test_the_contents_page_lists_every_chapter(app):
    page = _page(app, '/jumpstart/')
    for chapter in _registry()['chapters']:
        assert f'/jumpstart/{chapter["slug"]}/' in page


@pytest.mark.parametrize('slug', ['nope', 'index', 'layout', 'macros', '..%2Fmain', 'big-picture%2F..%2Fx', 'chapters.json'])
def test_only_listed_chapters_exist(app, slug):
    assert login(app, None).get(f'/jumpstart/{slug}/').status_code == 404


def test_the_guide_is_public_in_the_permission_file():
    assert permissions.level_of('GET', '/jumpstart/') == 'public'
    assert permissions.level_of('GET', '/jumpstart/<string:chapter>/') == 'public'


def test_first_and_last_chapters_have_one_neighbour_and_the_rest_two(app):
    def neighbours(slug):
        page = _page(app, f'/jumpstart/{slug}/')
        pager = page.split('class="js-pager"')[1].split('</main>')[0]
        return len(re.findall(r'class="btn btn-outline-(?:primary|secondary)"', pager))
    assert neighbours(SLUGS[0]) == 1 and neighbours(SLUGS[-1]) == 1 and neighbours(SLUGS[len(SLUGS) // 2]) == 2


def test_the_links_between_chapters_land_on_chapters(app):
    for slug in SLUGS:
        for target in re.findall(r'href="/jumpstart/([a-z-]+)/"', _page(app, f'/jumpstart/{slug}/')):
            assert target in SLUGS, f'{slug} links to a chapter that does not exist: {target}'


# --- everything it says about the code is true ------------------------------------------------------------------------

def test_every_file_a_chapter_names_exists():
    missing = []
    for slug, source in _all_sources().items():
        for name in _marked(source, 'file'):
            if not _exists(name):
                missing.append(f'{slug}: {name}')
    assert missing == []


def _served(app):
    return {f'{method} {re.sub(r"<[^>]+>", "<x>", rule.rule)}' for rule in app.url_map.iter_rules() if rule.endpoint != 'static'
            for method in rule.methods - {'HEAD', 'OPTIONS'}}


def test_every_request_a_chapter_names_is_one_the_app_serves(app):
    served, wrong = _served(app), []
    for slug, source in _all_sources().items():
        for line in _marked(source, 'route'):
            if re.sub(r'<[^>]+>', '<x>', line) not in served:
                wrong.append(f'{slug}: {line}')
    assert wrong == []


def _is_a_command(command):
    allowed_starts = ('python main.py', 'gunicorn main:app', 'docker compose', 'pip install', 'python -m pytest')
    script = re.match(r'python (scripts/\S+\.py)', command)
    module = re.match(r'python -m (features|permissions)((?: --[a-z]+)*)$', command)
    if script:
        return os.path.exists(os.path.join(ROOT, script.group(1)))
    if module:
        flags = set(module.group(2).split())
        return flags <= ({'--list', '--check'} if module.group(1) == 'features' else {'--check'})
    return command.startswith(allowed_starts)


def test_every_command_a_chapter_names_is_real():
    wrong = [f'{slug}: {command}' for slug, source in _all_sources().items()
             for command in _marked(source, 'cmd') if not _is_a_command(command)]
    assert wrong == []


# --- the plan: sprints and days -----------------------------------------------------------------------------------

def _days():
    return [day for sprint in _registry()['sprints'] for day in sprint['days']]


def test_the_days_run_in_order_across_the_sprints():
    assert [sprint['number'] for sprint in _registry()['sprints']] == list(range(1, len(_registry()['sprints']) + 1))
    assert [day['day'] for day in _days()] == list(range(1, len(_days()) + 1))
    assert all(day['practice'] and day['done'] and day['focus'] for day in _days())
    assert [len(sprint['days']) for sprint in _registry()['sprints']] == [5] * 7    # seven working weeks
    assert all(any(day['chapters'] for day in sprint['days']) for sprint in _registry()['sprints'])
    assert all(sprint['goal'] and sprint['done'] for sprint in _registry()['sprints'])


def test_everything_the_plan_says_to_type_or_open_is_real(app):
    served = _served(app)
    pages = {rule.rule for rule in app.url_map.iter_rules()}
    wrong = []
    for day in _days():
        for text in re.findall(r'`([^`]+)`', ' '.join(day['practice'])):
            if re.match(r'(GET|POST|PUT|DELETE) /', text):
                ok = text in served
            elif text.startswith('/'):
                ok = text in pages
            elif text.startswith(('python ', 'pip ', 'docker ')):
                ok = _is_a_command(text)
            elif text.endswith('/'):
                ok = os.path.isdir(os.path.join(ROOT, text))
            elif re.fullmatch(r'[A-Z][A-Z0-9_]+', text):
                ok = text in _settings_the_system_knows()
            else:
                ok = _exists(text)
            if not ok:
                wrong.append(f"day {day['day']}: {text}")
    assert wrong == []


def test_the_contents_page_shows_every_day_with_its_chapters_and_practice(app):
    page = _page(app, '/jumpstart/')
    for day in _days():
        card = page.split(f'id="day-{day["day"]}"')[1].split(f'data-done="{day["day"]}"')[0]
        assert all(f'/jumpstart/{slug}/' in card for slug in day['chapters']), f"day {day['day']} lacks a chapter"
        assert day['done'] in html.unescape(card)
    assert 'js/jumpstart.js' in page and '`' not in page.split('js-wrap')[1].split('<script')[0]


def test_a_chapter_says_its_sprint_and_day_and_the_days_last_one_has_the_practice(app):
    for day in _days():
        for slug in day['chapters']:
            page = _page(app, f'/jumpstart/{slug}/')
            sprint = next(s['number'] for s in _registry()['sprints'] if day in s['days'])
            assert f'Sprint {sprint} / Day {day["day"]}</p>' in page
            assert (f'aria-label="Day {day["day"]} practice"' in page) == (slug == day['chapters'][-1])


def test_the_sidebar_offers_every_chapter_in_a_drop_down_per_sprint(app):
    page = _page(app, '/jumpstart/kits/')
    side = page.split('class="col-lg-3 js-side"')[1].split('</nav>')[0]
    sprints = _registry()['sprints']
    drops = re.findall(r'<details class="js-sprint"( open)?>(.*?)</details>', side, re.S)
    assert len(drops) == len(sprints)
    for sprint, (opened, inside) in zip(sprints, drops):
        slugs = [slug for day in sprint['days'] for slug in day['chapters']]
        assert re.findall(r'href="/jumpstart/([a-z-]+)/"', inside) == slugs, f"sprint {sprint['number']}"
        assert bool(opened) == ('kits' in slugs), 'only the sprint being read starts open'


def test_a_day_with_nothing_to_read_is_reached_from_the_plan_and_from_the_day_before(app):
    contents, days = _page(app, '/jumpstart/'), _days()
    for before, day in zip(days, days[1:]):
        if day['chapters']:
            continue
        assert f'data-href="#day-{day["day"]}"' in contents
        if before['chapters']:
            page = _page(app, f'/jumpstart/{before["chapters"][-1]}/')
            assert f'href="/jumpstart/#day-{day["day"]}"' in page


def test_progress_is_kept_in_the_readers_browser_and_survives_blocked_storage():
    script = open(os.path.join(ROOT, 'static', 'js', 'jumpstart.js'), encoding='utf-8').read()
    assert 'localStorage' in script and script.count('try {') >= 2
    assert script.count('fetch(') == 1 and 'fetch(button.dataset.get, { credentials: "same-origin" })' in script   # only the buttons, only GET


def _settings_the_system_knows():
    names = set()
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in ('venv', 'tests', '__pycache__', '.git', 'node_modules', 'instance')]
        for name in files:
            if name.endswith('.py'):
                text = open(os.path.join(base, name), encoding='utf-8', errors='ignore').read()
                names |= set(re.findall(r'''os\.(?:environ\.get|getenv)\(\s*['"]([A-Z][A-Z0-9_]+)['"]''', text))
                names |= set(re.findall(r'''os\.environ\[\s*['"]([A-Z][A-Z0-9_]+)['"]''', text))
    names |= set(re.findall(r'^([A-Z][A-Z0-9_]+)=', open(os.path.join(ROOT, '.env.example')).read(), re.M))
    entrypoint = open(os.path.join(ROOT, 'entrypoint.sh')).read()
    names |= {n for n in ('DB_INIT', 'DB_ENDPOINT', 'IS_PRODUCTION', 'SECRET_KEY') if f'${n}' in entrypoint or f'${{{n}' in entrypoint}
    return names


def test_the_settings_chapter_lists_exactly_the_settings_the_system_knows():
    known = _settings_the_system_knows()
    documented = set(_marked(_source('settings'), 'env'))
    assert known - documented == set(), f'settings the code reads but the chapter does not list: {sorted(known - documented)}'
    assert documented - known == set(), f'settings the chapter lists that nothing reads: {sorted(documented - known)}'


def test_no_chapter_invents_a_setting():
    known = _settings_the_system_knows()
    for slug, source in _all_sources().items():
        invented = set(_marked(source, 'env')) - known
        assert invented == set(), f'{slug} names settings that do not exist: {sorted(invented)}'


def test_the_errors_the_permissions_file_chapter_quotes_are_in_the_code():
    code = open(os.path.join(ROOT, 'permissions.py'), encoding='utf-8').read()
    for fragment in ('must be a list of "METHOD /route" entries', 'is not written "METHOD /route"', 'it can be in only one',
                     'is not a level; the lists are', '"api_paths" must be a list of path prefixes such as "/api/"',
                     'is not in any level list', 'is a route but is in no list', 'is in the file but the app has no such route'):
        assert fragment in code, f'permissions.py no longer says: {fragment}'
        assert html.unescape(fragment) in html.unescape(_source('permissions-file')), f'the chapter does not quote: {fragment}'


def test_every_test_file_is_described_in_the_testing_chapter():
    chapter = _source('testing')
    for name in sorted(os.listdir(os.path.join(ROOT, 'tests'))):
        if name.startswith('test_') and name.endswith('.py'):
            assert f'tests/{name}' in chapter, f'tests/{name} is not described in the testing chapter'


# --- the live tables are the app --------------------------------------------------------------------------------------

def test_every_feature_is_in_the_live_tables(app):
    import features
    page = _page(app, '/jumpstart/kits/')
    for fid in features.feature_ids():
        assert f'<code>{fid}</code>' in page, f'feature {fid} is missing from the kits chapter'


def test_the_live_counts_are_the_apps_own(app):
    from api import jumpstart
    with app.test_request_context('/'):
        facts = jumpstart._facts()
    assert facts['requests_total'] == len(permissions.policy()) == len(_served(app))
    assert sum(count for _, count in facts['prefixes']) == facts['requests_total']
    assert sum(f['requests'] for f in facts['features']) == facts['requests_total']
    page = _page(app, '/jumpstart/api/')
    assert f'<th>{facts["requests_total"]}</th>' in page and f'{facts["requests_total"]} requests' in page


def test_the_first_day_chapter_shows_the_real_seeded_usernames(app):
    page = _page(app, '/jumpstart/first-day/')
    for uid in ('admin', 'teacher', 'student', 'editor', 'manager', 'member'):
        assert f'<code>{uid}</code>' in page


# --- how people find it ------------------------------------------------------------------------------------------------

def test_the_navbar_home_page_and_qa_guide_link_to_it(app):
    for url in ('/', '/help/', '/login'):
        assert 'href="/jumpstart/"' in _page(app, url, ADMIN if url != '/login' else None)
    assert 'OCS JumpStart' in _page(app, '/')
    assert 'href="/help/"' in _page(app, '/jumpstart/')


def test_wide_tables_scroll_inside_their_card_and_the_on_badge_is_readable_in_dark_mode():
    css = open(os.path.join(ROOT, 'static', 'css', 'jumpstart.css')).read()
    assert re.search(r'\.js-main\s*\{[^}]*min-width:\s*0', css) and re.search(r'\.js-body\s*\{[^}]*overflow-x:\s*auto', css)
    assert '[data-theme="dark"] .js-badge-on' in css


def test_it_follows_the_theme_and_keeps_its_own_styles_out_of_the_way(app):
    page = _page(app, '/jumpstart/roles/')
    assert 'href="/static/css/jumpstart.css"' in page and 'href="/static/css/theme.css"' in page
    css = open(os.path.join(ROOT, 'static', 'css', 'jumpstart.css')).read()
    assert 'var(--surface)' in css and 'var(--text)' in css
    assert not re.search(r'#(?:fff|ffffff)\b', css.split('pre.js-code')[0], re.I)     # no fixed white to clash with dark mode


# --- interactive mode -------------------------------------------------------------------------------------------

def _interactive():
    with open(os.path.join(FOLDER, 'interactive.json'), encoding='utf-8') as fh:
        return json.load(fh)


def test_every_chapter_has_cards_and_challenges():
    data = _interactive()
    assert list(data) and set(data) == set(SLUGS), set(SLUGS) ^ set(data)
    for slug, entry in data.items():
        assert len(entry['cards']) == 3 and all(len(card) == 2 and all(card) for card in entry['cards']), slug
        assert len(entry['challenges']) == 3, slug                    # the script counts three to clear a chapter
        for challenge in entry['challenges']:
            assert challenge['ask'] and challenge['why'], slug
            assert len(challenge['options']) == 3 == len(set(challenge['options'])), slug


def test_what_interactive_mode_teaches_as_right_names_real_things(app):
    """Cards, questions, right answers and explanations; the wrong answers may be made up."""
    served, wrong = _served(app), []
    for slug, entry in _interactive().items():
        words = [side for card in entry['cards'] for side in card]
        words += [text for c in entry['challenges'] for text in (c['ask'], c['options'][0], c['why'])]
        for text in re.findall(r'`([^`]+)`', ' '.join(words)):
            if re.match(r'(GET|POST|PUT|DELETE) /', text):
                ok = text in served
            elif text.startswith('python '):
                ok = _is_a_command(text)
            elif re.fullmatch(r'[A-Z][A-Z0-9_]+', text):
                ok = text in _settings_the_system_knows()
            elif re.fullmatch(r'[\w./-]+', text) and text != '.env':      # a file or folder (.env is the installer's own)
                ok = _exists(text) or text.endswith('/')
            else:
                ok = True                                                   # a snippet, such as credentials: "include"
            if not ok:
                wrong.append(f'{slug}: {text}')
    assert wrong == []


def test_a_chapter_can_be_read_either_way(app):
    for slug in SLUGS:
        page = _page(app, f'/jumpstart/{slug}/')
        assert 'data-mode="docs"' in page and 'data-mode="play"' in page, slug
        assert 'class="js-play"' in page and 'class="js-docs"' in page and f'data-slug="{slug}"' in page
        assert 'class="js-widget mcq-runner-container"' in page and f'data-storage-key="jumpstart-mcq-{slug}"' in page
        assert 'js/jumpstart-quiz.js' in page and 'data-right' not in page
        assert 'jumpstart-mode' in page.split('</head>')[0]          # the choice applies before the page paints
    css = open(os.path.join(ROOT, 'static', 'css', 'jumpstart.css'), encoding='utf-8').read()
    assert 'html[data-jsmode="play"] .js-docs { display: none; }' in css and '.js-play { display: none; }' in css
    assert 'prefers-reduced-motion' in css


def test_the_map_has_a_stop_and_a_mission_for_every_day(app):
    page = _page(app, '/jumpstart/')
    for day in _days():
        assert f'data-node="{day["day"]}"' in page and f'data-mission="{day["day"]}"' in page
        assert all(f'data-task="{day["day"]}:{i}"' in page for i in range(len(day['practice'])))


def test_who_gets_in_answers_as_the_permission_check_would(app):
    from api import jumpstart
    access = jumpstart._access()
    assert [rank for _, rank, _ in access['callers']] == [0, 0, 1, 2, 3]
    assert access['levels'] == [('public', 0), ('member', 1), ('staff', 2), ('admin', 3), ('not listed', None)]
    assert 'js-access' in _page(app, '/jumpstart/permissions/')


def test_the_try_it_buttons_only_read(app):
    page = _page(app, '/jumpstart/api/')
    paths = re.findall(r'data-get="([^"]+)"', page)
    assert paths and set(paths) <= {'/api/kit', '/api/id', '/api/user', '/api/no-such-thing'}
    assert login(app, None).get('/api/no-such-thing').status_code == 404


# --- the quiz (the Pages MCQ runner) and the missions it unlocks ----------------------------------------------------

def _questions_on(app, slug):
    page = _page(app, f'/jumpstart/{slug}/')
    return json.loads(page.split('data-mcq-questions>')[1].split('</script>')[0])


def test_each_chapter_quiz_is_in_the_runners_shape_and_marks_the_right_choice(app):
    positions = []
    for slug, entry in _interactive().items():
        questions = _questions_on(app, slug)
        assert len(questions) == 3, slug
        for asked, challenge in zip(questions, entry['challenges']):
            assert set(asked) == {'q', 'choices', 'answer', 'why', 'ref'} and 2 <= len(asked['choices']) <= 4   # A to D
            assert asked['choices'][asked['answer']] == challenge['options'][0].replace('`', ''), slug
            assert '`' not in json.dumps(asked)                       # the runner shows plain text
            positions.append(asked['answer'])
    counts = [positions.count(i) for i in range(3)]
    assert min(counts) > len(positions) / 5, f'the right answer is too often in one place: {counts}'
    assert _questions_on(app, SLUGS[0]) == _questions_on(app, SLUGS[0])    # a saved pick is a position: keep them still


def test_a_mission_opens_on_the_quizzes_of_its_day_or_of_the_sprint_so_far(app):
    page = _page(app, '/jumpstart/')
    for sprint in _registry()['sprints']:
        read = []
        for day in sprint['days']:
            read += day['chapters']
            wanted = day['chapters'] or read
            requires = page.split(f'data-mission="{day["day"]}" data-requires="')[1].split('"')[0].split()
            assert requires == wanted and wanted, f"day {day['day']}"


def test_interactive_mode_is_laid_out_sprint_by_sprint(app):
    page = _page(app, '/jumpstart/')
    sprints = _registry()['sprints']
    assert page.count('data-sprint-tab="') == len(sprints) == page.count('data-sprint-panel="')
    for sprint in sprints:
        panel = page.split(f'data-sprint-panel="{sprint["number"]}"')[1].split('</section>')[0]
        assert re.findall(r'data-node="(\d+)"', panel) == [str(day['day']) for day in sprint['days']]
        assert f'data-sprint-stats="{sprint["number"]}"' in panel
    chapter = _page(app, '/jumpstart/kits/')
    assert 'Sprint 3: Shape the product</strong>' in chapter and 'data-sprint-stats="3"' in chapter


def _inside(page, wanted):
    """Everything (tags and attributes) inside the elements that have the class `wanted`."""
    void = {'area', 'br', 'col', 'hr', 'img', 'input', 'link', 'meta', 'source', 'wbr'}
    found, depth = [], [0]

    class Collect(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if depth[0]:
                found.append(self.get_starttag_text())
                depth[0] += tag not in void
            elif wanted in (dict(attrs).get('class') or '').split() and tag not in void:
                depth[0] = 1

        def handle_endtag(self, tag):
            if depth[0] and tag not in void:
                depth[0] -= 1

        def handle_data(self, data):
            if depth[0]:
                found.append(data)

    Collect().feed(page)
    return ''.join(found)


def test_docs_mode_has_no_quiz_and_no_locks(app):
    for url in ('/jumpstart/', '/jumpstart/first-day/'):
        page = _page(app, url)
        docs = _inside(page, 'js-docs')
        assert docs and 'mcq' not in docs and 'data-requires' not in docs and 'data-task' not in docs


def test_the_runner_is_the_pages_one_and_is_credited():
    with open(os.path.join(ROOT, 'static', 'js', 'mcq-runner.js'), encoding='utf-8') as fh:
        runner = fh.read()
    assert 'Open-Coding-Society/pages' in runner and 'MIT License' in runner
    assert 'export function mountMcqRunner(' in runner and 'export function scoreMcq(' in runner
    assert 'jumpstart' not in runner.split('*/', 1)[1].lower()     # unchanged below the note: JumpStart code is elsewhere
