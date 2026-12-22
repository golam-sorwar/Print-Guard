# Print Guard

ERP sign-in, history and document storage for company printers, on Windows and macOS.

    Staff computer  ──►  Print Guard server (holds the job)  ──►  controlled printer
          ▲                        │
          └──── sign-in popup ◄────┴──► ERP checks email and password

- **Sign-in:** a document prints only after a valid ERP email and password. Staff can sign out at once or stay signed in for a
  short time to print more.
- **History:** who printed what, when, how many pages, from which computer, location and IP, on which printer.
- **Stored copies:** an encrypted copy of every printed document, opened only by administrators, who must give a reason.
- **Audit log:** everything administrators do.
- **Only the printers you choose:** personal and other printers keep working as before.

The server decides, not the popup. Closing or removing the app only means nothing prints.

> **Status: 0.1, early version.** Tested end to end on Ubuntu 24.04 with a real print system and stand-in printers and ERP.
> Not yet proven on Windows, macOS or physical printers. Pilot it on one computer first.

## Get the apps

| For | Where |
|---|---|
| Staff | `https://YOUR-SERVER:8443/install` (Windows and Mac download buttons) |
| IT | The **Releases** page of this repository: installers, server package and checksums |

## Guides

| Guide | For |
|---|---|
| [Install the server and printers](docs/install-server.md) | IT, once |
| [Set up computers](docs/install-computers.md) | IT, per computer |
| [Connect the ERP](docs/erp.md) | IT or the ERP developer |
| [Running it: checks, backups, incidents](docs/operations.md) | IT |
| [Privacy and access](docs/privacy.md) | Management, data protection |
| [How it is built](docs/architecture.md) | Developers |
| [Develop, test and release](docs/development.md) | Developers |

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

No licence has been chosen yet, so all rights are reserved for now.
