#!/bin/bash
# Install or update the Print Guard server on Ubuntu 24.04:
#   sudo ./install.sh SERVER_IP VERIFY_LINK
set -euo pipefail
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
conf=/etc/printguard
[ -f $conf/config.toml ] || [ $# = 2 ] || { sed -n '2,3p' "$0"; exit 1; }
[ -f $conf/config.toml ] || [[ $2 = https://* ]] || { echo "The verify link must start with https://"; exit 1; }

DEBIAN_FRONTEND=noninteractive apt-get install -y cups cups-client cups-filters openssl python3-cups \
  python3-fastapi python3-uvicorn python3-httpx python3-pypdf python3-cryptography python3-pil ghostscript

id printguard &>/dev/null || useradd --system --home /var/lib/printguard --shell /usr/sbin/nologin printguard
usermod -aG lp,lpadmin printguard          # read spooled documents, release and cancel jobs
install -d -m 750 -o root -g printguard $conf
install -d -m 700 -o printguard -g printguard /var/lib/printguard
install -d /opt/printguard && rm -rf /opt/printguard/printguard && cp -r printguard /opt/printguard/
install -m 700 -o root -g root cups/printguard /usr/lib/cups/backend/printguard
install -m 755 printguard-command.sh /usr/local/sbin/printguard
# Installers offered to staff at https://SERVER:8443/install (included in release downloads).
install -d /opt/printguard/apps
if compgen -G "apps/*" >/dev/null; then rm -f /opt/printguard/apps/*; cp apps/* /opt/printguard/apps/; fi

if [ ! -f $conf/config.toml ]; then
  ip=$1 erp=$2
  openssl req -x509 -newkey rsa:3072 -nodes -days 3650 -subj "/CN=Print Guard" \
    -addext "subjectAltName=IP:$ip,DNS:$(hostname)" -keyout $conf/key.pem -out $conf/cert.pem 2>/dev/null
  ERP="$erp" IP="$ip" KEY="$(openssl rand -hex 24)" /usr/bin/python3 - > $conf/config.toml <<'PY'
import json, os
s = open("config.example.toml").read()
for old, new in (("https://192.168.1.10:8443", f"https://{os.environ['IP']}:8443"), ("CHANGE-ME", os.environ["KEY"]),
                 ("https://erp.example.com/api/verify", os.environ["ERP"])):
    s = s.replace(json.dumps(old), json.dumps(new))
print(s, end="")
PY
  chown root:printguard $conf/*; chmod 640 $conf/*
fi
if [ ! -f $conf/archive.key ]; then
  (umask 077; openssl rand -hex 32 > $conf/archive.key)
  chown root:printguard $conf/archive.key; chmod 640 $conf/archive.key
  echo "IMPORTANT: copy $conf/archive.key to a safe place away from this server."
  echo "           Stored documents can't be opened without it, and backups do not include it."
fi
if [ ! -f /var/lib/printguard/printguard.db ]; then /usr/local/sbin/printguard reset-admin-password; fi
grep -q '^\[archive\]' $conf/config.toml || echo "Add an [archive] section with viewers to config.toml: see config.example.toml"

# CUPS: accept jobs from the local network, keep no copies of documents after printing.
cupsctl --share-printers --no-remote-admin WebInterface=No PreserveJobFiles=No
if [ -d /run/systemd/system ]; then
  cp printguard.service /etc/systemd/system/
  systemctl daemon-reload && systemctl enable --quiet printguard && systemctl restart printguard
fi
echo "Installed. Open https://SERVER:8443, sign in as admin, and test the verify link under Settings."
