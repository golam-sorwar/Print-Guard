# Contributing

1. Open an issue first for anything bigger than a small fix.
2. Branch from `main`: `feature/printer-quotas`, `fix/popup-focus`, `docs/restore-steps`.
3. Make the change with a test. [docs/development.md](docs/development.md) explains how to run them, and
   [docs/architecture.md](docs/architecture.md) where things are.
4. Add a line under *Unreleased* in `CHANGELOG.md` if users or administrators will notice the change.
5. Open a pull request into `main`. Tests must pass.

Be kind and assume good intent. Comments that insult or harass people are removed.

By contributing, you agree that your work is published under the [Apache License 2.0](LICENSE).

## Commit messages

[Conventional Commits](https://www.conventionalcommits.org): `type: what changed`, for example
`fix: keep the popup in front on Windows`. Types: `feat`, `fix`, `docs`, `test`, `refactor`, `build`, `ci`, `chore`.
Add `!` when administrators must do something, such as `feat!: rename the archive settings`.

## Rules that protect users

- If anything is unclear or fails, nothing prints. Never turn an error into permission to print.
- `server/cups/printguard` is the enforcement point. Changes to it need an end-to-end test.
- Never log or store passwords. Never put real names, documents, addresses or keys in issues, tests or examples:
  use `example.com` and `example.test`.
- Document names and files come from anyone. Show them as text only, and check sizes before using them.

## Style

Follow the code around you. Comments say why, not what. Text for users is short and in plain words. Prefer Ubuntu's own
Python packages, and avoid new dependencies.

Using Claude Code or another AI tool? Its instructions are in [CLAUDE.md](CLAUDE.md). You are responsible for what you submit.
