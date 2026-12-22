# How it is built

## One print, step by step

1. The computer sends the job to a shared CUPS queue on the server. Queues hold every job by default.
2. `spooler.py` checks CUPS every second, writes a `pending` row, and finds the computer by IP address.
3. The app on that computer asks `/api/agent/jobs` every 1.5 seconds and shows the popup.
4. On sign-in, `context.check_login` asks the ERP. Someone who stayed signed in has a short-lived token instead. If it agrees, `archive.store` saves an encrypted copy, the row becomes
   `approved`, and the job is released, in that order.
5. CUPS passes the job to the gate, `server/cups/printguard`. The gate moves the row from `approved` to `printing` and
   sends the data to the printer. **If the row is not `approved`, it puts the job back on hold.**

The gate is the enforcement point. Holding jobs and showing popups are conveniences: a mistake there can stop a print but
can't let one through. An approval works once, so a restarted job needs a new sign-in.

    pending ─► approved ─► printing ─► printed
       ├─► denied      └──────┴─► failed, cancelled
       ├─► expired
       └─► cancelled

## Server code (`server/printguard/`)

| File | Job |
|---|---|
| `__main__.py` | Commands: `serve`, `check-erp`, `reset-admin-password`, `verify-audit`, `verify-documents` |
| `config.py` | Settings, refused if unsafe |
| `db.py` | SQLite tables and upgrades |
| `spooler.py` | Everything that talks to CUPS, plus expiry and clean-up |
| `erp.py` | The ERP login check |
| `archive.py` | Encrypted document copies |
| `raster.py`, `pages.py` | Reading page images, counting pages |
| `audit.py` | The audit log |
| `settings.py` | Settings changed on the web page, and the built-in admin |
| `context.py` | Shared parts, roles, web and print sessions |
| `api/` | Web addresses: `agent` (app), `history`, `system`, `public` |
| `web/` | Web pages, plain HTML, CSS and JavaScript |

## Desktop app (`desktop-app/src/`)

`main.js` runs in the tray, polls and opens windows. `client.js` makes the HTTPS calls and trusts only the certificate in
the setup file. The windows have no access to the computer except the few functions in `preload.js`.

## Choices worth knowing

- **Server queue instead of intercepting prints on each computer.** One place to enforce, the same on Windows and Mac, and
  it can't be removed by a local administrator.
- **Fail closed.** ERP, disk, database or gate problems mean no print.
- **CUPS hides job details** from callers that have not authenticated, without an error. See `spooler.connect`.
- **SQLite** is enough for one office. For several sites, run one server per site.
