"""OCS JumpStart: a guide to how the system works, from the first run to deployment.

GET /jumpstart/            the onboarding plan: seven sprints of five days, each day with something to practice
GET /jumpstart/<chapter>/  one chapter: a summary box, then the subject under topic headings

It is open to anyone, like the Q&A guide (/help/): it teaches how the system works and holds no secrets. The chapters
are templates in templates/jumpstart/, listed in order in templates/jumpstart/chapters.json (each chapter's slug is the
name of its template), which also holds the plan: every chapter is read on exactly one day, and some days (reviews, build days) have only practice. Which days are done is kept
in the reader's own browser (static/js/jumpstart.js).

Every page can be read two ways, chosen with a switch: Docs (the chapters) or Interactive (flip cards, challenges,
missions and a map of the days, from interactive.json and the same plan). Both share the days marked done. Some chapters show live facts about this backend (which features exist and are on, how many
requests each serves, how the permission levels split them), so the tables cannot go stale. tests/test_jumpstart.py
checks that every file, route, setting and command the chapters name really exists.
"""
import json
import os
import random
import re
from collections import Counter

from flask import Blueprint, abort, render_template
from markupsafe import Markup, escape

import features
import permissions
import roles
from __init__ import app

jumpstart = Blueprint('jumpstart', __name__)

_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'templates', 'jumpstart')


def _with_code(text):
    """A line of the plan, with `commands` and `addresses` set as code."""
    return Markup(re.sub(r'`([^`]+)`', r'<code>\1</code>', str(escape(text))))


def _registry():
    """(sprints, chapters). A chapter knows its number, and the sprint and day of the plan that reads it; a day
    knows its chapters. chapters.json lists the chapters in the order the plan reads them."""
    with open(os.path.join(_FOLDER, 'chapters.json'), encoding='utf-8') as fh:
        data = json.load(fh)
    chapters = [{**chapter, 'number': number} for number, chapter in enumerate(data['chapters'], start=1)]
    by_slug = {chapter['slug']: chapter for chapter in chapters}
    for sprint in data['sprints']:
        read = []   # the sprint's chapters so far
        for day in sprint['days']:
            day['sprint'] = sprint['number']
            day['practice'] = [_with_code(line) for line in day['practice']]
            day['chapters'] = [by_slug[slug] for slug in day['chapters']]
            for chapter in day['chapters']:
                chapter['plan'] = day
            read += day['chapters']
            # Interactive mode: the quizzes to score 100% on before the day's mission opens. A day with nothing to
            # read (a review, a build day) asks for everything the sprint has covered.
            day['requires'] = day['chapters'] or list(read)
        sprint['chapters'] = read
    return data['sprints'], chapters


def _questions(slug, challenges, title):
    """A chapter's challenges as the MCQ runner's questions (static/js/mcq-runner.js): plain text, with the choices
    mixed. interactive.json lists the right one first; the order is mixed the same way every time, because the runner
    remembers a reader's pick by its position."""
    questions = []
    for number, challenge in enumerate(challenges):
        choices = [option.replace('`', '') for option in challenge['options']]
        right = choices[0]
        random.Random(f'{slug}:{number}').shuffle(choices)
        questions.append({'q': challenge['ask'].replace('`', ''), 'choices': choices, 'answer': choices.index(right),
                          'why': challenge['why'].replace('`', ''), 'ref': f'"{title}" in Docs mode'})
    return questions


def _interactive():
    """Interactive mode's cards and quiz for each chapter, from interactive.json."""
    with open(os.path.join(_FOLDER, 'interactive.json'), encoding='utf-8') as fh:
        data = json.load(fh)
    titles = {chapter['slug']: chapter['title'] for chapter in _registry()[1]}
    return {slug: {'widget': entry.get('widget'),
                   'cards': [[_with_code(side) for side in card] for card in entry['cards']],
                   'mcq': _questions(slug, entry['challenges'], titles[slug])}
            for slug, entry in data.items()}


def _access():
    """The callers and levels of the "who gets in" toy, ranked the way the permission check ranks them."""
    callers = [('Visitor (not signed in)', 0, False)]
    callers += [(f'Account at L{tier}', roles.TIER_COUNT - tier, True) for tier in range(roles.TIER_COUNT, 0, -1)]
    levels = [(level, permissions.RANK[level]) for level in permissions.LEVELS] + [('not listed', None)]
    return {'callers': callers, 'levels': levels}


def _facts():
    """Live facts about this backend, for the tables in the chapters."""
    catalog = features.load_catalog()
    order = features.feature_ids(catalog)
    enabled = set(features.enabled_features())
    requests = {fid: 0 for fid in order}
    prefixes = Counter()
    for rule in app.url_map.iter_rules():
        if rule.endpoint == 'static':
            continue
        parts = rule.rule.strip('/').split('/')
        prefixes['/' + '/'.join(parts[:2] if parts[0] == 'api' else parts[:1])] += len(rule.methods - {'HEAD', 'OPTIONS'})
        owners = features.features_of_blueprint(rule.endpoint.rpartition('.')[0])
        owner = next((fid for fid in order if fid in owners), features.CORE)   # app-level pages belong to core
        requests[owner] += len(rule.methods - {'HEAD', 'OPTIONS'})
    return {
        'features': [{'id': fid, 'name': f['name'], 'category': f['category'], 'labels': f.get('labels', []),
                      'enabled': fid in enabled, 'requests': requests[fid],
                      'modules': sorted({ref.partition(':')[0] for ref in features.flask_spec(fid, catalog)['blueprints']})}
                     for fid, f in catalog['features'].items()],
        'kits': [{'id': kid, 'name': kit['name'], 'description': kit.get('description', ''), 'features': kit['features'],
                  'accounts': {rid: (kit['roles'][rid]['label'], kit['roles'][rid]['seed_uid']) for rid in roles.ROLE_IDS}}
                 for kid, kit in catalog['kits'].items()],
        'default_kit': {rid: (v['label'], v['seed_uid']) for rid, v in catalog['flask']['default_kit']['roles'].items()},
        'pinned': sorted(permissions.pinned()),
        'api_paths': list(permissions.api_paths()),
        'categories': {cid: c['description'] for cid, c in catalog['categories'].items()},
        'labels': catalog['labels'],
        'prefixes': sorted(prefixes.items()),
        'requests_total': sum(requests.values()),
        'by_level': {level: Counter(permissions.policy().values()).get(level, 0) for level in permissions.LISTS},
        'levels': list(permissions.LEVELS),
        'tiers': roles.TIER_COUNT,
    }


def _render(template, chapter=None):
    sprints, chapters = _registry()
    index = next((i for i, c in enumerate(chapters) if chapter and c['slug'] == chapter), None)
    return render_template(template, sprints=sprints, chapters=chapters, facts=_facts(), interactive=_interactive(), access=_access(),
                           chapters_by_slug={c['slug']: c for c in chapters},
                           current=chapters[index] if index is not None else None,
                           previous=chapters[index - 1] if index else None,
                           following=chapters[index + 1] if index is not None and index + 1 < len(chapters) else None)


@jumpstart.route('/jumpstart/')
def index():
    return _render('jumpstart/index.html')


@jumpstart.route('/jumpstart/<string:chapter>/')
def chapter(chapter):
    _, chapters = _registry()
    if chapter not in {c['slug'] for c in chapters}:   # only registered chapters: a name is never turned into a path
        abort(404)
    return _render(f'jumpstart/{chapter}.html', chapter)
