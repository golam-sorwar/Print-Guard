# Connect the ERP

For every sign-in, Print Guard sends the email and password to the ERP's verify link over HTTPS and reads the
reply. It never stores or logs the password.

This works without changes:

    POST https://erp.example.com/api/verify     {"email": "...", "password": "..."}

    correct:  200 {"success": true, "user": {"name": "Mary Byrne"}}
    wrong:    401 or 422, or 200 {"success": false}

## Match your ERP's reply

On the **Settings** page, use **Test before saving** once with a correct and once with a wrong password. It shows the
reply with every value hidden, so the result is safe to share. `sudo printguard check-erp` does the same on the server.

<img src="images/settings.png" width="620" alt="Settings page with the verify link, its fields and a successful test">

Then fill in:

| If a correct sign-in... | Fill in |
|---|---|
| has a field that is true | Field `success`, value `true` |
| has a status word | Field `status`, value `ok` |
| returns a token, and a wrong one does not | Field `data.token`, value empty |
| differs only by HTTP status | Tick the HTTP status code box |

A correct password must be accepted **and a wrong one refused** before you save. Changes work at once. Saving asks for your
password and is written to the audit log, because staff passwords are sent to this address.

If the ERP needs an API key, add it under `[erp.headers]` in `/etc/printguard/config.toml` and restart. It is sent only to
the server named in that file, so if the link moves to another server, change `url` there too.

## A dedicated verify link is safer than the login link

If you can change the ERP, add an address used only by Print Guard, such as `/api/verify`, that:

- answers only correct or wrong, plus the person's name, and creates no login session or token
- refuses people who have left or been disabled
- needs an API key in a header, so nobody else can use it to guess passwords
- limits repeated wrong attempts and uses HTTPS only
