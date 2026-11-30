#!/bin/bash
# Rouh's Spotify speaker: makes a Linux machine at home (the projector's Raspberry Pi first) show up as a
# Spotify Connect device called "Rouh", so the owner's Spotify, and Rouh through Spotify's Web API
# (`rouh/spotify.py`), can play to the speakers it is plugged into.
#
# Runs as the machine's ordinary user, with no root: it takes librespot (the open-source Spotify Connect
# receiver, which needs Premium) out of raspotify's arm64 package without installing the package, and runs
# it as a user service that starts at boot (linger) and restarts by itself.
#
# Sign-in is Spotify Connect's own zero-config login: nothing is typed here and no password is kept.
# The first time somebody on the same home network picks "Rouh" in their Spotify app, the app hands the
# speaker a sign-in of its own, which librespot keeps in its cache, so from then on it is signed in at every
# start and Rouh can find it in the account's device list.
#
#   ./install.sh [NAME] [SINK]   NAME defaults to Rouh; SINK to the HDMI output when there is one
set -eu
NAME=${1:-Rouh}
HOME_DIR=$HOME/.local/share/rouh-spotify
UNIT_DIR=$HOME/.config/systemd/user
mkdir -p "$HOME_DIR/cache" "$UNIT_DIR"
cd "$HOME_DIR"

arch=$(dpkg --print-architecture 2>/dev/null || echo arm64)
if [ ! -x bin/librespot ]; then
  curl -fsSL -o raspotify.deb "https://dtcooper.github.io/raspotify/raspotify-latest_${arch}.deb"
  rm -rf deb && dpkg-deb -x raspotify.deb deb
  mkdir -p bin && cp deb/usr/bin/librespot bin/librespot
fi
bin/librespot --version

SINK=${2:-}
if [ -z "$SINK" ] && command -v pw-cli >/dev/null; then
  SINK=$(pw-cli ls Node 2>/dev/null | grep -o 'node.name = "alsa_output[^"]*hdmi[^"]*"' | head -1 | cut -d'"' -f2 || true)
fi
cat > "$HOME_DIR/conf" <<CONF
# Read by rouh-spotify.service. Change and: systemctl --user restart rouh-spotify
NAME=$NAME
SINK=$SINK
BITRATE=320
CONF

cat > "$UNIT_DIR/rouh-spotify.service" <<'UNIT'
[Unit]
Description=Rouh's Spotify speaker (librespot, Spotify Connect)
After=pipewire-pulse.service network-online.target
Wants=pipewire-pulse.service

[Service]
EnvironmentFile=%h/.local/share/rouh-spotify/conf
ExecStart=/bin/sh -c 'exec %h/.local/share/rouh-spotify/bin/librespot --name "$NAME" --device-type speaker --backend pulseaudio $${SINK:+--device "$SINK"} --bitrate "$BITRATE" --cache %h/.local/share/rouh-spotify/cache --cache-size-limit 1G --initial-volume 50 --enable-volume-normalisation'
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
UNIT

systemctl --user daemon-reload
systemctl --user enable --now rouh-spotify.service
systemctl --user restart rouh-spotify.service
sleep 3
systemctl --user --no-pager status rouh-spotify.service | head -12
