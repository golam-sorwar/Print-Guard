# Privacy and access

Print Guard records personal data about staff, and stored documents may contain personal data about students and
others, including exam results or medical notes. This page lists what it does and what the organisation must decide.
It is not legal advice.

## What is kept

| Data | Kept for | Who can see it |
|---|---|---|
| Copy of each printed document, encrypted | 90 days (`keep_days`), or until an investigation ends | The built-in admin and named administrators, with a logged reason |
| Print history | Forever until you set `retention_days` | Administrators |
| Sign-ins, including refused ones | Same as history | Administrators see refused ones |
| Audit log | Always | Administrators |

Not kept: passwords, documents that were not printed, and anything sent to personal or other printers.

## Before you switch it on

- Decide the purpose and legal basis, and record them. Storing everything staff print is significant monitoring, so
  under GDPR a data protection impact assessment is likely to be needed. Ask your data protection officer.
- Tell staff in writing. The popup also tells them each time (`notice` in config.toml).
- Name the people who may open stored documents. Give them their own accounts rather than sharing `admin`.
- Set `keep_days` as short as you can justify, and set `retention_days` for the history.
- Decide who answers when someone asks for the data held about them. Search the history by their email.

## How it is protected

- Copies are encrypted with AES-256. The key is outside the data folder and not in backups. Someone with full control
  of the running server can still read everything, so limit who has that.
- Each copy has a fingerprint taken when it was stored, so any later change is detected.
- Audit entries can't be edited through the system, and direct changes to past entries are detected. Removing the newest
  entries is not detected, so keep daily backups on a machine that the server's administrators don't control.
- Passwords are encrypted on the way to the server and the ERP. **Documents travel inside your network unencrypted**, as
  with normal network printing.
