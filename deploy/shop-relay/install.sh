#!/bin/bash
# Put Rouh's checkout relay on this server, or bring it up to date: run as root from a copy of
# Rouh's repository (deploy/shop-relay/install.sh). Safe to run again. It never overwrites
# /etc/rouh-shop-relay/env or the signing key once they exist.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
id rouh-shop-relay >/dev/null 2>&1 || useradd --system --home /var/lib/rouh-shop-relay --shell /usr/sbin/nologin rouh-shop-relay
install -d -m 0755 /opt/rouh-shop-relay
install -m 0644 "$here/shop_relay.py" /opt/rouh-shop-relay/shop_relay.py
install -m 0644 "$repo/rouh/ucp.py" /opt/rouh-shop-relay/ucp.py
install -d -m 0750 -o rouh-shop-relay -g rouh-shop-relay /var/lib/rouh-shop-relay
install -d -m 0750 -o root -g rouh-shop-relay /etc/rouh-shop-relay
if [ ! -f /etc/rouh-shop-relay/env ]; then
  install -m 0640 -o root -g rouh-shop-relay "$here/shop-relay.env.example" /etc/rouh-shop-relay/env
  echo "Wrote /etc/rouh-shop-relay/env from the example: set the holder's details in it."
fi
if [ ! -f /etc/rouh-shop-relay/signing-key.pem ]; then
  python3 /opt/rouh-shop-relay/shop_relay.py new-key > /etc/rouh-shop-relay/signing-key.pem
  chown root:rouh-shop-relay /etc/rouh-shop-relay/signing-key.pem
  chmod 0640 /etc/rouh-shop-relay/signing-key.pem
fi
install -m 0644 "$here/rouh-shop-relay.service" /etc/systemd/system/rouh-shop-relay.service
systemctl daemon-reload
systemctl enable rouh-shop-relay >/dev/null
systemctl restart rouh-shop-relay
sleep 1
systemctl --no-pager --lines=3 status rouh-shop-relay | head -5
echo "Now put nginx-shop-relay.conf's location into the site's server block, nginx -t, and reload."
