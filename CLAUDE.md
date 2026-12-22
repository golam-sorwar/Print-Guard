# Print Guard

Company printers print only after an ERP sign-in, with history and stored copies. Python server on CUPS (`server/`),
Electron popup (`desktop-app/`). Read `docs/architecture.md` before changing how printing works.

## Never break these

- Fail closed: any error or doubt means nothing prints. Never turn an error into permission.
- `server/cups/printguard` is the enforcement point. The popup is only a convenience.
- Never log or store a password. ERP errors must not include one.
- Opening a stored document must be written to the audit log first.
- Printers that are not controlled must keep working exactly as before.
- This repository is public. No real names, organisations, addresses, documents or keys, in code, tests, pictures or
  commits. Use `example.com`, `example.test` and `192.168.1.x`.

## Commands

    /usr/bin/python3 -m pytest server/tests        # quick tests, Ubuntu 24.04 packages
    python3 docs/check.py                          # links and pictures in the guides
    cd desktop-app && npm ci && npm run build:win  # Windows installer; build:mac needs a Mac
    node docs/make-images.js                       # redraw the pictures after changing a page

`tests/e2e` wipes Print Guard's data and changes the machine's print system. Run it only on a disposable machine.

## Working here

- Use the Python versions Ubuntu 24.04 ships (FastAPI 0.101, pydantic 1), not newer ones from pip.
- Avoid new dependencies. Follow the style of the code around you. Comments say why, not what.
- Show document names as text only (`textContent`); they come from anyone.
- New database column: add it to `SCHEMA` and `ADDED_COLUMNS` in `db.py`.
- With the change, update its test, its guide in `docs/`, and *Unreleased* in `CHANGELOG.md`.
- Text for users is short, in plain words, British spelling.

## Git

- Conventional Commits: `feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `build:`, `ci:`, `chore:`.
- Do not add `Co-Authored-By`, session links or other AI credits to commits or pull requests.
- Versions and tags: see "Versions and tags" in `docs/development.md`. Only a maintainer creates tags; never move one.
