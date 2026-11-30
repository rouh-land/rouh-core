"""Spotify: the organisation's Spotify developer app, and each person's own Spotify account (`rouh/spotify.py`).

Petar, 30 November 2026: "build whatever you think makes sense. I have premium", for a Music page and
voice control of his Spotify, playing on a Spotify Connect speaker at home.

The developer app is the organisation's: only its Client ID, which is not a secret, because Rouh signs in
with PKCE (the sign-in that needs no client secret). The Spotify account it signs in to and its tokens are
the one person's, sealed: every row names the organisation, and the connection names the person too
(`AGENTS.md`, "Whose data is it").
"""
from django.db import models


class SpotifyApp(models.Model):
    """One organisation's Spotify developer app: its Client ID, from developer.spotify.com."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    client_id = models.TextField(blank=True, default="")
    saved_by = models.TextField(blank=True, default="")
    saved_at = models.FloatField(default=0)

    class Meta:
        db_table = "spotify_apps"
        constraints = [models.UniqueConstraint(fields=["org_id"], name="spotify_apps_one")]


class SpotifyConnection(models.Model):
    """One person's Spotify account, signed in with PKCE, its tokens sealed."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    access_sealed = models.TextField(blank=True, default="")
    access_expires_at = models.FloatField(default=0)
    refresh_sealed = models.TextField(blank=True, default="")
    scopes = models.TextField(blank=True, default="")
    #: Who the account is, as Spotify says it: its display name, id and plan ("premium", "free").
    account_name = models.TextField(blank=True, default="")
    account_id = models.TextField(blank=True, default="")
    product = models.TextField(blank=True, default="")
    #: The name of the home speaker, the Spotify Connect receiver Rouh plays to when no other is named.
    home_speaker = models.TextField(blank=True, default="Rouh")
    #: The last device that played, so "play" with nothing active wakes the same one.
    last_device_id = models.TextField(blank=True, default="")
    connected_at = models.FloatField(default=0)
    refreshed_at = models.FloatField(default=0)
    reached_at = models.FloatField(default=0)
    #: Set when the sign-in can no longer be renewed: when, and why in a sentence. Connecting again clears it.
    lapsed_at = models.FloatField(default=0)
    lapsed_said = models.TextField(blank=True, default="")
    made_at = models.FloatField(default=0)
    updated_at = models.FloatField(default=0)

    class Meta:
        db_table = "spotify_connections"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id"], name="spotify_connections_one")]
