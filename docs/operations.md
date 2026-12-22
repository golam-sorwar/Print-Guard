# Running Print Guard

Web page: `https://YOUR-SERVER:8443`. Only administrators can sign in.

| Who | Can |
|---|---|
| Built-in `admin` | Everything. Works even when the ERP is down |
| ERP emails in `[server] admins` | See history and logs, manage computers, change settings |
| Those also in `[archive] viewers` | Also open stored documents and keep them for an investigation |

Only `admin` exists at first. The audit log can only say "admin" did something, not who, so if several people manage the
system, add their ERP emails to `config.toml` and keep the `admin` password for emergencies. Restart after a change; that
also signs everyone out.

## Staying signed in

After signing in to print, staff can choose **Print and stay signed in**. Later documents from that computer then print in
their name without asking. It ends when they choose Sign out in the tray, lock the screen or put the computer to sleep, after
15 minutes without printing (change it under **Settings**, 0 switches it off), and after 8 hours at most. The history shows
whether a password was entered for each document. A person removed from the ERP can still print until their session ends.

## If something happens

1. Find the print on the **History** page by person, document, printer, computer, IP or date.
2. Click the document name.

   <img src="images/record.png" width="520" alt="One print record with person, printer, computer, a reason field and buttons to keep or open the document">

   Enter a reason and choose **Keep for investigation**, so the record and the
   copy are not deleted when their time is up.
3. Open the document if needed. The reason is saved in the audit log.
4. Export the matching history with **Export CSV**.
5. Run `sudo printguard verify-audit` and `sudo printguard verify-documents`, and keep the output. They show whether
   the audit log or a stored copy has been changed.
6. When the case is closed, choose **Stop keeping**.

"Printed" means the printer accepted the document. The server can't see a paper jam after that, or who collected
the paper. The person shown is the one whose ERP sign-in was used. If the record says they had
stayed signed in, someone else could have used the computer.

## Regular jobs

**Every day, automatic:** back up. Add to root's crontab (`sudo crontab -e`), with a folder on another machine:

    15 2 * * *  /usr/local/sbin/printguard backup /mnt/backup/printguard

Each backup is complete, so delete old ones to suit your space. Backups contain the server's certificate key and setup
key: keep the folder private. They do not contain `archive.key`.

**All the time, automatic:** point your monitoring at `https://YOUR-SERVER:8443/healthz`. It answers 200 when all is well
and 503 when the print system is down or the disk is nearly full.

**Every month:** install Ubuntu updates, look at **Failed sign-ins**, run both `verify` commands, and test that a backup
restores.

## Restore

On a new server, run `install.sh` as in the first install, then:

    sudo systemctl stop printguard
    sudo tar -xzf printguard-DATE.tar.gz -C /var/lib/printguard printguard.db archive
    sudo tar -xzf printguard-DATE.tar.gz -C /etc/printguard config.toml cert.pem key.pem
    sudo cp SAVED-COPY-OF/archive.key /etc/printguard/archive.key
    sudo rm -f /var/lib/printguard/printguard.db-wal /var/lib/printguard/printguard.db-shm
    sudo chown -R printguard:printguard /var/lib/printguard
    sudo chown root:printguard /etc/printguard/* && sudo chmod 640 /etc/printguard/*
    sudo systemctl start printguard
    sudo printguard verify-documents

Add the printers again with `add-printer.sh`. Use the old server's IP, or the computers will not find it.

## Problems

| What you see | What to do |
|---|---|
| No popup | Is the app running in the tray? Does **Computers and printers** show the computer as running, with the right IP? |
| "The app was not running on ..." in history | Start or reinstall the app on that computer |
| "ERP system can't be reached" | Test the verify link under **Settings** |
| Forgot the admin password | `sudo printguard reset-admin-password` |
| "Can't store the required copy" | The disk is nearly full, or the archive folder is not writable |
| Stays "Waiting for printer" | Printer off, or blocking the server. Check `lpstat -p` on the server |
| Page count shows "–" | The document format could not be read. The print itself is fine |
| Anything else | `journalctl -u printguard -n 100` and `/var/log/cups/error_log` |

Computers that share one address (NAT, some VPNs) can't be told apart, so their jobs are not released.
