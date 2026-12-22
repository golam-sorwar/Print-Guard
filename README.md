# Print Guard

ERP sign-in, history and document storage for company printers, on Windows and macOS.

[![Test](https://github.com/golam-sorwar/Print-Guard/actions/workflows/test.yml/badge.svg)](https://github.com/golam-sorwar/Print-Guard/actions/workflows/test.yml)
[![Version](https://img.shields.io/github/v/release/golam-sorwar/Print-Guard?label=version)](https://github.com/golam-sorwar/Print-Guard/releases/latest)
[![Licence: Apache 2.0](https://img.shields.io/badge/licence-Apache%202.0-blue.svg)](LICENSE)

Print on a controlled printer, and this opens on your computer. Nothing prints until the ERP accepts the sign-in.

<img src="docs/images/popup.png" width="520" alt="Sign-in window listing two waiting documents, with buttons Don't print, Print and sign out, and Print and stay signed in">

## What it does

- **Sign-in:** a document prints only after a valid ERP email and password. Staff can sign out at once or stay signed in for a
  short time to print more.
- **History:** who printed what, when, how many pages, from which computer, location and IP, on which printer.
- **Stored copies:** an encrypted copy of every printed document, opened only by administrators, who must give a reason.
- **Audit log:** everything administrators do.
- **Only the printers you choose:** personal and other printers keep working as before.

Administrators see every print in one place:

![Print history page with totals per printer and a list of documents, people, computers and results](docs/images/history.png)

## How it works

```mermaid
flowchart LR
    pc["Staff computer<br>(Windows or Mac)"] -->|document| server["Print Guard server<br>holds the document"]
    server -->|asks to sign in| pc
    server <-->|checks email and password| erp["Your ERP"]
    server -->|only after a valid sign-in| printer["Controlled printer"]
    pc -->|not affected| other["Personal and other printers"]
```

The server decides, not the popup. Closing or removing the app only means nothing prints.

> **Status: 0.1, early version.** Tested end to end on Ubuntu 24.04 with a real print system and stand-in printers and ERP.
> Not yet proven on Windows, macOS or physical printers. Pilot it on one computer first.

## Download

| | Latest version |
|---|---|
| Windows 10 and 11 | [PrintGuard-Windows.exe](https://github.com/golam-sorwar/Print-Guard/releases/latest/download/PrintGuard-Windows.exe) |
| macOS (Apple and Intel) | [PrintGuard-macOS.pkg](https://github.com/golam-sorwar/Print-Guard/releases/latest/download/PrintGuard-macOS.pkg) |
| Server, Ubuntu 24.04 (includes both apps) | [print-guard-server.tar.gz](https://github.com/golam-sorwar/Print-Guard/releases/latest/download/print-guard-server.tar.gz) |

[All versions, notes and checksums](https://github.com/golam-sorwar/Print-Guard/releases). Set up the server first: the apps need it.
Once it runs, staff can get the app from `https://YOUR-SERVER:8443/install`. The installers are not signed yet, so Windows and
macOS [show a warning](docs/install-computers.md#security-warnings-on-install).

## Guides

| I want to | Read |
|---|---|
| Install it | [Server and printers](docs/install-server.md), then [computers](docs/install-computers.md) |
| Print with it | [Guide for staff](docs/using.md) |
| Everything else | [All guides](docs/README.md) |

## What is in here

    server/         Print server, web pages, installer       (Python, CUPS)
    desktop-app/    Sign-in popup for Windows and macOS       (Electron)
    client-setup/   Scripts that add the printers to a computer
    tests/e2e/      Full test with a real print system
    docs/           Guides

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems privately, as described in [SECURITY.md](SECURITY.md).
Versions follow [Semantic Versioning](https://semver.org); changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Licence

[Apache License 2.0](LICENSE). You may use, change and share it, including commercially, if you keep the licence and notices.
