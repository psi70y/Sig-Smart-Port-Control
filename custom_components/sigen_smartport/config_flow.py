"""Config flow for Sigenergy Cloud Control (Smart Port load + AC Charger)."""

import logging
from collections.abc import Mapping
from typing import Any

# HA 2026.9 replaced voluptuous with probatio (same API).
# Fall back so older HA versions still load.
try:
    import probatio as vol
except ImportError:  # HA < 2026.9
    import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_NAME, CONF_USERNAME, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

# ConfigFlowResult arrived in HA 2024.4; older versions only have FlowResult.
try:
    from homeassistant.config_entries import ConfigFlowResult
except ImportError:  # HA < 2024.4
    from homeassistant.data_entry_flow import FlowResult as ConfigFlowResult

from .const import (
    DOMAIN,
    CONF_DEVICE_KIND,
    DEVICE_KIND_SMART_PORT,
    DEVICE_KIND_AC_CHARGER,
    DEVICE_KIND_STATION,
    CONF_STATION_ID,
    CONF_LOAD_PATH,
    CONF_CHARGER_SN,
    CONF_BASE_URL,
    CONF_REGION,
    CONF_AUTH_HEADER,
    CONF_USER_DEVICE_ID,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    CONF_PROFILE_REFRESH_DAYS,
    CONF_UPDATE_NOTIFY,
    CONF_SPIKE_ENABLED,
    CONF_SPIKE_NOTIFY_ACTION,
    CONF_SPIKE_PRICE_ENTITY,
    CONF_SPIKE_PRICE_UNIT,
    CONF_SPIKE_SOC_ENTITY,
    CONF_OFF_GRID_CONTROL,
    SPIKE_OPTION_KEYS,
    DEFAULT_BASE_URL,
    DEFAULT_AUTH_HEADER,
    DEFAULT_USER_DEVICE_ID,
    DEFAULT_LOAD_PATH,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_PROFILE_REFRESH_DAYS,
    DEFAULT_UPDATE_NOTIFY,
    DEFAULT_REGION,
    MIN_SCAN_INTERVAL,
    MIN_PROFILE_REFRESH_DAYS,
    REGION_BASE_URLS,
    REGION_CHOICES,
    CUSTOM_REGION,
)
from . import token_store
from .sigen_api import SigenSmartLoadClient, SigenAcChargerClient, SigenStationClient, encode_password

_LOGGER = logging.getLogger(__name__)

# --------------------------------------------------------------- Smart Port
# The password is the real mySigen password, typed in a masked field. It's
# encoded (encode_password) before anything is stored, so new entries store
# the same value as entries made before mySigen 4.1. A refresh token copied
# from a web login is the fallback, in case Sigen changes the login again.
# Station ID may be left blank: setup then looks it up after logging in.
# Which load (or charger) to add is asked after the login, on its own page,
# because that's when the station's loads and chargers can be listed.
_PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

STEP_SMART_PORT_SCHEMA = vol.Schema({
    vol.Required(CONF_USERNAME): str,
    vol.Optional(CONF_PASSWORD): _PASSWORD_SELECTOR,
    vol.Optional(CONF_REFRESH_TOKEN): str,
    vol.Optional(CONF_STATION_ID): str,
    vol.Optional(CONF_REGION, default=DEFAULT_REGION): vol.In(REGION_CHOICES),
    vol.Optional(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL):
        vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL)),
})

# Advanced/rarely-changed fields, kept out of the main form so the common
# path (one station, pick your region) stays a compact wizard. base_url
# here is only actually used when region is set to "Custom" above - for
# any known region it's overwritten with that region's real endpoint
# before the entry is saved (see _resolve_base_url).
STEP_SMART_PORT_ADVANCED_SCHEMA = vol.Schema({
    vol.Optional(CONF_BASE_URL, default=DEFAULT_BASE_URL): str,
    vol.Optional(CONF_AUTH_HEADER, default=DEFAULT_AUTH_HEADER): str,
    vol.Optional(CONF_USER_DEVICE_ID, default=DEFAULT_USER_DEVICE_ID): str,
    vol.Optional(CONF_PROFILE_REFRESH_DAYS, default=DEFAULT_PROFILE_REFRESH_DAYS):
        vol.All(vol.Coerce(int), vol.Range(min=MIN_PROFILE_REFRESH_DAYS)),
})

# ---------------------------------------------------------------- AC Charger
# Email/password may be left blank when a Smart Port entry for the same
# station already exists - its stored credentials are reused (see
# _credentials_from_existing_entry), so they don't have to be typed twice.
# A refresh token can't be shared that way: each entry needs its own.
STEP_AC_CHARGER_SCHEMA = vol.Schema({
    vol.Optional(CONF_USERNAME): str,
    vol.Optional(CONF_PASSWORD): _PASSWORD_SELECTOR,
    vol.Optional(CONF_REFRESH_TOKEN): str,
    vol.Optional(CONF_STATION_ID): str,
    vol.Optional(CONF_REGION, default=DEFAULT_REGION): vol.In(REGION_CHOICES),
    vol.Optional(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL):
        vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL)),
})

# profile_refresh_days is included because an AC charger entry can own its
# station's Energy Profile entities (e.g. a charger-only setup).
STEP_AC_CHARGER_ADVANCED_SCHEMA = vol.Schema({
    vol.Optional(CONF_BASE_URL, default=DEFAULT_BASE_URL): str,
    vol.Optional(CONF_AUTH_HEADER, default=DEFAULT_AUTH_HEADER): str,
    vol.Optional(CONF_USER_DEVICE_ID, default=DEFAULT_USER_DEVICE_ID): str,
    vol.Optional(CONF_PROFILE_REFRESH_DAYS, default=DEFAULT_PROFILE_REFRESH_DAYS):
        vol.All(vol.Coerce(int), vol.Range(min=MIN_PROFILE_REFRESH_DAYS)),
})

# Signing in again (reauth) asks only for the login; everything else about
# the entry stays as it is.
STEP_REAUTH_SCHEMA = vol.Schema({
    vol.Required(CONF_USERNAME): str,
    vol.Required(CONF_PASSWORD): _PASSWORD_SELECTOR,
})

DEFAULT_SMART_PORT_NAME = "Sigen Smart Load"
DEFAULT_AC_CHARGER_NAME = "Sigen AC Charger"
DEFAULT_STATION_NAME = "Sigen Station"

# Never shown back in a form after an error.
_SECRET_KEYS = (CONF_PASSWORD, CONF_REFRESH_TOKEN)


def _load_schema(loads: list[tuple[str, str]]) -> vol.Schema:
    """Pick a found load from a list, or type its path if none were found."""
    if loads:
        options = [SelectOptionDict(value=path, label=f"{name} (port {path})") for path, name in loads]
        load_field = {
            vol.Required(CONF_LOAD_PATH, default=loads[0][0]): SelectSelector(
                SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
            )
        }
    else:
        load_field = {vol.Required(CONF_LOAD_PATH, default=DEFAULT_LOAD_PATH): str}
    return vol.Schema({**load_field, vol.Optional(CONF_NAME): str})


def _charger_schema(serials: list[str]) -> vol.Schema:
    """Suggest the station's chargers, but always allow typing a serial."""
    if serials:
        charger_field = {
            vol.Required(CONF_CHARGER_SN, default=serials[0]): SelectSelector(
                SelectSelectorConfig(options=serials, custom_value=True, mode=SelectSelectorMode.DROPDOWN)
            )
        }
    else:
        charger_field = {vol.Required(CONF_CHARGER_SN): str}
    return vol.Schema({**charger_field, vol.Optional(CONF_NAME): str})


def _resolve_base_url(data: dict) -> dict:
    """Overwrite base_url with the selected region's real endpoint, unless
    the region is explicitly set to Custom (in which case whatever was
    typed into the Advanced step's base_url field is used as-is)."""
    region = data.get(CONF_REGION, DEFAULT_REGION)
    if region != CUSTOM_REGION and region in REGION_BASE_URLS:
        data[CONF_BASE_URL] = REGION_BASE_URLS[region]
    return data


def _clean_credentials(user_input: dict) -> None:
    """Make sure every credential key exists (blank if not given), strip the
    stray spaces or line breaks that come with pasted values, and encode a
    typed password. The password itself isn't stripped: spaces can be part
    of a real password."""
    for key in (CONF_USERNAME, CONF_REFRESH_TOKEN, CONF_STATION_ID):
        user_input[key] = (user_input.get(key) or "").strip()
    password = user_input.get(CONF_PASSWORD) or ""
    user_input[CONF_PASSWORD] = encode_password(password) if password else ""


class CannotConnect(HomeAssistantError):
    """Raised when we can't reach or authenticate against the Sigen cloud."""


class StationNotFound(HomeAssistantError):
    """Logged in, but the station couldn't be looked up."""


def _seed_refresh_token(client, data: dict) -> None:
    """Hand a pasted refresh token to the client, so the login check renews
    with it instead of trying a password login."""
    if data.get(CONF_REFRESH_TOKEN):
        client.restore_cached_token(None, None, data[CONF_REFRESH_TOKEN])


def _connect(client, discover_station: bool, list_loads: bool):
    """Log in, find the station if needed, and list its Smart Port loads.
    Runs in the executor (the client uses blocking requests).
    Returns (station_id, loads); loads is None when not asked for or unreadable."""
    if not client.login():
        raise CannotConnect
    if discover_station and not client.discover_station():
        raise StationNotFound
    loads = client.discover_smart_loads() if list_loads else None
    return client.station_id, loads


def _check_device(client) -> tuple[bool, str | None]:
    """One status read of the chosen load or charger. Using a refresh token
    can hand back a new one, so the entry must keep the latest."""
    return client.refresh(), client.refresh_token


def _reauth_check(client) -> tuple[str | None, str | None]:
    """Log in with the new email and password, then read the entry's own
    load or charger once, so a different account (one that can't see this
    device) is caught. Runs in the executor.
    Returns (error, refresh_token); error is None when it all worked."""
    if not client.login():
        return ("invalid_auth" if client.auth_failed else "cannot_connect"), None
    if not client.refresh():
        return "wrong_account", None
    return None, client.refresh_token


def _smart_port_client(data: dict) -> SigenSmartLoadClient:
    # The load path is chosen after the login (set_load_path).
    return SigenSmartLoadClient(
        data[CONF_USERNAME],
        data[CONF_PASSWORD],
        data[CONF_STATION_ID],
        DEFAULT_LOAD_PATH,
        data[CONF_BASE_URL],
        data[CONF_AUTH_HEADER],
        data[CONF_USER_DEVICE_ID],
    )


def _station_client(data: dict) -> SigenStationClient:
    return SigenStationClient(
        data[CONF_USERNAME],
        data[CONF_PASSWORD],
        data[CONF_STATION_ID],
        data[CONF_BASE_URL],
        data[CONF_AUTH_HEADER],
        data[CONF_USER_DEVICE_ID],
    )


def _ac_charger_client(data: dict) -> SigenAcChargerClient:
    # The charger serial is chosen after the login (set_charger_sn).
    return SigenAcChargerClient(
        data[CONF_USERNAME],
        data[CONF_PASSWORD],
        data[CONF_STATION_ID],
        "",
        data[CONF_BASE_URL],
        data[CONF_AUTH_HEADER],
        data[CONF_USER_DEVICE_ID],
    )


class SigenSmartPortConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the setup wizard - Smart Port Load or AC Charger."""

    VERSION = 1

    def __init__(self) -> None:
        self._user_input: dict = {}
        self._advanced_input: dict = {}
        # Set once logged in, and kept for the device page, so the whole
        # setup uses one login.
        self._data: dict = {}
        self._client = None
        self._loads: list[tuple[str, str]] = []
        self._serials: list[str] = []

    async def async_step_user(self, user_input: dict | None = None) -> ConfigFlowResult:
        """First step: choose which kind of device to add."""
        return self.async_show_menu(
            step_id="user",
            menu_options=["smart_port", "ac_charger", "station"],
        )

    def _show_first_step(self, step_id: str, schema, errors: dict) -> ConfigFlowResult:
        """Show a first step, keeping what was typed except the secrets."""
        suggested = {k: v for k, v in self._user_input.items() if k not in _SECRET_KEYS}
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )

    def _show_advanced_step(self, step_id: str, schema) -> ConfigFlowResult:
        """Show an advanced step, keeping what was entered there last time."""
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(schema, self._advanced_input),
        )

    async def _async_connect(self, user_input: dict, client_factory, list_loads: bool,
                             step_id: str, schema):
        """Log in with what was entered so far. Returns None when logged in,
        or the first page again with the reason - that's where the fix
        (password, station ID, refresh token) is typed."""
        self._advanced_input = dict(user_input)
        data = _resolve_base_url({**self._user_input, **user_input})
        client = client_factory(data)
        _seed_refresh_token(client, data)
        try:
            station_id, loads = await self.hass.async_add_executor_job(
                _connect, client, not data[CONF_STATION_ID], list_loads
            )
        except StationNotFound:
            return self._show_first_step(step_id, schema, {"base": "station_not_found"})
        except CannotConnect:
            return self._show_first_step(step_id, schema, {"base": "cannot_connect"})
        data[CONF_STATION_ID] = station_id
        self._data, self._client, self._loads = data, client, loads or []
        return None

    async def _async_finish(self, unique_id: str, apply_choice, step_id: str, schema,
                            name: str) -> ConfigFlowResult:
        """Check the chosen load/charger with one status read, then create
        the entry. One entry per physical device; a second load or charger
        on the same station is a normal "Add device"."""
        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured()

        apply_choice(self._client)
        ok, refresh_token = await self.hass.async_add_executor_job(_check_device, self._client)
        if not ok:
            return self.async_show_form(step_id=step_id, data_schema=schema,
                                        errors={"base": "cannot_read_device"})
        data = {**self._data, CONF_NAME: name, CONF_REFRESH_TOKEN: refresh_token}
        return self.async_create_entry(title=name, data=data)

    # --------------------------------------------------------- Smart Port
    async def async_step_smart_port(self, user_input: dict | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            user_input = dict(user_input)
            _clean_credentials(user_input)
            self._user_input = user_input
            if not user_input[CONF_PASSWORD] and not user_input[CONF_REFRESH_TOKEN]:
                errors["base"] = "missing_password_or_token"
            else:
                self._user_input[CONF_DEVICE_KIND] = DEVICE_KIND_SMART_PORT
                return self._show_advanced_step("smart_port_advanced", STEP_SMART_PORT_ADVANCED_SCHEMA)

        return self._show_first_step("smart_port", STEP_SMART_PORT_SCHEMA, errors)

    async def async_step_smart_port_advanced(self, user_input: dict | None = None) -> ConfigFlowResult:
        if user_input is None:
            return self._show_advanced_step("smart_port_advanced", STEP_SMART_PORT_ADVANCED_SCHEMA)

        failed = await self._async_connect(
            user_input, _smart_port_client, True, "smart_port", STEP_SMART_PORT_SCHEMA
        )
        if failed:
            return failed

        # Offer only loads that aren't set up yet. If the list was read but
        # every load is taken, there's nothing to add.
        taken = self._async_current_ids()
        station = self._data[CONF_STATION_ID]
        found = self._loads
        self._loads = [(p, n) for p, n in found if f"{station}_{p}" not in taken]
        if found and not self._loads:
            return self.async_abort(reason="all_loads_configured")
        return await self.async_step_smart_port_load()

    async def async_step_smart_port_load(self, user_input: dict | None = None) -> ConfigFlowResult:
        """Choose the load: from the station's list, or by typing its path
        when the list couldn't be read."""
        if self._client is None:
            return await self.async_step_user()
        schema = _load_schema(self._loads)
        if user_input is None:
            return self.async_show_form(step_id="smart_port_load", data_schema=schema)

        path = str(user_input[CONF_LOAD_PATH]).strip()
        name = (user_input.get(CONF_NAME) or "").strip() or next(
            (n for p, n in self._loads if p == path), DEFAULT_SMART_PORT_NAME
        )
        self._data[CONF_LOAD_PATH] = path
        return await self._async_finish(
            f"{self._data[CONF_STATION_ID]}_{path}",
            lambda client: client.set_load_path(path),
            "smart_port_load", schema, name,
        )

    # --------------------------------------------------------- AC Charger
    def _credentials_from_existing_entry(self, station_id: str) -> dict | None:
        """Email/password from an existing entry, so an AC charger can be
        added without typing them again. With a station ID, only an entry
        on that station counts; without one, the first entry with a
        password is used (its station is then looked up as usual)."""
        for entry in self._async_current_entries(include_ignore=False):
            data = entry.data
            if station_id and str(data.get(CONF_STATION_ID)) != str(station_id):
                continue
            if data.get(CONF_USERNAME) and data.get(CONF_PASSWORD):
                return {CONF_USERNAME: data[CONF_USERNAME], CONF_PASSWORD: data[CONF_PASSWORD]}
        return None

    async def async_step_ac_charger(self, user_input: dict | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            user_input = dict(user_input)
            _clean_credentials(user_input)
            if not user_input[CONF_REFRESH_TOKEN] and (
                    not user_input[CONF_USERNAME] or not user_input[CONF_PASSWORD]):
                # The stored password is already encoded, so it's used as is.
                existing = self._credentials_from_existing_entry(user_input[CONF_STATION_ID])
                if existing:
                    user_input.update(existing)
                else:
                    errors["base"] = "missing_credentials"
            self._user_input = user_input
            if not errors:
                self._user_input[CONF_DEVICE_KIND] = DEVICE_KIND_AC_CHARGER
                return self._show_advanced_step("ac_charger_advanced", STEP_AC_CHARGER_ADVANCED_SCHEMA)

        return self._show_first_step("ac_charger", STEP_AC_CHARGER_SCHEMA, errors)

    async def async_step_ac_charger_advanced(self, user_input: dict | None = None) -> ConfigFlowResult:
        if user_input is None:
            return self._show_advanced_step("ac_charger_advanced", STEP_AC_CHARGER_ADVANCED_SCHEMA)

        failed = await self._async_connect(
            user_input, _ac_charger_client, False, "ac_charger", STEP_AC_CHARGER_SCHEMA
        )
        if failed:
            return failed

        # Suggest the station's chargers that aren't set up yet (only known
        # when the station was looked up). Typing a serial always works.
        taken = self._async_current_ids()
        station = self._data[CONF_STATION_ID]
        self._serials = [
            sn for sn in self._client.station_ac_serials if f"ac_{station}_{sn}" not in taken
        ]
        return await self.async_step_ac_charger_device()

    async def async_step_ac_charger_device(self, user_input: dict | None = None) -> ConfigFlowResult:
        """Choose the charger: suggested from the station, or typed."""
        if self._client is None:
            return await self.async_step_user()
        schema = _charger_schema(self._serials)
        if user_input is None:
            return self.async_show_form(step_id="ac_charger_device", data_schema=schema)

        serial = str(user_input[CONF_CHARGER_SN]).strip()
        name = (user_input.get(CONF_NAME) or "").strip() or DEFAULT_AC_CHARGER_NAME
        self._data[CONF_CHARGER_SN] = serial
        # Separate unique_id namespace (ac_ prefix) from Smart Port loads,
        # keyed by charger serial rather than load_path.
        return await self._async_finish(
            f"ac_{self._data[CONF_STATION_ID]}_{serial}",
            lambda client: client.set_charger_sn(serial),
            "ac_charger_device", schema, name,
        )

    # ------------------------------------------------------- Station only
    # For setups with no Smart Port load or AC charger: just the station's
    # Energy Profile, Instant Manual Control, Price Spike Export and
    # Off-Grid Control. Same login pages as a Smart Port load.
    async def async_step_station(self, user_input: dict | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            user_input = dict(user_input)
            _clean_credentials(user_input)
            self._user_input = user_input
            if not user_input[CONF_PASSWORD] and not user_input[CONF_REFRESH_TOKEN]:
                errors["base"] = "missing_password_or_token"
            else:
                self._user_input[CONF_DEVICE_KIND] = DEVICE_KIND_STATION
                return self._show_advanced_step("station_advanced", STEP_SMART_PORT_ADVANCED_SCHEMA)

        return self._show_first_step("station", STEP_SMART_PORT_SCHEMA, errors)

    async def async_step_station_advanced(self, user_input: dict | None = None) -> ConfigFlowResult:
        if user_input is None:
            return self._show_advanced_step("station_advanced", STEP_SMART_PORT_ADVANCED_SCHEMA)

        failed = await self._async_connect(
            user_input, _station_client, False, "station", STEP_SMART_PORT_SCHEMA
        )
        if failed:
            return failed

        station = self._data[CONF_STATION_ID]
        await self.async_set_unique_id(f"station_{station}")
        self._abort_if_unique_id_configured()
        # A load or charger already set up on this station already has the
        # station's features, so a Station only entry would add nothing.
        if any(
            str(entry.data.get(CONF_STATION_ID)) == str(station)
            for entry in self._async_current_entries(include_ignore=False)
        ):
            return self.async_abort(reason="station_features_already_set_up")

        ok, refresh_token = await self.hass.async_add_executor_job(_check_device, self._client)
        if not ok:
            return self._show_first_step("station", STEP_SMART_PORT_SCHEMA, {"base": "station_read_failed"})
        data = {**self._data, CONF_NAME: DEFAULT_STATION_NAME, CONF_REFRESH_TOKEN: refresh_token}
        return self.async_create_entry(title=DEFAULT_STATION_NAME, data=data)

    # ------------------------------------------------------------ Reauth
    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Started by HA when a poll finds Sigen rejected the saved login
        (see _raise_if_auth_failed in __init__.py)."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict | None = None) -> ConfigFlowResult:
        """Ask for the mySigen email and password again, check them against
        this entry's own device, and save them on the entry. The entry's
        settings, entities and automations stay as they are."""
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        if entry is None:
            return self.async_abort(reason="reauth_entry_missing")
        errors: dict[str, str] = {}

        if user_input is not None:
            username = (user_input.get(CONF_USERNAME) or "").strip()
            password = user_input.get(CONF_PASSWORD) or ""
            data = {
                **entry.data,
                CONF_USERNAME: username,
                CONF_PASSWORD: encode_password(password),
            }
            # Log in against the URL the entry really uses (Configure can
            # change it), with no refresh token, so the password is tested.
            login_data = {
                **data,
                CONF_BASE_URL: entry.options.get(
                    CONF_BASE_URL, entry.data.get(CONF_BASE_URL, DEFAULT_BASE_URL)
                ),
            }
            kind = entry.data.get(CONF_DEVICE_KIND)
            if kind == DEVICE_KIND_AC_CHARGER:
                client = _ac_charger_client(login_data)
                client.set_charger_sn(entry.data[CONF_CHARGER_SN])
            elif kind == DEVICE_KIND_STATION:
                client = _station_client(login_data)
            else:
                client = _smart_port_client(login_data)
                client.set_load_path(entry.data.get(CONF_LOAD_PATH, DEFAULT_LOAD_PATH))

            error, refresh_token = await self.hass.async_add_executor_job(_reauth_check, client)
            if error:
                errors["base"] = error
            else:
                _LOGGER.info("Sigenergy Cloud Control: signed in again for '%s'", entry.title)
                data[CONF_REFRESH_TOKEN] = refresh_token
                # Drop the old token file, so the reload starts from the
                # refresh token this login just got (like a new entry does).
                await token_store(self.hass, entry.entry_id).async_remove()
                return self.async_update_reload_and_abort(
                    entry, data=data, reason="reauth_successful"
                )

        suggested = {CONF_USERNAME: (user_input or entry.data).get(CONF_USERNAME, "")}
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(STEP_REAUTH_SCHEMA, suggested),
            description_placeholders={"name": entry.title},
            errors=errors,
        )

    @staticmethod
    def async_get_options_flow(config_entry):
        return SigenSmartPortOptionsFlow(config_entry)


# Price and SOC can come from any integration. input_number is allowed too,
# so the feature can be tested safely with a made-up price.
_NUMERIC_ENTITY_SELECTOR = EntitySelector(EntitySelectorConfig(domain=["sensor", "input_number"]))


class SigenSmartPortOptionsFlow(config_entries.OptionsFlow):
    """Lets region/poll interval/etc be changed later via 'Configure'
    without deleting and re-adding the device, and sets up Price Spike
    Export and Off-Grid Control on the entry that owns the station."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._config_entry = config_entry

    def _owns_station(self) -> bool:
        coordinator = self.hass.data.get(DOMAIN, {}).get(self._config_entry.entry_id)
        return bool(coordinator and coordinator.owns_station_profile)

    async def async_step_init(self, user_input: dict | None = None) -> ConfigFlowResult:
        # Price Spike Export and Off-Grid Control are station-wide, so only
        # the entry that owns the station's entities offers them. The others
        # go straight to settings.
        if not self._owns_station():
            return await self.async_step_settings()
        return self.async_show_menu(step_id="init", menu_options=["settings", "price_spike", "off_grid"])

    async def async_step_settings(self, user_input: dict | None = None) -> ConfigFlowResult:
        entry = self._config_entry
        if user_input is not None:
            # Keep the other page's options (Price Spike Export).
            return self.async_create_entry(
                title="", data={**entry.options, **_resolve_base_url(dict(user_input))}
            )

        current_region = entry.options.get(CONF_REGION, entry.data.get(CONF_REGION, DEFAULT_REGION))
        current_base_url = entry.options.get(CONF_BASE_URL, entry.data.get(CONF_BASE_URL, DEFAULT_BASE_URL))
        current_scan_interval = entry.options.get(
            CONF_SCAN_INTERVAL, entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        )

        schema_dict = {
            vol.Optional(CONF_REGION, default=current_region): vol.In(REGION_CHOICES),
            vol.Optional(CONF_BASE_URL, default=current_base_url): str,
            vol.Optional(CONF_SCAN_INTERVAL, default=current_scan_interval):
                vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL)),
        }

        # Any entry type can own its station's Energy Profile, so every
        # entry gets the profile list refresh interval.
        current_profile_refresh_days = entry.options.get(
            CONF_PROFILE_REFRESH_DAYS,
            entry.data.get(CONF_PROFILE_REFRESH_DAYS, DEFAULT_PROFILE_REFRESH_DAYS),
        )
        schema_dict[vol.Optional(CONF_PROFILE_REFRESH_DAYS, default=current_profile_refresh_days)] = (
            vol.All(vol.Coerce(int), vol.Range(min=MIN_PROFILE_REFRESH_DAYS))
        )

        # New-version notification (update_check.py). Turning it off in any
        # entry turns it off for the whole integration.
        schema_dict[vol.Optional(
            CONF_UPDATE_NOTIFY,
            default=bool(entry.options.get(CONF_UPDATE_NOTIFY, DEFAULT_UPDATE_NOTIFY)),
        )] = bool

        return self.async_show_form(step_id="settings", data_schema=vol.Schema(schema_dict))

    async def async_step_price_spike(self, user_input: dict | None = None) -> ConfigFlowResult:
        entry = self._config_entry
        errors: dict[str, str] = {}

        if user_input is not None:
            notify_action = (user_input.get(CONF_SPIKE_NOTIFY_ACTION) or "").strip()
            if user_input.get(CONF_SPIKE_ENABLED):
                if not user_input.get(CONF_SPIKE_PRICE_ENTITY):
                    errors[CONF_SPIKE_PRICE_ENTITY] = "price_entity_required"
                if not user_input.get(CONF_SPIKE_SOC_ENTITY):
                    errors[CONF_SPIKE_SOC_ENTITY] = "soc_entity_required"
            if notify_action:
                domain, _, service = notify_action.partition(".")
                if not (domain and service and self.hass.services.has_service(domain, service)):
                    errors[CONF_SPIKE_NOTIFY_ACTION] = "invalid_notify_action"
            if not errors:
                # Rebuild this page's options from scratch, so a cleared
                # field is really cleared, and keep the other page's.
                options = {k: v for k, v in entry.options.items() if k not in SPIKE_OPTION_KEYS}
                options[CONF_SPIKE_ENABLED] = bool(user_input.get(CONF_SPIKE_ENABLED))
                for key in (CONF_SPIKE_PRICE_ENTITY, CONF_SPIKE_SOC_ENTITY):
                    if user_input.get(key):
                        options[key] = user_input[key]
                price_unit = (user_input.get(CONF_SPIKE_PRICE_UNIT) or "").strip()
                if price_unit:
                    options[CONF_SPIKE_PRICE_UNIT] = price_unit
                if notify_action:
                    options[CONF_SPIKE_NOTIFY_ACTION] = notify_action
                return self.async_create_entry(title="", data=options)

        schema = vol.Schema({
            vol.Optional(CONF_SPIKE_ENABLED, default=False): bool,
            vol.Optional(CONF_SPIKE_PRICE_ENTITY): _NUMERIC_ENTITY_SELECTOR,
            vol.Optional(CONF_SPIKE_PRICE_UNIT): TextSelector(),
            vol.Optional(CONF_SPIKE_SOC_ENTITY): _NUMERIC_ENTITY_SELECTOR,
            vol.Optional(CONF_SPIKE_NOTIFY_ACTION): TextSelector(),
        })
        # Show what's saved (or what was just typed, if it had an error).
        suggested = user_input if user_input is not None else {
            key: entry.options[key] for key in SPIKE_OPTION_KEYS if key in entry.options
        }
        return self.async_show_form(
            step_id="price_spike",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )

    async def async_step_off_grid(self, user_input: dict | None = None) -> ConfigFlowResult:
        entry = self._config_entry
        if user_input is not None:
            # Keep the other pages' options.
            return self.async_create_entry(
                title="",
                data={**entry.options, CONF_OFF_GRID_CONTROL: bool(user_input.get(CONF_OFF_GRID_CONTROL))},
            )
        schema = vol.Schema({
            vol.Optional(
                CONF_OFF_GRID_CONTROL, default=bool(entry.options.get(CONF_OFF_GRID_CONTROL))
            ): bool,
        })
        return self.async_show_form(step_id="off_grid", data_schema=schema)
