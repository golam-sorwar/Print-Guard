# Develop, test and release

## Tests

Quick tests, on Ubuntu 24.04 with the packages listed in `server/install.sh` and `python3-pytest`:

    /usr/bin/python3 -m pytest server/tests

Full test with real CUPS and the real app, **on a disposable machine only**:

    cd desktop-app && npm ci && npx install-electron && cd ..
    npm install --no-save playwright && npx playwright install chromium
    sudo tests/e2e/setup.sh --disposable
    sudo xvfb-run -a node tests/e2e/run.js [folder-for-screenshots]

Both run on GitHub for every push (`.github/workflows/test.yml`).

Use the Python libraries that Ubuntu 24.04 ships, not newer ones from pip: the server installs from Ubuntu so that
security updates arrive with the system.

## Build the apps

| | Command in `desktop-app/` | Where |
|---|---|---|
| Windows | `npm run build:win` | Linux with `nsis` installed |
| macOS | `npm run build:mac` | A Mac |

## Versions and tags

[Semantic Versioning](https://semver.org): `MAJOR.MINOR.PATCH`. Before 1.0, a minor version may contain breaking changes.

| Change | Example |
|---|---|
| Fix only | 0.1.0 to 0.1.1 |
| New feature | 0.1.1 to 0.2.0 |
| Admins must change something when updating (after 1.0) | 1.4.0 to 2.0.0 |

Tags are the version with a `v` in front (`v0.1.0`), annotated, on `main` only, and never moved. The version lives in
`desktop-app/package.json`; the release stops if the tag does not match it or `CHANGELOG.md` has no entry.

## Release

1. In a pull request: `cd desktop-app && npm version --no-git-tag-version 0.2.0`, and move the *Unreleased* entries in
   `CHANGELOG.md` under the new version and date.
2. After merging:

       git switch main && git pull
       git tag -a v0.2.0 -m "Print Guard 0.2.0" && git push origin v0.2.0

GitHub tests, builds both installers, and publishes a release with the installers, `print-guard-server.tar.gz` and
checksums. The server package includes the installers, so after `sudo ./install.sh` staff get the new version at
`/install`.

## Changing the database

Add the column to `SCHEMA` and to `ADDED_COLUMNS` in `db.py`. Existing databases are upgraded at the next start.
