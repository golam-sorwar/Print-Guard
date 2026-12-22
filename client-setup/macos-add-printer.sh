#!/bin/bash
# Run on each Mac:  sudo ./macos-add-printer.sh SERVER_IP PRINTER_NAME PRINTER_IP
# Adds the controlled printer and removes old direct connections to that printer's IP.
# Every other printer, including personal ones, is left exactly as it is.
set -euo pipefail
[ $# = 3 ] || { sed -n '2p' "$0"; exit 1; }
server=$1 name=$2 ip=$3
lpadmin -p "$name" -E -v "ipp://$server:631/printers/$name" -m everywhere
echo "Added $name"
LC_ALL=C lpstat -v | while IFS= read -r line; do
  [[ $line =~ ^device\ for\ ([^:]+):\ (.*)$ ]] || continue
  queue=${BASH_REMATCH[1]} uri=${BASH_REMATCH[2]}
  if [[ $uri =~ ://([^/@]*@)?${ip//./\\.}([:/?]|$) ]]; then
    echo "Removing old direct connection: $queue"
    lpadmin -x "$queue"
  fi
done
