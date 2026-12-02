"""Per-frontend kits: one backend, limits by which website is calling and by the account's kit (frontend_kits.py).

The kit under test is Education. In these tests: /api/study belongs to the 'assignments' feature (in the Education kit,
not in Business or Vanilla), /api/gemini/health to 'ai-chatbot' (Education and Business), /api/user to 'core' (all)."""
import pytest

import frontend_kits
from __init__ import db
from conftest import ADMIN, MEMBER, STAFF, login
from model import frontend_kit
from model.user import User

EDU, BIZ, UNKNOWN = 'https://edu.example.org', 'https://biz.example.org', 'https://someone-else.example'
STUDY, AI, CORE = '/api/study', '/api/gemini/health', '/api/user'


@pytest.fixture
def admin(app):
    client = login(app, ADMIN)

    def put(path='', **body):
        return client.put(f'/api/frontends{path}', json=body)
    put.client = client
    return put


@pytest.fixture
def on(admin):
    """Rules on, with an Education and a Business website."""
    assert admin('/origin', origin=EDU, kit='education').status_code == 200
    assert admin('/origin', origin=BIZ, kit='business').status_code == 200
    assert admin(enforcing=True).status_code == 200
    return admin


def get(client, url, origin=None):
    return client.get(url, headers={'Origin': origin} if origin else {}).status_code


def give(admin, uid, kit):
    assert admin('/account', uid=uid, kit=kit).status_code == 200


# --- off ---------------------------------------------------------------------------------------------------------

def test_off_by_default_nothing_is_limited_even_with_addresses_and_rules_saved(app, admin):
    assert admin.client.get('/api/frontends').get_json()['enforcing'] is False
    admin('/origin', origin=BIZ, kit='business')
    admin('/rule', kit='vanilla', request='GET /api/user', level='closed')
    for origin in (None, UNKNOWN, BIZ):
        assert get(app.test_client(), STUDY, origin) == 200
        assert get(login(app, MEMBER), CORE, origin) == 200
    assert 'frontend' not in app.test_client().get('/api/kit', headers={'Origin': BIZ}).get_json()


# --- who is limited to what ----------------------------------------------------------------------------------------

def test_a_visitor_gets_the_kit_of_the_website_calling_and_an_unknown_one_gets_vanilla(app, on):
    assert get(app.test_client(), STUDY, EDU) == 200
    for origin in (BIZ, UNKNOWN, None):
        assert get(app.test_client(), STUDY, origin) == 404, origin
    assert get(app.test_client(), STUDY, EDU.upper()) == 200       # origins are not case sensitive


def test_an_account_gets_only_what_its_kit_and_the_websites_kit_both_allow(app, on):
    give(on, MEMBER, 'education')
    client = login(app, MEMBER)
    assert (get(client, STUDY, EDU), get(client, AI, EDU)) == (200, 200)
    assert (get(client, STUDY, BIZ), get(client, AI, BIZ)) == (404, 200)       # in both kits: only the AI
    assert (get(client, STUDY, UNKNOWN), get(client, AI, UNKNOWN)) == (404, 404)


@pytest.mark.parametrize('account_kit', [None, 'vanilla', 'business'])
def test_claiming_a_more_generous_website_does_not_help_an_account(app, on, account_kit):
    """A script can send any Origin: the account's own kit still limits it."""
    if account_kit:
        give(on, MEMBER, account_kit)
    client = login(app, MEMBER)
    assert get(client, STUDY, EDU) == 404
    token = app.test_client()
    token.post('/api/authenticate', json={'uid': MEMBER, 'password': '123Qwerty!'}, headers={'Origin': EDU})
    assert get(token, STUDY, EDU) == 404                                       # with the token cookie too


def test_admins_are_not_limited_so_nobody_is_locked_out(app, on):
    for origin in (None, UNKNOWN, BIZ):
        assert get(on.client, STUDY, origin) == 200
        assert get(on.client, '/api/frontends', origin) == 200
    assert on(enforcing=False).status_code == 200


def test_an_account_cannot_give_itself_a_kit(app, on):
    client = login(app, MEMBER)
    assert client.put('/api/user', json={'kit': 'education'}, headers={'Origin': EDU}).status_code == 200
    app.test_client().post('/api/user', json={'name': 'New', 'uid': 'kit-newcomer', 'password': '123Qwerty!x', 'kit': 'education'},
                           headers={'Origin': EDU})
    with app.app_context():
        assert User.query.filter_by(_uid=MEMBER).first().kit is None
        newcomer = User.query.filter_by(_uid='kit-newcomer').first()
        assert newcomer is not None and newcomer.kit is None           # new accounts start as Vanilla
        db.session.delete(newcomer)
        db.session.commit()
    assert client.put('/api/frontends/account', json={'uid': MEMBER, 'kit': 'education'}).status_code == 403


def test_a_preflight_is_not_limited(app, on):
    response = app.test_client().options(STUDY, headers={'Origin': UNKNOWN, 'Access-Control-Request-Method': 'GET'})
    assert response.status_code == 200


def test_the_server_rendered_features_vanish_for_a_limited_account(app, on):
    kit = login(app, MEMBER).get('/api/kit', headers={'Origin': EDU}).get_json()
    assert kit['features'] == ['core']                                          # no kit yet: Vanilla
    give(on, MEMBER, 'education')
    assert 'assignments' in login(app, MEMBER).get('/api/kit', headers={'Origin': EDU}).get_json()['features']


# --- what each website is told -----------------------------------------------------------------------------------

def test_each_website_is_told_its_own_kit_and_role_names(app, on):
    answers = {origin: app.test_client().get('/api/kit', headers={'Origin': origin}) for origin in (EDU, BIZ, UNKNOWN)}
    told = {origin: r.get_json() for origin, r in answers.items()}
    assert [told[o]['kit'] for o in (EDU, BIZ, UNKNOWN)] == ['education', 'business', 'vanilla']
    assert [told[o]['roles']['staff']['label'] for o in (EDU, BIZ, UNKNOWN)] == ['Teacher', 'Manager', 'Editor']
    assert told[UNKNOWN]['features'] == ['core'] and told[BIZ]['frontend'] == {'kit': 'business', 'recognized': True}
    assert told[UNKNOWN]['frontend']['recognized'] is False
    assert all('Origin' in r.headers['Vary'] for r in answers.values())


# --- the extra rules ----------------------------------------------------------------------------------------------

def test_a_rule_raises_the_level_a_request_needs_for_that_kit_only(app, on):
    give(on, MEMBER, 'education')
    give(on, STAFF, 'education')
    assert on('/rule', kit='education', request='GET /api/user', level='staff').status_code == 200
    assert get(login(app, MEMBER), CORE, EDU) == 403
    assert get(login(app, STAFF), CORE, EDU) == 200
    give(on, MEMBER, 'vanilla')
    assert get(login(app, MEMBER), CORE, BIZ) == 200                   # neither of its kits has the rule
    assert on('/rule', kit='education', request='GET /api/user', level=None).status_code == 200


def test_a_rule_can_close_a_request_for_the_website_or_the_account(app, on):
    give(on, MEMBER, 'education')
    on('/rule', kit='business', request='GET /api/user', level='closed')
    refused = login(app, MEMBER).get(CORE, headers={'Origin': BIZ})
    assert refused.status_code == 403 and 'not available to this frontend' in refused.get_json()['message']
    assert get(login(app, MEMBER), CORE, EDU) == 200
    give(on, MEMBER, 'business')
    assert get(login(app, MEMBER), CORE, EDU) == 403                   # the account's kit closes it too
    assert get(on.client, CORE, BIZ) == 200                            # admins are not limited


def test_a_rule_can_never_open_something_up(app, on):
    give(on, MEMBER, 'education')
    assert on('/rule', kit='education', request='GET /api/export/users', level='member').status_code == 200
    assert get(login(app, MEMBER), '/api/export/users', EDU) == 403    # it stays admin only
    with app.app_context():
        frontend_kit.save_rule('education', 'GET /api/user', 'public')     # not offered; even if stored
        db.session.commit()
    assert get(app.test_client(), CORE, EDU) == 401


@pytest.mark.parametrize('rule, needs, result', [
    ('member', 'admin', 'admin'), ('public', 'staff', 'staff'), ('admin', 'member', 'admin'), ('closed', 'public', 'closed'),
    ('nonsense', 'member', 'member'), (None, 'staff', 'staff'),
])
def test_the_level_decision_only_ever_goes_up(app, monkeypatch, rule, needs, result):
    """Checked on the decision itself: many routes also check for themselves, which would hide a mistake here."""
    rules = {('vanilla', 'GET /api/user'): rule} if rule else {}
    monkeypatch.setattr(frontend_kits, 'limits', lambda: ['vanilla'])
    monkeypatch.setattr(frontend_kits, 'saved', lambda: (True, {}, rules))
    with app.test_request_context('/'):
        assert frontend_kits.required('GET /api/user', needs) == result
        assert frontend_kits.required('POST /api/authenticate', 'public') == 'public'      # pinned


def test_an_import_restores_each_accounts_kit(app, on):
    users = [{'name': 'Imported', 'uid': 'kit-imported', 'password': '123Qwerty!x', 'kit': 'business'},
             {'name': 'Odd', 'uid': 'kit-odd', 'password': '123Qwerty!x', 'kit': 'not-a-kit'}]
    assert on.client.post('/api/export/import/users', json={'users': users}).status_code == 200
    with app.app_context():
        found = {u.uid: u.kit for u in User.query.filter(User._uid.in_(['kit-imported', 'kit-odd']))}
        for user in User.query.filter(User._uid.in_(['kit-imported', 'kit-odd'])):
            db.session.delete(user)
        db.session.commit()
    assert found == {'kit-imported': 'business', 'kit-odd': None}


def test_a_rule_applies_to_pages_too(app, on):
    give(on, STAFF, 'vanilla')
    assert get(login(app, STAFF), '/users/table2') == 200
    on('/rule', kit='vanilla', request='GET /users/table2', level='closed')
    assert get(login(app, STAFF), '/users/table2') == 403


@pytest.mark.parametrize('path, body, says', [
    ('', {'enforcing': 'yes'}, 'true or false'),
    ('/origin', {'origin': 'https://x.example/path', 'kit': 'education'}, 'only scheme, host and port'),
    ('/origin', {'origin': 'https://x.example', 'kit': 'gaming'}, 'kit must be one of'),
    ('/account', {'uid': 'student', 'kit': 'gaming'}, 'kit must be one of'),
    ('/account', {'unassigned': True, 'kit': None}, 'kit must be one of'),
    ('/rule', {'kit': 'vanilla', 'request': 'GET /api/nothing', 'level': 'staff'}, 'not a request'),
    ('/rule', {'kit': 'vanilla', 'request': 'POST /api/authenticate', 'level': 'closed'}, 'pinned'),
    ('/rule', {'kit': 'vanilla', 'request': 'GET /api/user', 'level': 'public'}, 'level must be one of'),
    ('/rule', {'kit': 'vanilla'}, 'Send a JSON object'),
])
def test_bad_changes_are_refused(admin, path, body, says):
    response = admin(path, **body)
    assert response.status_code == 400 and says in response.get_json()['message'], response.get_json()


def test_the_page_and_its_requests_are_for_admins_and_cannot_be_ruled_away(app, admin):
    for uid, status in ((None, 401), (MEMBER, 403), (STAFF, 403), (ADMIN, 200)):
        assert login(app, uid).get('/api/frontends').status_code == status
    assert login(app, ADMIN).get('/frontends/').status_code == 200
    assert login(app, None).get('/frontends/').status_code == 302
    assert admin('/account', uid='nobody-here', kit='education').status_code == 404


def test_changes_are_logged_and_counted(app, on):
    payload = on('/account', unassigned=True, kit='business').get_json()
    assert payload['accounts']['unassigned'] == 0 and payload['accounts']['assigned']['business'] > 0
    assert payload['accounts']['admins'] >= 1
    assert any('accounts without a kit the business kit' in c['detail'] and c['by'] == ADMIN for c in payload['recent_changes'])
    on('/origin', origin=BIZ, kit=None)
    assert [f['origin'] for f in on.client.get('/api/frontends').get_json()['frontends']] == [EDU]


def test_a_backup_keeps_each_accounts_kit(app, on):
    give(on, MEMBER, 'education')
    exported = on.client.get('/api/export/users').get_json()
    users = exported['users'] if isinstance(exported, dict) else exported
    assert next(u for u in users if u['uid'] == MEMBER)['kit'] == 'education'


# --- when the saved rules cannot be read -------------------------------------------------------------------------

def test_unreadable_rules_fail_closed(app, on, monkeypatch):
    def broken():
        raise RuntimeError('database down')
    give(on, MEMBER, 'education')
    monkeypatch.setattr(frontend_kit, 'read_enforcing', broken)
    assert get(app.test_client(), STUDY, EDU) == 404                   # only core features run
    assert get(login(app, MEMBER), CORE, EDU) == 503


# --- every route, for every flavor ------------------------------------------------------------------------------------

def _routes(app):
    """(method, address with example values, the features that own it) for every route the backend serves."""
    import re
    import features
    found = []
    for rule in app.url_map.iter_rules():
        if rule.endpoint == 'static':
            continue
        owners = features.features_of_blueprint(rule.endpoint.rpartition('.')[0])
        address = re.sub(r'<(?:int:)?[a-z_]+>', '1', re.sub(r'<string:[a-z_]+>', 'x', re.sub(r'<path:[a-z_]+>', 'x', rule.rule)))
        for method in sorted(rule.methods - {'HEAD', 'OPTIONS'}):
            found.append((method, address, owners))
    return found


@pytest.mark.parametrize('kit', ['vanilla', 'education', 'business'])
def test_every_route_of_a_feature_is_open_to_its_kit_and_closed_to_the_others(app, admin, kit):
    """Each flavor's website, with an account of that flavor, reaches exactly the features of its kit that the backend
    has on, and every other feature's routes answer 404. Every route is called, with the same request, both ways.

    A closed route must answer 404. An open one must not answer 404 where an unlimited admin does not (the admin's
    answer is the baseline, since a made-up example value can earn a route its own 404)."""
    import features
    site = f'https://{kit}.example.org'
    assert admin('/origin', origin=site, kit=kit).status_code == 200
    assert admin('/account', uid=MEMBER, kit=kit).status_code == 200
    assert admin(enforcing=True).status_code == 200

    backend_has = set(features.enabled_features())          # no request here, so nothing is narrowed
    kit_has = features._preset(kit)
    visitor, member = app.test_client(), login(app, MEMBER)
    wrongly_closed, wrongly_open, open_routes, closed_routes = [], [], 0, 0
    for method, address, owners in _routes(app):
        if (method, address) in {('DELETE', '/api/authenticate'), ('GET', '/logout')}:
            continue                                       # these end the session this test is using
        core = features.CORE in owners or not owners        # the gate never touches these
        allowed = core or bool(owners & backend_has & kit_has)
        answers = {who: client.open(address, method=method, headers={'Origin': site}, json={}).status_code
                   for who, client in (('account', member), ('visitor', visitor))}
        if not allowed:
            closed_routes += 1
            wrongly_open += [f'{who}: {method} {address} -> {status}' for who, status in answers.items() if status != 404]
        elif not core:
            open_routes += 1
            baseline = admin.client.open(address, method=method, json={}).status_code
            if baseline != 404:
                wrongly_closed += [f'{who}: {method} {address}' for who, status in answers.items() if status == 404]
    print(f'{kit}: {open_routes} switchable-feature routes open, {closed_routes} closed')
    assert wrongly_closed == [] and wrongly_open == []
    assert closed_routes > 0 and (open_routes > 0 or kit == 'vanilla'), 'the check found nothing to compare'


# --- sharper edges ---------------------------------------------------------------------------------------------

def test_who_is_calling_is_looked_up_once_per_request(app, on, monkeypatch):
    from api import authorize
    give(on, MEMBER, 'education')
    real, lookups = authorize._identify, []
    monkeypatch.setattr(authorize, '_identify', lambda: lookups.append(1) or real())
    assert get(login(app, MEMBER), CORE, EDU) == 200
    assert len(lookups) == 1                            # the gate, the permission check and the route share it


def test_what_one_request_worked_out_never_leaks_into_another(app, on):
    """Flask's g can outlive a request when it runs inside an app context someone already holds."""
    give(on, MEMBER, 'education')
    client = app.test_client()
    with app.app_context():
        assert client.get(STUDY, headers={'Origin': EDU}).status_code == 200
        assert client.get(STUDY, headers={'Origin': UNKNOWN}).status_code == 404
        assert client.get(STUDY, headers={'Origin': EDU}).status_code == 200
        assert client.get(STUDY, headers={'Origin': BIZ}).status_code == 404


def test_an_admin_can_still_bulk_create_accounts_when_a_rule_closes_sign_up(app, on):
    on('/rule', kit='vanilla', request='POST /api/user', level='closed')
    assert app.test_client().post('/api/user', json={'name': 'N', 'uid': 'kit-closed', 'password': '123Qwerty!x'}).status_code == 403
    people = [{'name': 'Bulk One', 'uid': 'kit-bulk-one', 'email': 'one@example.org'}]
    answer = on.client.post('/api/users', json=people).get_json()
    with app.app_context():
        made = User.query.filter_by(_uid='kit-bulk-one').first()
        found = made is not None
        if found:
            db.session.delete(made)
            db.session.commit()
    assert found and answer == {'errors': []}


def test_a_request_the_backend_makes_to_itself_is_not_limited_like_an_outside_caller(app, on):
    """The marker is in the WSGI environment, which only the backend itself can write."""
    assert app.test_client().get(STUDY, headers={'Origin': UNKNOWN}).status_code == 404
    inside = app.test_client().get(STUDY, headers={'Origin': UNKNOWN}, environ_overrides={frontend_kits.INTERNAL: True})
    assert inside.status_code == 200


@pytest.mark.parametrize('header', ['ocs.internal', 'Ocs-Internal', 'OCS_INTERNAL', 'X-Ocs-Internal'])
def test_no_client_can_pose_as_the_backend_itself(app, on, header):
    assert get(app.test_client(), STUDY, UNKNOWN) == 404
    response = app.test_client().get(STUDY, headers={'Origin': UNKNOWN, header: 'True'})
    assert response.status_code == 404


# --- checking a caller before the rules are on ----------------------------------------------------------------------

def preview(admin, **query):
    from urllib.parse import urlencode
    return admin.client.get('/api/frontends/preview?' + urlencode(query))


def test_the_preview_shows_what_a_caller_would_get_even_while_the_rules_are_off(app, admin):
    admin('/origin', origin=EDU, kit='education')
    admin('/rule', kit='education', request='GET /api/user', level='staff')
    give(admin, MEMBER, 'education')
    answer = preview(admin, origin=EDU, uid=MEMBER).get_json()
    assert answer['enforcing'] is False and answer['limited_by'] == ['education', 'education']
    assert answer['website'] == {'address': EDU, 'kit': 'education', 'recognized': True}
    assert answer['account'] == {'uid': MEMBER, 'kit': 'education'} and not answer['not_limited']
    assert 'assignments' in answer['features'] and 'assignments' not in answer['features_lost']
    assert {(r['kit'], r['request'], r['level']) for r in answer['rules']} == {('education', 'GET /api/user', 'staff')}
    assert get(app.test_client(), STUDY, UNKNOWN) == 200               # and nothing was actually limited


def test_the_preview_of_a_script_a_stranger_an_admin_and_an_account_without_a_kit(app, admin):
    admin('/origin', origin=EDU, kit='education')
    script = preview(admin).get_json()
    assert script['website'] == {'address': None, 'kit': 'vanilla', 'recognized': False} and script['features'] == ['core']
    stranger = preview(admin, origin=UNKNOWN).get_json()
    assert stranger['website']['recognized'] is False and stranger['features'] == ['core']
    boss = preview(admin, origin=UNKNOWN, uid=ADMIN).get_json()
    assert boss['not_limited'] is True and boss['limited_by'] == [] and len(boss['features']) > 1
    plain = preview(admin, origin=EDU, uid=MEMBER).get_json()
    assert plain['account']['kit'] is None and plain['limited_by'] == ['education', 'vanilla'] and plain['features'] == ['core']
    assert 'assignments' in plain['features_lost']


@pytest.mark.parametrize('query, status, says', [
    ({'origin': 'https://x.example/path'}, 400, 'only scheme, host and port'),
    ({'uid': 'nobody-here'}, 404, 'There is no account'),
])
def test_the_preview_refuses_what_it_cannot_check(admin, query, status, says):
    answer = preview(admin, **query)
    assert answer.status_code == status and says in answer.get_json()['message']


def test_the_preview_is_for_admins_and_the_page_has_its_card(app, admin):
    assert [login(app, uid).get('/api/frontends/preview').status_code for uid in (None, MEMBER, STAFF, ADMIN)] == [401, 403, 403, 200]
    page = login(app, ADMIN).get('/frontends/').get_data(as_text=True)
    assert 'Check a caller' in page and 'id="preview"' in page
