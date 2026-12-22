#!/bin/bash
# Add or change a controlled printer. Run once for each printer; there is no limit.
#   sudo ./add-printer.sh NAME ADDRESS GROUP [DRIVER]
#   sudo ./add-printer.sh Teachers_1 ipp://192.168.1.51/ipp/print "Teachers"
#   sudo ./add-printer.sh Academic   ipp://192.168.1.53/ipp/print "Academic staff"
#   sudo ./add-printer.sh Old_Laser  socket://192.168.1.54:9100   "Teachers" drv:///sample.drv/laserjet.ppd
set -euo pipefail
[ $# -ge 3 ] || { sed -n '2,6p' "$0"; exit 1; }
name=$1 uri=$2 group=$3 driver=${4:-everywhere}
[[ $name =~ ^[A-Za-z0-9_-]+$ ]] || { echo "Use only letters, numbers, _ and - in the name."; exit 1; }
[[ $uri =~ ^(ipp|ipps|socket|lpd|usb|http|https): ]] || { echo "Unknown printer address: $uri"; exit 1; }
# Driverless setup has to ask the real printer what it supports, so the queue is created
# with the real address but kept disabled and closed to jobs until the gate is in front.
lpadmin -p "$name" -v "$uri" -m "$driver"
cupsreject "$name"; cupsdisable "$name"
lpadmin -p "$name" -v "printguard:$uri" -L "$group" -o job-hold-until-default=indefinite \
        -o printer-is-shared=true -o printer-error-policy=retry-job
cupsenable "$name"; cupsaccept "$name"
echo "Added $name. Staff computers use: http://$(hostname -I | awk '{print $1}'):631/printers/$name"
