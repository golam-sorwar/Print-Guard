## Download

| For | File |
|---|---|
| Windows 10 and 11 | [PrintGuard-Windows.exe](https://github.com/golam-sorwar/Print-Guard/releases/download/TAG/PrintGuard-Windows.exe) |
| macOS (Apple and Intel) | [PrintGuard-macOS.pkg](https://github.com/golam-sorwar/Print-Guard/releases/download/TAG/PrintGuard-macOS.pkg) |
| Server, Ubuntu 24.04 (includes both apps) | [print-guard-server.tar.gz](https://github.com/golam-sorwar/Print-Guard/releases/download/TAG/print-guard-server.tar.gz) |
| Checksums, to check a download | [SHA256SUMS.txt](https://github.com/golam-sorwar/Print-Guard/releases/download/TAG/SHA256SUMS.txt) |

## Install

You need an always-on Ubuntu 24.04 server on the same network as the printers, and an ERP that can check an email and password over a web link.

1. [Set up the server and printers](https://github.com/golam-sorwar/Print-Guard/blob/TAG/docs/install-server.md). The apps do nothing without it.
2. [Connect your ERP](https://github.com/golam-sorwar/Print-Guard/blob/TAG/docs/erp.md).
3. [Set up the computers](https://github.com/golam-sorwar/Print-Guard/blob/TAG/docs/install-computers.md).

**Updating a server:** unpack the new version and run `sudo ./install.sh` in `print-guard-server/server`. Settings and history are kept.

## Check a download

Compare the result with the matching line in `SHA256SUMS.txt`. Capital or small letters make no difference.

| On | Command |
|---|---|
| Windows (PowerShell) | `Get-FileHash PrintGuard-Windows.exe` |
| macOS | `shasum -a 256 PrintGuard-macOS.pkg` |
| Ubuntu | `sha256sum print-guard-server.tar.gz` |

[Full changelog](https://github.com/golam-sorwar/Print-Guard/blob/TAG/CHANGELOG.md) · [All guides](https://github.com/golam-sorwar/Print-Guard/blob/TAG/docs/README.md) · [Report a problem](https://github.com/golam-sorwar/Print-Guard/issues) · [Report a security problem privately](https://github.com/golam-sorwar/Print-Guard/blob/TAG/SECURITY.md)
