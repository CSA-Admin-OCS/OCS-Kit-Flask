"""597 Outdated Database: the answer to every request while the database is older than the code.

Without it, the first request that needs a new column fails with a stack trace ("no such column: users.kit"). With it,
pages say what to run and the API answers in JSON, both with the status line "597 Outdated Database". 597 is this
backend's own code, not a registered one: anything that does not know it treats it as a server error (5xx), which is
what it is.

Whether the database is outdated is worked out by db_schema.outdated(). Once it is not, it is never asked again; while
it is, it is asked again every few seconds, so running python scripts/db_upgrade.py fixes a running server with no
restart. If the question cannot be answered (the database is unreachable), requests go on and fail as they would.

The check runs before every other one, and neither the page nor the JSON reads the database. Static files and CORS
preflights are let through, so a website can read the answer.
"""
import time

from flask import Response, json, request

import db_schema

CODE = 597
STATUS = '597 Outdated Database'
RECHECK_SECONDS = 2
COMMAND = 'python scripts/db_upgrade.py'
MESSAGE = f'The database is older than this version of the backend. Run: {COMMAND}'

# self-contained: the site's own layout shows who is signed in, which reads the very database that is out of date
PAGE = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{STATUS}</title>
<style>
    :root {{ color-scheme: light dark; --bg: #f5f6f8; --card: #fff; --text: #1f2933; --muted: #5c6773; --border: #d9dee5; }}
    @media (prefers-color-scheme: dark) {{ :root {{ --bg: #0f1623; --card: #13243b; --text: #e8eef6; --muted: #a3b3c6; --border: #2d4468; }} }}
    body {{ margin: 0; background: var(--bg); color: var(--text); font: 16px/1.5 system-ui, sans-serif; }}
    main {{ max-width: 34rem; margin: 12vh auto; padding: 1.5rem; background: var(--card); border: 1px solid var(--border); border-radius: .5rem; }}
    @media (max-width: 36rem) {{ main {{ margin: 1rem; }} }}
    .code {{ color: var(--muted); font-size: .85rem; letter-spacing: .08em; text-transform: uppercase; margin: 0; }}
    h1 {{ margin: .2rem 0 1rem; font-size: 1.6rem; }}
    pre {{ background: #11161d; color: #e6edf3; padding: .8rem 1rem; border-radius: .4rem; overflow-x: auto; }}
    .muted {{ color: var(--muted); font-size: .92rem; }}
</style>
</head>
<body>
<main>
    <p class="code">Error {CODE}</p>
    <h1>Outdated Database</h1>
    <p>The database is older than this version of the backend. Upgrading keeps the data, and takes a backup first.</p>
    <pre>{COMMAND}</pre>
    <p class="muted">Run it in the backend's folder, then reload this page. No restart is needed. In Docker the upgrade
    runs at every start, so restarting the container does it.</p>
</main>
<script>
    // the browser's own "Failed to load resource" line is only recorded when its tools were already open; this one is
    // kept, so it is there whenever someone looks at the console
    console.error("{STATUS}: {MESSAGE}");
</script>
</body>
</html>
'''


class Watch:
    """Remembers whether the database is outdated. check() -> bool; clock() -> seconds."""

    def __init__(self, check, clock=time.monotonic):
        self.check, self.clock = check, clock
        self.reset()

    def reset(self):
        self.up_to_date, self.outdated, self.asked_at = False, False, None

    def is_outdated(self):
        if self.up_to_date:
            return False
        now = self.clock()
        if self.asked_at is None or now - self.asked_at >= RECHECK_SECONDS:
            self.asked_at = now
            try:
                self.outdated = bool(self.check())
                self.up_to_date = not self.outdated
            except Exception as error:   # cannot tell: let the request go on, and ask again later
                self.outdated = False
                from flask import current_app
                current_app.logger.warning(f'outdated database: could not check: {type(error).__name__}')
        return self.outdated


def answer(api_paths):
    """The 597 response for this request: JSON for the API, a page for everything else."""
    wants_json = request.path.startswith(api_paths) or request.accept_mimetypes.best == 'application/json'
    if wants_json:
        response = Response(json.dumps({'message': MESSAGE, 'data': None, 'error': 'Outdated Database'}),
                            mimetype='application/json')
    else:
        response = Response(PAGE, mimetype='text/html')
    response.status = STATUS
    response.headers['Cache-Control'] = 'no-store'
    return response


def init_app(app, db):
    """Refuse requests while the database is outdated. Call it before any other check is registered."""
    import permissions

    watch = Watch(lambda: db_schema.outdated(db.engine, db.metadata))
    app.extensions['outdated_database'] = watch

    @app.before_request
    def _refuse_while_outdated():
        if request.method == 'OPTIONS' or request.endpoint == 'static':
            return None
        return answer(permissions.api_paths()) if watch.is_outdated() else None
