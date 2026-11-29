"""Diagnostics download for Sigenergy Cloud Control.

Settings > Devices & Services > Sigenergy Cloud Control > the entry's menu
> Download diagnostics. It gives a JSON file with the entry's settings, the
login state and what the last poll read, to attach to a bug report.

Anything that identifies the account, the station or a device (email,
password, refresh token, station ID, serial numbers, the notify action,
which often has a person's name in it) is replaced with **REDACTED**.
Access and refresh tokens are never included, only whether they exist.
"""

from datetime import datetime, timezone
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import (
    DOMAIN,
    CONF_AUTH_HEADER,
    CONF_CHARGER_SN,
    CONF_REFRESH_TOKEN,
    CONF_SPIKE_NOTIFY_ACTION,
    CONF_STATION_ID,
    CONF_USER_DEVICE_ID,
)

# Matched at any depth, so the same names inside cloud payloads (such as
# the AC charger's charging mode settings) are caught too.
TO_REDACT = {
    CONF_USERNAME,
    CONF_PASSWORD,
    CONF_REFRESH_TOKEN,
    CONF_STATION_ID,
    CONF_CHARGER_SN,
    CONF_USER_DEVICE_ID,
    CONF_AUTH_HEADER,
    CONF_SPIKE_NOTIFY_ACTION,
    # Names the Sigen cloud uses in its own payloads.
    "stationId",
    "snCode",
    "sn",
    "serialNumber",
    "deviceSn",
    "email",
    "token",
    "access_token",
}


def _when(epoch: float | None) -> str | None:
    """An epoch time as a readable UTC time, or None if not set."""
    if not epoch:
        return None
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat()


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return scrubbed diagnostics for one entry."""
    integration = await async_get_integration(hass, DOMAIN)
    result: dict[str, Any] = {
        "integration_version": integration.version,
        "entry": {
            "title": entry.title,
            "state": entry.state.value,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
            # Whether a credential is stored, never the value itself.
            "has_password": bool(entry.data.get(CONF_PASSWORD)),
            "has_refresh_token_at_setup": bool(entry.data.get(CONF_REFRESH_TOKEN)),
        },
    }

    # Only present while the entry is loaded. It may not be, for example
    # while it's waiting for the user to sign in again.
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if coordinator is None:
        result["coordinator"] = None
        return result

    client = coordinator.client
    interval = coordinator.update_interval
    result["coordinator"] = {
        "last_update_success": coordinator.last_update_success,
        "update_interval_seconds": interval.total_seconds() if interval else None,
        "owns_station_profile": coordinator.owns_station_profile,
        "price_spike_running": coordinator.price_spike is not None,
        "off_grid_control": coordinator.off_grid_control,
        "data": async_redact_data(dict(coordinator.data or {}), TO_REDACT),
    }
    result["login"] = {
        "available": client.available,
        "auth_failed": client.auth_failed,
        "has_access_token": client.token_expiry > 0,
        "access_token_valid_until": _when(client.token_expiry),
        "has_refresh_token": bool(client.refresh_token),
    }
    result["station"] = {
        "energy_profile_options": len(client.profile_options),
        "energy_profile_list_fetched_at": _when(client.profile_options_fetched_at),
        "manual_control_enabled": client.manual_enabled,
        "manual_control_mode": client.manual_mode,
        "manual_control_ends": _when(client.manual_end_time),
        "grid_status": client.grid_status,
        "grid_control_supported": client.grid_control_supported,
    }
    return result
