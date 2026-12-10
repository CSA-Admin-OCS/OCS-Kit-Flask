# Changelog

All notable changes to the OCS-in-a-Kit backend, newest first. Dates are year-month-day. **Breaking** marks a change that may need action when you update.

## Upgrading from v0.3.0

This release changes database tables, so back up first.

- Docker upgrades the database at start. Without Docker, run `python scripts/db_upgrade.py`.
- With MySQL in Docker, take your own snapshot and set `ALLOW_NO_BACKUP=true` for that one start, or the container refuses to start.

## Unreleased · 2026-12-07 · Vanilla is now Website

Areas: Features, Administration, Database

The kit called Vanilla is now called Website, matching the three OCS-in-a-Kit products: Website, Business and Education. A Website site is static and needs no backend; on a backend, this kit still means core only.

### Changed

- **Breaking:** `GET /api/kit` reports `website` where it reported `vanilla`. A website or script that compares the kit name should accept both until it is updated.
- `KIT=vanilla`, the kit APIs and old backups still accept `vanilla`, and the startup log asks to change `.env`. Upgrading the database renames it wherever it is stored.

## Unreleased · 2026-12-03 · A clear answer for an outdated database

Areas: Database, API

### Changed

- **Breaking:** While the database is older than the code, every request is answered `597 Outdated Database`, with the command to run, instead of failing with a stack trace. 597 is this backend's own status code: monitoring should treat it as a server error.


## Unreleased · 2026-12-01 · A kit for each website

Areas: Administration, Security, Database

One backend can now serve Vanilla, Education and Business websites, each with its own limits.

### Added

- A Frontends page to give each website and account a kit, and to raise or close requests per kit. It is off until an admin turns it on.
- On that page, a check of what a given website and account would get, before the rules are on.

### Changed

- **Breaking:** The database gains four tables and a `kit` column on accounts, so this update must upgrade the database. With MySQL in Docker it needs your own snapshot and `ALLOW_NO_BACKUP=true`.

### Known issues

- The kits share one database, and a script can claim to be any website. Account kits are what hold against that.

## Upgrading to v0.3.0

From `v0.2.0` or `v0.1.0`, back up `./instance` and your MySQL database, then:

- Read the security fix of 2026-12-01 below, and change your secrets if it applies to you.
- Install the requirements again, or rebuild the images.
- Run `python scripts/db_upgrade.py` if you do not use Docker. Docker does it at start.
- Add any routes of your own to [`permissions.json`](permissions.json).
- Check anything that calls the API against the entries marked **Breaking** below.

[Compare v0.2.0 with v0.3.0](https://github.com/CSA-Admin-OCS/OCS-Kit-Flask/compare/v0.2.0...v0.3.0)

## v0.3.0 · 2026-12-01 · Security fix for account pictures

Areas: Security, API

**Update as soon as you can.** An account could reach files outside the uploads folder, including files that hold secrets. `v0.1.0` and `v0.2.0` are affected, and `v0.3.0` fixes it.

### Security

- Usernames and picture filenames can no longer lead outside the uploads folder, including values already stored.
- If people you do not trust could sign up or sign in, assume secrets may have been read: change `SECRET_KEY`, the database password, API keys and account passwords.
- An account whose username or picture name contains a slash is a sign of an attempt. Finding none does not prove there was none.

### Changed

- **Breaking:** A username cannot contain a slash, a backslash or control characters, or be `.`, `..` or `default`. A picture is named by its filename alone. Either is refused with 400.

## Unreleased · 2026-11-30 · Public events for Vanilla and Business

Areas: Administration, Interface

### Added

- On the events feature branch, Vanilla and Business admins can customize a public events page, publish announcements immediately or schedule them, and add photos to a recent-event gallery. Announcements drop off the optional scrolling ticker when events end. The events feature is not yet part of a Kit release.

## v0.3.0 · 2026-11-30 · Upgrades that keep your data

Areas: Database, Deployment, Interface

A new release no longer means rebuilding the database and losing your settings.

### Added

- Database migrations, and `scripts/db_upgrade.py` to apply them without losing data. A backup is taken first when tables change. See [Upgrading](README.md#upgrading).
- This changelog, also shown on your site at `/changelog/`.
- OCS JumpStart is a seven-sprint onboarding program with 30 chapters, daily practice and progress tracking.
- A Docs or Interactive switch in JumpStart. Interactive mode goes sprint by sprint, with flip cards and a multiple-choice quiz per chapter; a day's mission unlocks at 100%.

### Changed

- **Breaking:** Docker upgrades the database at every start, and the container stops if the database cannot be reached or does not match. Before, it started anyway.
- **Breaking:** To change tables on MySQL, the Docker image needs your own snapshot and `ALLOW_NO_BACKUP=true` for that one start, because it has no `mysqldump`.
- A quiet interactive background replaces the animated birds.

### Fixed

- The first start with MySQL in Docker refused to run, because it could not back up an empty database.

### Known issues

- Sign-in has no rate limit or lockout. Add one at your web server before putting the backend on the internet.
- There is no second sign-in factor, and no way to suspend an account other than deleting it.
- Run a single instance while upgrading. The `mysqldump` backup, used only outside Docker, has not been tested.

## v0.3.0 · 2026-11-23 · OCS JumpStart

Areas: Documentation, Interface

### Added

- OCS JumpStart at `/jumpstart/`, a guide to how the backend works.

### Fixed

- A first run without Docker failed because `instance/volumes` did not exist.
- The navigation bar was wider than a phone screen.
- Outlined buttons were hard to read in light mode.

## v0.3.0 · 2026-11-21 · Permissions, roles and web security

Areas: Security, Administration, API, Interface

Admins can now control who may do what, and which websites may call the backend, without a restart.

### Added

- A Permissions page that sets the access level of each request.
- A Roles page to add and rename roles, set each role's tier (L1 to L4) and assign roles.
- A CORS page to choose which websites may call the backend.
- A new home page, a Q&A guide at `/help/`, a new logo, and light and dark mode.

### Changed

- **Breaking:** Every request must be listed in `permissions.json`. An unlisted route answers 403.
- **Breaking:** Several open requests now need more access. Bulk user creation is admin-only, and the AI and code-running endpoints need a sign-in.
- **Breaking:** Responses say `organization` and `organization_name` instead of `school` and `school_name`. Requests may still use the old names.
- **Breaking:** Deleting a user answers 200 with a message instead of 204, and 409 if the account still owns records.
- `SCHOOL_NAME` and `SCHOOL_LOGO_URL` are now `ORG_NAME` and `ORG_LOGO_URL`. The old names still work.

### Removed

- **Breaking:** The Kasm integration, its pages and `KASM_*` settings.
- **Breaking:** `static/assets/kit_logo.svg`. Change `ORG_LOGO_URL` if it points there.
- The `Flask-Cors` dependency.

### Fixed

- Deleting a user could report success when nothing was deleted.
- An admin could delete their own account.
- The Edit button in User Management did nothing.

### Security

- A request that is not listed in `permissions.json` is refused instead of being open.

## v0.3.0 · 2026-11-02 · Kit switching and leaner images

Areas: Administration, Deployment

### Added

- Admins can apply a whole kit while the backend is running.
- Health checks for the Docker images.

### Changed

- **Breaking:** The backend image no longer includes Node, git or a compiler, and only `instance/` is writable. Submitted code runs in the `code_runner` service.
- If saved kit settings cannot be read, only core features run.
- Switching a kit or feature on never creates accounts.

### Fixed

- A malformed feature update answered 500 instead of 400.

### Security

- The socket server no longer runs with the debugger on.

## v0.2.0 · 2026-10-26 · Kits

Areas: Features, Security

### Added

- Kits (Vanilla, Education, Business), chosen with `KIT` and `FEATURES`.
- Admins can turn features on and off without a restart.
- `GET /api/kit`, which reports the kit and its features.

### Changed

- **Breaking:** Every password must follow the password rule. The development default changed from `password` to `123Qwerty!`.

### Security

- Admin pages require a signed-in staff member or admin. Before, any signed-in account could delete users.

[Compare v0.1.0 with v0.2.0](https://github.com/CSA-Admin-OCS/OCS-Kit-Flask/compare/v0.1.0...v0.2.0)

## v0.1.0 · 2026-10-15 · First release

Areas: Features

### Added

- The REST API, an admin interface, SQLite and MySQL support, and Docker setup.
