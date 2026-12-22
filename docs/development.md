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

## Guides and pictures

Guides are plain Markdown in `docs/`, shown by GitHub. There is no separate site to build or keep running.

- Change the guide in the same pull request as the code. One topic has one home; link to it instead of repeating it.
- A new guide goes in the table in [docs/README.md](README.md).
- The pictures are drawn from the real pages with invented data. After changing a page, redraw them:

      npm install --no-save playwright && npx playwright install chromium
      node docs/make-images.js

- `python3 docs/check.py` finds broken links, missing or unused pictures and unlisted guides. GitHub runs it on every push.
- Diagrams are Mermaid text, so they can be edited without a drawing program.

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

Tags are the version with a `v` in front (`v0.1.0`), on `main` only, and never moved. The version lives in
`desktop-app/package.json`; the release stops if the tag does not match it or `CHANGELOG.md` has no entry.

## Release

1. In a pull request: `cd desktop-app && npm version --no-git-tag-version 0.2.0`, and move the *Unreleased* entries in
   `CHANGELOG.md` under the new version and date.
2. After merging:

       git switch main && git pull
       git tag -a v0.2.0 -m "Print Guard 0.2.0" && git push origin v0.2.0

   Or on GitHub: **Releases > Draft a new release**, type the new tag `v0.2.0`, target `main`, and publish. The files and
   notes are added when the build finishes.

GitHub tests, builds both installers, and publishes a release with `PrintGuard-Windows.exe`, `PrintGuard-macOS.pkg`,
`print-guard-server.tar.gz` and checksums. The names never change, so the download links in the README always give the latest. The server package includes the installers, so after `sudo ./install.sh` staff get the new version at
`/install`.

## Regular maintenance

| When | What |
|---|---|
| Monthly | Dependabot opens up to two pull requests: one for the desktop app, one for GitHub Actions. Merge them when the checks pass. For a new major version, read its release notes first |
| Monthly | Answer open issues, and close those that are done |
| When Dependabot reports a security problem | Update, then publish a patch version |
| Every few months | Check that the Electron version is still supported (electronjs.org), and release if not |
| Before each release | Try the installers on a real Windows computer and a real Mac |

A pull request that touches `desktop-app/` or the release workflow also builds both installers, without publishing them.

## Changing the database

Add the column to `SCHEMA` and to `ADDED_COLUMNS` in `db.py`. Existing databases are upgraded at the next start.
