# Rouh's Spotify speaker

`install.sh` turns a Linux machine at home into a Spotify Connect speaker called "Rouh", so the owner's Spotify app, and Rouh's Music page and `music` tool (`rouh/spotify.py`), can play music through the speakers it is plugged into.
It is librespot, the open-source Spotify Connect receiver (Premium only), taken out of raspotify's package without installing it, and run as a user service.

The first one runs on the Raspberry Pi behind the projector (`ssh projector-pi`, task 200), its sound going to the projector over HDMI.

## Install, or install again

```bash
scp deploy/spotify-receiver/install.sh projector-pi:/tmp/ && ssh projector-pi bash /tmp/install.sh Rouh
```

No root is needed. The user must have lingering on (`loginctl enable-linger`), so the service starts at boot without a login; the projector's Pi has it.
The settings are in `~/.local/share/rouh-spotify/conf`: `NAME`, `SINK` (the PipeWire output; the HDMI one by default) and `BITRATE`. Change one and `systemctl --user restart rouh-spotify`.

## Signing it in

Spotify Connect's zero-config login: the first time somebody at home picks "Rouh" in the Spotify app (the speaker icon), the app hands the speaker a sign-in of its own, and librespot keeps it in `~/.local/share/rouh-spotify/cache`.
From then on it signs in by itself at every start, and Rouh finds it in the account's device list. No password is typed or kept.

## Looking at it

```bash
ssh projector-pi 'systemctl --user status rouh-spotify; journalctl --user -u rouh-spotify -n 30'
```

To take it away: `systemctl --user disable --now rouh-spotify` and remove `~/.local/share/rouh-spotify` and `~/.config/systemd/user/rouh-spotify.service`.
