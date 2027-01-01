"""What an entry does to the paired devices.

:class:`DeviceEvents` is one part of :class:`one.view_events.EventHandlers`.
"""
from __future__ import annotations


class DeviceEvents:
    """The entries about the paired devices, on the same instance as the rest of ``Views``."""

    # -- devices ---------------------------------------------------------------

    def _on_device_paired(self, e, b) -> None:
        self.devices[b["device"]] = {
            "id": b["device"], "name": b.get("name") or b["device"],
            "surface": b.get("surface"), "token_hash": b.get("token_hash"),
            "paired_at": e["at"], "paired_by": e.get("by"), "revoked_at": None,
        }

    def _on_device_revoked(self, e, b) -> None:
        dev = self.devices.get(b.get("device") or "")
        if dev:
            dev["revoked_at"] = e["at"]
