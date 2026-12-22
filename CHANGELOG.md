# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions: [Semantic Versioning](https://semver.org).

## [Unreleased]

## [0.1.0] - 2026-12-22

First public version. An early release for trying out: start with one computer.

### Added
- ERP sign-in before anything prints on a controlled printer; other printers are not affected
- "Print and sign out" or "Print and stay signed in", with a time limit and a notice for each automatic print
- Print history with search, totals per printer, printer groups and CSV export, for administrators only
- Encrypted copy of every printed document, automatic deletion, and "Keep for investigation"
- Audit log that shows tampering
- Built-in admin account, and a settings page to change and test the ERP verify link
- Desktop app for Windows and macOS, and an install page for staff
- Backup, verification and health check commands
- Guides with pictures, including one for staff
- Apache 2.0 licence

### Known limitations
- Tested end to end on Ubuntu 24.04 with stand-in printers and ERP, but not yet on real Windows or Mac computers or physical printers
- The installers are not signed, so Windows and macOS show a warning

[Unreleased]: https://github.com/golam-sorwar/Print-Guard/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/golam-sorwar/Print-Guard/releases/tag/v0.1.0
