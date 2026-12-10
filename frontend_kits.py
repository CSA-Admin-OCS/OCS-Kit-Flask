"""Per-frontend kits: one backend serving Education and Business sites, each with its own limits.

A browser says which website is calling (the Origin header). An admin gives each website's address a kit, and each
account a kit, on the Frontends page. While the rules are ON, a request gets only what ALL of these allow:

    the backend      the features that are on, and the levels in permissions.json / the Permissions page
    the frontend     its kit's features, and that kit's rules (a request raised to a higher level, or closed)
    the account      the same, for the kit of the account that is signed in

They only ever take away. A caller whose address has no kit (a script, a new site, no Origin at all) is limited as
Website: core only. So is an account that has not been given a kit. Admin accounts are not limited, so the admins can never
lock themselves out. The rules are OFF until an admin turns them on, so installing this changes nothing.

What it does and does not protect: a web page cannot fake its Origin, but a script can send any it likes. That is why
the account's kit, which only an admin sets, limits the request too. A caller with no account is limited by the Origin
alone, and what is open to anyone stays open to anyone who claims the right address. The kits share one database:
this limits what may be done, not which records are seen.

features.py asks allowed_features() and permissions.py asks required(). If what admins saved cannot be read, only core
features run and requests that need the rules answer 503.
"""
from flask import g, has_request_context, request

import features
import permissions
import roles
from model import frontend_kit

UNKNOWN_KIT = 'website'   # an unrecognized frontend, and an account with no kit: core only
INTERNAL = 'ocs.internal'  # set in the WSGI environment of a request the backend makes to itself; no client can send it
CLOSED = 'closed'         # a rule that takes a request away altogether


def kits():
    """The kit ids a frontend or an account can be given, with their names."""
    return {kit_id: kit['name'] for kit_id, kit in features.load_catalog()['kits'].items()}


# --- the decisions, which need no request (the Frontends page uses them to preview a caller) -----------------------

def kit_of_origin(origin, known):
    """(kit, recognized) for a website address, given {address: kit}."""
    kit = known.get((origin or '').casefold())
    return (kit, True) if kit in kits() else (UNKNOWN_KIT, False)


def limiting_kits(origin, user, known):
    """The kits that limit a caller: its website's and, when signed in, its account's. Admin accounts have none."""
    website = kit_of_origin(origin, known)[0]
    if user is None:
        return [website]
    if roles.rank(user.role) >= permissions.RANK['admin']:
        return []
    return [website, user.kit if user.kit in kits() else UNKNOWN_KIT]


def features_within(kit_ids):
    """The features all of these kits have."""
    allowed = set(features.feature_ids())
    for kit in kit_ids:
        allowed &= features._preset(kit)
    return allowed


def level_within(kit_ids, line, level, rules):
    """The level `line` needs, given it needs `level` for everyone: the same or higher, or CLOSED. Pinned requests are
    never touched."""
    if line in permissions.pinned():
        return level
    for kit in kit_ids:
        rule = rules.get((kit, line))
        if rule == CLOSED:
            return CLOSED
        if rule in permissions.RANK and permissions.RANK[rule] > permissions.RANK[level]:
            level = rule
    return level


# --- this request ----------------------------------------------------------------------------------------------

def _this_request():
    return request._get_current_object()


def _held(name):
    """What was worked out for this request, or None. Keyed by the request itself: g can outlive one request, for
    instance when a route makes another request through a test client."""
    held = g.get(name)
    return held[1] if held is not None and held[0] is _this_request() else None


def _hold(name, value):
    setattr(g, name, (_this_request(), value))
    return value


def saved():
    """(enforcing, {origin: kit}, {(kit, request): level}), read once per request. Raises if unreadable."""
    held = _held('_frontend_saved')
    if held is None:
        on = frontend_kit.read_enforcing()
        held = _hold('_frontend_saved', (on, frontend_kit.read_origins() if on else {}, frontend_kit.read_rules() if on else {}))
    return held


def forget_saved():
    for name in ('_frontend_saved', '_frontend_caps'):
        g.pop(name, None)


def frontend_of_request():
    """(kit, recognized) for the website calling."""
    return kit_of_origin(request.headers.get('Origin'), saved()[1])


def _signed_in():
    from api.authorize import identify  # imported late: it needs the User model
    user, _refusal = identify()
    return user   # None for nobody, and for a login that is no longer good: the permission check answers that


def limits():
    """The kits that limit this request, or an empty list when none do. Raises if the saved rules cannot be read."""
    # A preflight carries no login and does nothing; limiting it would block an admin's browser before the real
    # request. A request the backend makes to itself (admin bulk create) is no outside caller.
    if not has_request_context() or request.method == 'OPTIONS' or request.environ.get(INTERNAL):
        return []
    held = _held('_frontend_caps')
    if held is None:
        _hold('_frontend_caps', [])     # first, so that working it out cannot ask again
        try:
            held = _hold('_frontend_caps', limiting_kits(request.headers.get('Origin'), _signed_in(), saved()[1]) if saved()[0] else [])
        except Exception:
            g.pop('_frontend_caps', None)
            raise
    return held


def allowed_features():
    """The features this request may use, or None when it is not limited."""
    try:
        caps = limits()
    except Exception:
        from flask import current_app
        current_app.logger.exception('frontend kits: the rules cannot be read, so only core features run')
        return {features.CORE}
    return features_within(caps) if caps else None


def required(line, level):
    """The level request `line` needs from this caller, given it needs `level` for everyone: the same or higher, or
    CLOSED. Raises if the saved rules cannot be read, except for pinned requests (sign-in, the admin pages), which are
    never limited and so never ask."""
    if line in permissions.pinned():
        return level
    caps = limits()
    return level_within(caps, line, level, saved()[2]) if caps else level
