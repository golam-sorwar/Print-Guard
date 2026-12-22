# Install the server and printers

You need an always-on Ubuntu 24.04 machine or VM with a fixed IP address, on the same network as the
computers and printers. Plan disk space: stored copies are often 1 to 20 MB each. At 200 documents a day
kept for 90 days, allow 100 GB or more and check real use after the first week.

## 1. Server

Download and unpack the latest version:

    wget https://github.com/golam-sorwar/Print-Guard/releases/latest/download/print-guard-server.tar.gz
    tar -xzf print-guard-server.tar.gz

To check the download, compare `sha256sum print-guard-server.tar.gz` with `SHA256SUMS.txt` on the
[release page](https://github.com/golam-sorwar/Print-Guard/releases/latest). Then run:

    cd print-guard-server/server
    sudo ./install.sh 192.168.1.10 https://erp.example.com/api/verify

The values are the server's IP and the ERP verify link. At the end it shows the password for the built-in `admin` user,
**once**. Lost it? Run `sudo printguard reset-admin-password`.
Run `sudo ./install.sh` again with no values to update. Settings and history are kept.

Then:

1. **Copy `/etc/printguard/archive.key` to a safe place away from the server**, such as the company
   password manager. Without it, stored documents can never be opened.
2. Open `https://192.168.1.10:8443`, sign in as `admin`, and change the password under **Settings**.
3. On the same page, test the verify link. See [Connect the ERP](erp.md).

If the server has a firewall, allow TCP 8443 (app and web page) and 631 (printing) from the office network
only. If computers are on a different subnet from the server, also run `sudo cupsctl --remote-any`.

## 2. Printers

Run once per printer. The group is for tracking and does not limit who can print.

    sudo ./add-printer.sh Teachers_1 ipp://192.168.1.51/ipp/print "Teachers"
    sudo ./add-printer.sh Teachers_2 ipp://192.168.1.52/ipp/print "Teachers"
    sudo ./add-printer.sh Academic   ipp://192.168.1.53/ipp/print "Academic staff"

Older printers without IPP need a driver: see the examples at the top of the script.

## 3. Lock every printer

**Without this step anyone can add a printer by its IP and skip the sign-in, the history and the stored copy.**

On each printer's own web page (open its IP in a browser):

- Allow only the server's IP. HP usually calls this *Access Control List* or *Firewall*, under *Networking*.
- Set an administrator password.
- Turn off Wi-Fi Direct, cloud printing and USB printing if the printer has them.

If the printer has no such setting, block it in the network switch or firewall. Test it: printing directly to the
printer's IP from a staff computer must fail.
