#!/bin/bash
# Prepare a DISPOSABLE Ubuntu 24.04 machine for tests/e2e/run.js. Replaces any Print Guard setup on it.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
[ "${1:-}" = --disposable ] || { echo "This wipes Print Guard's settings and data. Add --disposable to confirm."; exit 1; }
cd "$(dirname "$0")/../../server"
systemctl stop printguard 2>/dev/null || true
rm -rf /etc/printguard /var/lib/printguard
./install.sh "$(hostname -I | awk '{print $1}')" https://127.0.0.1:9900/login
systemctl stop printguard 2>/dev/null || true          # the test starts its own copy
sed -i 's/^allow_http = false/allow_http = true/; s#^url = "https:#url = "http:#; s/^approval_timeout_seconds = .*/approval_timeout_seconds = 25/' /etc/printguard/config.toml
