#!/bin/bash
# Print Guard maintenance:  sudo printguard reset-admin-password | check-erp | verify-audit | verify-documents | backup FOLDER
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
if [ "${1:-}" != backup ]; then
  cd /opt/printguard
  exec runuser -u printguard -- "${PYTHON:-/usr/bin/python3}" -m printguard "$@"
fi

dest=${2:?Usage: sudo printguard backup FOLDER}
data=/var/lib/printguard
stamp=$(date +%Y%m%d-%H%M%S)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
umask 077
mkdir -p "$dest"
"${PYTHON:-/usr/bin/python3}" - "$data/printguard.db" "$work/printguard.db" <<'PY'
import sqlite3, sys
source, copy = sqlite3.connect(sys.argv[1]), sqlite3.connect(sys.argv[2])
source.backup(copy)            # safe while the server is running
PY
mkdir -p "$data/archive"
# Stored documents are already encrypted. The key is left out on purpose: keep it elsewhere.
tar -czf "$dest/printguard-$stamp.tar.gz.part" -C "$work" printguard.db -C "$data" archive \
    -C /etc/printguard config.toml cert.pem key.pem
mv "$dest/printguard-$stamp.tar.gz.part" "$dest/printguard-$stamp.tar.gz"
echo "Saved $dest/printguard-$stamp.tar.gz (without archive.key, which you must keep separately)"
