"""Config flow for Agua IOT."""

import uuid

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector

from .account import account_unique_id
from .aguaiot import AguaIOTConnectionError, AguaIOTError, AguaIOTUnauthorized
from .client import build_client
from .const import (
    CONF_AIR_TEMP_FIX,
    CONF_BUFFER_READ_TIMEOUT,
    CONF_CONNECTION_MODE,
    CONF_DEVICE_FIXES,
    CONF_ENDPOINT,
    CONF_FAILURE_THRESHOLD,
    CONF_FAN_MODES_FIX,
    CONF_HTTP_TIMEOUT,
    CONF_LANGUAGE,
    CONF_MQTT_SETTINGS,
    CONF_UPDATE_INTERVAL,
    CONF_UUID,
    CONNECTION_MODE_BLUETOOTH,
    CONNECTION_MODE_CLOUD,
    CONNECTION_MODE_LOCAL_MQTT,
    DEFAULT_FAILURE_THRESHOLD,
    DOMAIN,
    ENDPOINTS,
)
from .eeprom import DEFAULT_DAILY_LIMIT
from .fixture import FixtureAguaIOT
from .local_mqtt import LocalMqttSetupError

PASSWORD_SELECTOR = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
)


async def _validate_client(client, *, local=False):
    """Connect once, return a form error when needed, and release the transport."""
    try:
        await client.connect()
        if local and not isinstance(client, FixtureAguaIOT):
            await client.validate_local_connection()
    except AguaIOTUnauthorized:
        return "unauthorized"
    except LocalMqttSetupError as err:
        return err.key
    except AguaIOTConnectionError:
        return "connection_error"
    except AguaIOTError:
        return "unknown_error"
    finally:
        if close := getattr(client, "close", None):
            await close()
    return None


class AguaIOTConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up and reauthenticate a vendor account."""

    VERSION = 1
    MINOR_VERSION = 2

    async def async_step_user(self, user_input=None):
        """Set up a new account."""
        errors = {}
        values = user_input or {}
        if user_input is not None:
            endpoint = values[CONF_ENDPOINT]
            data = {
                **ENDPOINTS[endpoint],
                CONF_EMAIL: values[CONF_EMAIL].strip(),
                CONF_PASSWORD: values[CONF_PASSWORD],
                CONF_UUID: str(uuid.uuid4()),
            }
            unique_id = account_unique_id(data)
            # Older entries may not have been migrated yet.
            for entry in self._async_current_entries():
                if account_unique_id(entry.data) == unique_id:
                    return self.async_abort(reason="device_already_configured")
            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()

            if error := await _validate_client(build_client(self.hass, data, {})):
                errors["base"] = error
            else:
                return self.async_create_entry(title=endpoint, data=data)

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_ENDPOINT, default=values.get(CONF_ENDPOINT)
                    ): vol.In(ENDPOINTS.keys()),
                    vol.Required(CONF_EMAIL, default=values.get(CONF_EMAIL)): str,
                    vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(self, _entry_data):
        """Start reauthentication for the existing entry."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        """Check the new password for the original vendor account."""
        entry = self._get_reauth_entry()
        errors = {}
        if user_input is not None:
            data = {**entry.data, CONF_PASSWORD: user_input[CONF_PASSWORD]}
            client = build_client(
                self.hass,
                data,
                {
                    **entry.options,
                    CONF_CONNECTION_MODE: CONNECTION_MODE_CLOUD,
                },
                allow_fixtures=False,
            )
            if error := await _validate_client(client):
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: data[CONF_PASSWORD]}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry):
        return AguaIOTOptionsFlowHandler()


class AguaIOTOptionsFlowHandler(OptionsFlowWithReload):
    async def async_step_init(self, _user_input=None):
        """Manage the options."""
        return await self.async_step_user()

    def _build_client(self, connection_mode, user_input=None):
        options = {
            **self.config_entry.options,
            **(user_input or {}),
            CONF_CONNECTION_MODE: connection_mode,
        }
        return build_client(self.hass, self.config_entry.data, options)

    def _languages(self):
        """Return the available register description languages."""
        languages = ["ENG"]
        coordinator = getattr(self.config_entry, "runtime_data", None)
        agua = getattr(coordinator, "agua", None)
        if agua and getattr(agua, "devices", None):
            try:
                languages = sorted(
                    agua.devices[0].get_register_value_options_languages(
                        "status_managed_get"
                    )
                )
            except (KeyError, IndexError, AttributeError):
                pass

        # During setup the mapping may have no value options yet. Preserve the
        # configured language so unrelated settings can still be saved.
        return sorted(
            set(languages or ["ENG"])
            | {self.config_entry.options.get(CONF_LANGUAGE, "ENG")}
        )

    def _build_schema(self, user_input=None):
        """Build the options form schema."""
        user_input = user_input or {}
        # Device fixes are stored in the device_fixes section, legacy entries
        # stored them flat. Submitted values take precedence over stored ones.
        submitted_fixes = user_input.get(CONF_DEVICE_FIXES) or {}
        stored_fixes = self.config_entry.options.get(CONF_DEVICE_FIXES) or {}
        air_temp_fix_default = submitted_fixes.get(
            CONF_AIR_TEMP_FIX,
            stored_fixes.get(
                CONF_AIR_TEMP_FIX,
                self.config_entry.options.get(CONF_AIR_TEMP_FIX, False),
            ),
        )
        fan_modes_fix_default = submitted_fixes.get(
            CONF_FAN_MODES_FIX, stored_fixes.get(CONF_FAN_MODES_FIX, False)
        )
        schema = {
            vol.Optional(
                CONF_CONNECTION_MODE,
                default=user_input.get(
                    CONF_CONNECTION_MODE,
                    self.config_entry.options.get(
                        CONF_CONNECTION_MODE, CONNECTION_MODE_CLOUD
                    ),
                ),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        CONNECTION_MODE_CLOUD,
                        CONNECTION_MODE_BLUETOOTH,
                        CONNECTION_MODE_LOCAL_MQTT,
                    ],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                    translation_key="connection_mode",
                )
            ),
            vol.Optional(
                CONF_UPDATE_INTERVAL,
                default=user_input.get(
                    CONF_UPDATE_INTERVAL,
                    self.config_entry.options.get(CONF_UPDATE_INTERVAL, 60),
                ),
            ): vol.All(vol.Coerce(int), vol.Range(min=10)),
            vol.Optional(
                CONF_HTTP_TIMEOUT,
                default=user_input.get(
                    CONF_HTTP_TIMEOUT,
                    self.config_entry.options.get(CONF_HTTP_TIMEOUT, 30),
                ),
            ): vol.All(vol.Coerce(int), vol.Range(max=60)),
            vol.Optional(
                CONF_BUFFER_READ_TIMEOUT,
                default=user_input.get(
                    CONF_BUFFER_READ_TIMEOUT,
                    self.config_entry.options.get(CONF_BUFFER_READ_TIMEOUT, 30),
                ),
            ): vol.All(vol.Coerce(int), vol.Range(max=60)),
            vol.Optional(
                CONF_FAILURE_THRESHOLD,
                default=user_input.get(
                    CONF_FAILURE_THRESHOLD,
                    self.config_entry.options.get(
                        CONF_FAILURE_THRESHOLD, DEFAULT_FAILURE_THRESHOLD
                    ),
                ),
            ): vol.All(vol.Coerce(int), vol.Range(min=1)),
            vol.Optional(
                "max_eeprom_writes_per_day",
                default=user_input.get(
                    "max_eeprom_writes_per_day",
                    self.config_entry.options.get(
                        "max_eeprom_writes_per_day", DEFAULT_DAILY_LIMIT
                    ),
                ),
            ): vol.All(vol.Coerce(int), vol.Range(min=1)),
            vol.Optional(
                CONF_LANGUAGE,
                default=user_input.get(
                    CONF_LANGUAGE,
                    self.config_entry.options.get(CONF_LANGUAGE, "ENG"),
                ),
            ): vol.In(self._languages()),
            CONF_DEVICE_FIXES: section(
                vol.Schema(
                    {
                        vol.Optional(
                            CONF_AIR_TEMP_FIX,
                            default=air_temp_fix_default,
                        ): bool,
                        vol.Optional(
                            CONF_FAN_MODES_FIX,
                            default=fan_modes_fix_default,
                        ): bool,
                    }
                )
            ),
        }
        return vol.Schema(schema)

    async def async_step_user(self, user_input=None):
        """Validate general settings or open the broker form."""
        errors = {}
        if user_input is not None:
            options = {**self.config_entry.options, **user_input}
            mode = options.get(CONF_CONNECTION_MODE, CONNECTION_MODE_CLOUD)
            if mode == CONNECTION_MODE_LOCAL_MQTT:
                self._pending_options = options
                return await self.async_step_mqtt_settings()
            client = self._build_client(mode, options)
            if error := await _validate_client(
                client, local=mode == CONNECTION_MODE_BLUETOOTH
            ):
                errors["base"] = error
            else:
                return self.async_create_entry(title="", data=options)

        return self.async_show_form(
            step_id="user",
            data_schema=self._build_schema(user_input),
            errors=errors,
        )

    async def async_step_mqtt_settings(self, user_input=None):
        """Validate and report broker errors on the form that owns the settings."""
        options = getattr(self, "_pending_options", self.config_entry.options)
        stored = options.get(CONF_MQTT_SETTINGS) or {}
        values = {**stored, **(user_input or {})}
        errors = {}
        if user_input is not None:
            values["hostname"] = values.get("hostname", "").strip()
            values["ca_cert"] = values.get("ca_cert", "").strip()
            same_endpoint = all(
                values.get(key, default) == stored.get(key, default)
                for key, default in (
                    ("hostname", ""),
                    ("port", 1883),
                    ("username", ""),
                    ("tls", False),
                )
            )
            if not values["hostname"]:
                values = {}
            else:
                password = user_input.get("password") or (
                    stored.get("password") if same_endpoint else None
                )
                values["password"] = password or ""

            pending = {**options, CONF_MQTT_SETTINGS: values}
            client = self._build_client(CONNECTION_MODE_LOCAL_MQTT, pending)
            if error := await _validate_client(client, local=True):
                errors["base"] = error
            else:
                return self.async_create_entry(title="", data=pending)

        return self.async_show_form(
            step_id="mqtt_settings",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Optional("hostname", default=values.get("hostname", "")): str,
                    vol.Required("port", default=values.get("port", 1883)): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=65535)
                    ),
                    vol.Optional("username", default=values.get("username", "")): str,
                    vol.Optional("password"): PASSWORD_SELECTOR,
                    vol.Optional("tls", default=values.get("tls", False)): bool,
                    vol.Optional("ca_cert", default=values.get("ca_cert", "")): str,
                }
            ),
        )
