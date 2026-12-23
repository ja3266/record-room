#!/bin/sh
set -eu
cd "$(dirname "$0")"
case "${1:-}" in
  ''|--switch-account|--csv) ;;
  *) echo 'Usage: sudo ./install.sh [--switch-account | --csv]' >&2; exit 2 ;;
esac
[ "$#" -le 1 ] || exit 2
if [ "$(id -u)" != 0 ]; then exec sudo /bin/sh ./install.sh "$@"; fi
[ -d /run/systemd/system ] || { echo 'Run this installer on the Pi with systemd.' >&2; exit 1; }
exec 9>/run/record-room-install.lock
flock -n 9 || { echo 'An installation is already in progress.' >&2; exit 1; }
export DEBIAN_FRONTEND=noninteractive
if ! /usr/bin/python3 -c 'import waitress' 2>/dev/null || ! command -v curl >/dev/null || [ ! -s /etc/ssl/certs/ca-certificates.crt ]; then
  apt-get update
  apt-get install -y --no-install-recommends python3-waitress ca-certificates curl
fi
id record-room >/dev/null 2>&1 || useradd --system --user-group --no-create-home --shell /usr/sbin/nologin record-room
install -d /opt/record-room/site
install -m644 server.py sync.py connect.py import_csv.py /opt/record-room/
install -m644 site/index.html site/app.js site/style.css /opt/record-room/site/
install -d -o record-room -g record-room /var/lib/record-room
config=/etc/record-room.conf
catalog=/var/lib/record-room/collection.json
if [ -e "$config" ]; then
  chown root:root "$config"
  chmod 600 "$config"
fi
install -m644 record-room.service record-room-sync.service record-room-sync.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable record-room.service
systemctl restart record-room.service
base=http://127.0.0.1:8080
tries=0
until curl --noproxy '*' -fs --max-time 3 "$base/" >/dev/null; do
  tries=$((tries+1))
  [ "$tries" -lt 15 ] || { echo 'Web startup failed. Check sudo journalctl -u record-room.service' >&2; exit 1; }
  sleep 1
done
systemctl is-active --quiet record-room.service
for asset in app.js style.css; do
  curl --noproxy '*' -fsS --max-time 5 "$base/$asset" >/dev/null
done

mode=${1:-}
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
