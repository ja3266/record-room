#!/bin/sh
set -eu
if [ "$(id -u)" != 0 ]; then exec sudo /bin/sh "$0" "$@"; fi
cd "$(dirname "$0")"
mode=
check=no
runtime=native
if [ -f /etc/containers/systemd/record-room.container ]; then runtime=quadlet; fi
for arg in "$@"; do
  case "$arg" in
    --switch-account|--csv) mode=$arg ;;
    --native) runtime=native ;;
    --quadlet) runtime=quadlet ;;
    --check) check=yes ;;
    *) echo 'Usage: sudo ./install.sh [--quadlet | --native] [--switch-account | --csv] [--check]' >&2; exit 2 ;;
  esac
done
[ -d /run/systemd/system ] || { echo 'Run this installer on the Pi with systemd.' >&2; exit 1; }
exec 9>/run/record-room-install.lock
flock -n 9 || { echo 'An installation is already in progress.' >&2; exit 1; }
if [ "$check" = yes ] && { [ "$runtime" != quadlet ] || [ -n "$mode" ]; }; then
  echo 'Use --check only with --quadlet and without account changes.' >&2
  exit 2
fi
export DEBIAN_FRONTEND=noninteractive
packages="python3 ca-certificates curl"
if [ "$runtime" = quadlet ]; then
  if [ ! -f /sys/fs/cgroup/cgroup.controllers ]; then
    echo 'Quadlet requires cgroup v2. No services changed.' >&2
    exit 1
  fi
  packages="$packages podman netavark aardvark-dns"
else
  packages="$packages python3-waitress"
fi
for pkg in $packages; do
  if [ "$(dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null || true)" != 'install ok installed' ]; then
    apt-get update
    apt-get install -y --no-install-recommends $packages
    break
  fi
done
id record-room >/dev/null 2>&1 || useradd --system --user-group --no-create-home --shell /usr/sbin/nologin record-room
if [ "$check" = yes ]; then
  exec /usr/bin/python3 infra/pi_runtime.py check
fi
install -d /opt/record-room/site
install -d -o record-room -g record-room /var/lib/record-room
config=/etc/record-room.conf
catalog=/var/lib/record-room/collection.json
if [ -e "$config" ]; then
  chown root:root "$config"
  chmod 600 "$config"
fi
/usr/bin/python3 infra/pi_runtime.py "$runtime"
base=http://127.0.0.1:8080
if [ "$mode" = --csv ]; then
  systemctl disable --now record-room-sync.timer
  systemctl stop record-room-sync.service
  echo 'CSV mode. Import the collection as described in README.md.'
  exit 0
fi
if [ "$mode" = --switch-account ] || [ ! -s "$catalog" ]; then
  if [ "$mode" != --switch-account ] && grep -qs '^DISCOGS_TOKEN=.' "$config"; then
    echo 'Restoring catalog with the saved account…'
    systemctl enable --now record-room-sync.timer
    systemctl restart --no-block record-room-sync.service
  else
    /usr/bin/python3 /opt/record-room/connect.py --pi
  fi
elif systemctl is-enabled --quiet record-room-sync.timer && grep -qs '^DISCOGS_TOKEN=.' "$config"; then
  systemctl start record-room-sync.timer
  echo 'Existing Discogs account and catalog preserved.'
else
  echo 'Keeping the existing manually managed catalog. Use --switch-account to enable Discogs.'
fi
tries=0
until [ -s "$catalog" ]; do
  tries=$((tries+1))
  [ "$tries" -lt 120 ] || { echo 'Sync timed out. Check sudo journalctl -u record-room-sync.service' >&2; exit 1; }
  sleep 1
done
curl --noproxy '*' -fsS --max-time 8 "$base/collection.json" | /usr/bin/python3 -c '
import json,sys
items = json.load(sys.stdin)["records"]
if not items:
    sys.exit("Empty catalog.")
print(f"Web service ready with {len(items)} records.")
'
echo "Open http://$(hostname -s).local:8080/"
