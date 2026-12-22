#!/bin/sh
set -eu
cd "$(dirname "$0")"
apt-get update
apt-get install -y --no-install-recommends python3-waitress ca-certificates curl
id record-room >/dev/null 2>&1 || useradd --system --user-group --no-create-home --shell /usr/sbin/nologin record-room
install -d /opt/record-room/site
install -m644 server.py sync.py connect.py import_csv.py /opt/record-room/
install -m644 site/index.html site/app.js site/style.css /opt/record-room/site/
install -d -o record-room -g record-room /var/lib/record-room
if [ -e /etc/record-room.conf ]; then
  chown root:root /etc/record-room.conf
  chmod 600 /etc/record-room.conf
fi
install -m644 record-room.service record-room-sync.service record-room-sync.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable record-room.service
systemctl restart record-room.service
sleep 2
systemctl is-active record-room.service
curl -fsS http://127.0.0.1:8080/ >/dev/null
echo 'Server ready at http://raspberrypi.local:8080/'
if grep -qs '^DISCOGS_TOKEN=.' /etc/record-room.conf; then
  echo 'Existing settings preserved. To switch accounts run sudo /usr/bin/python3 /opt/record-room/connect.py --pi'
else
  echo 'Connect Discogs with sudo /usr/bin/python3 /opt/record-room/connect.py --pi'
fi
