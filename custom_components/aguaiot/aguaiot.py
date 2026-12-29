"""py_agua_iot provides controlling heating devices connected via
the IOT Agua platform of Micronova
"""

import asyncio
import copy
import logging
import math
import time
from datetime import UTC, datetime
from urllib.parse import quote

import httpx
import jwt
from simpleeval import simple_eval

from .registers import RegisterAliases, canonical_key, with_role

_LOGGER = logging.getLogger(__name__)

API_PATH_APP_SIGNUP = "/appSignup"
API_PATH_LOGIN = "/userLogin"
API_PATH_REFRESH_TOKEN = "/refreshToken"
API_PATH_DEVICE_LIST = "/deviceList"
API_PATH_DEVICE_INFO = "/deviceGetInfo"
API_PATH_DEVICE_REGISTERS_MAP = "/deviceGetRegistersMap"
API_PATH_DEVICE_BUFFER_READING = "/deviceGetBufferReading"
API_PATH_DEVICE_JOB_STATUS = "/deviceJobStatus/"
API_PATH_DEVICE_WRITING = "/deviceRequestWriting"

HEADER_ACCEPT = "application/json, text/javascript, */*; q=0.01"
HEADER_CONTENT_TYPE = "application/json"
HEADER = {"Accept": HEADER_ACCEPT, "Content-Type": HEADER_CONTENT_TYPE}

_AUTH_REJECTED = {401, 403}
_API_OPERATIONS = (
    API_PATH_DEVICE_LIST,
    API_PATH_DEVICE_INFO,
    API_PATH_DEVICE_REGISTERS_MAP,
    API_PATH_DEVICE_BUFFER_READING,
    API_PATH_DEVICE_JOB_STATUS.rstrip("/"),
    API_PATH_DEVICE_WRITING,
)

# Raw value returned by the wifi module when a register read fails
READING_ERROR_VALUE = 0x8000


class aguaiot:
    def __init__(
        self,
        api_url,
        customer_code,
        email,
        password,
        unique_id,
        login_api_url=None,
        brand_id=None,
        brand=None,
        application_version="1.9.7",
        async_client=None,
        air_temp_fix=False,
        language="ENG",
        http_timeout=30,
        buffer_read_timeout=30,
        *,
        hass=None,
        eeprom_limits=None,
    ):
        self.api_url = api_url.rstrip("/")
        self.customer_code = customer_code
        self.email = email
        self.password = password
        self.unique_id = unique_id
        self.brand_id = brand_id
        self.brand = brand
        self.login_api_url = login_api_url
        self.application_version = application_version
        self.token = None
        self.token_expires = None
        self.refresh_token = None
        self.devices = []
        self._owns_http_client = async_client is None
        self.async_client = (
            httpx.AsyncClient() if async_client is None else async_client
        )
        self._auth_lock = asyncio.Lock()
        self.http_timeout = http_timeout
        self.buffer_read_timeout = buffer_read_timeout

        # Vendor specific fixes
        self.air_temp_fix = air_temp_fix
        self.language = language
        self.hass = hass
        self.eeprom_limits = eeprom_limits or {}

    async def close(self):
        """Close the HTTP client only when owned by this instance."""
        if self._owns_http_client:
            await self.async_client.aclose()

    async def connect(self):
        await self.register_app_id()
        await self.login()
        await self.fetch_devices()
        await self.fetch_device_information()

    def _headers(self):
        """Correctly set headers for requests to Agua IOT."""

        headers = {
            "Accept": HEADER_ACCEPT,
            "Content-Type": HEADER_CONTENT_TYPE,
            "Origin": "file://",
            "id_brand": self.brand_id if self.brand_id is not None else "1",
            "customer_code": self.customer_code,
        }
        if self.brand is not None:
            headers["brand"] = self.brand

        return headers

    async def _request(self, method, url, payload, headers, operation):
        """Send a request without logging request or response data."""
        request = self.async_client.post if method == "POST" else self.async_client.get
        data = {"json": payload} if method == "POST" else {"params": payload}
        try:
            response = await request(
                url,
                headers=headers,
                follow_redirects=False,
                timeout=self.http_timeout,
                **data,
            )
        except httpx.RequestError:
            raise AguaIOTConnectionError(
                f"Cloud connection failed during {operation}."
            ) from None
        _LOGGER.debug("Cloud %s %s: HTTP %s", method, operation, response.status_code)
        return response

    @staticmethod
    def _json_object(response, operation):
        try:
            data = response.json()
        except ValueError:
            raise AguaIOTError(f"Invalid cloud response during {operation}.") from None
        if not isinstance(data, dict):
            raise AguaIOTError(f"Invalid cloud response during {operation}.")
        return data

    def _set_auth_tokens(self, response, operation, *, require_refresh_token=False):
        data = self._json_object(response, operation)
        try:
            token = data["token"]
            refresh_token = data.get("refresh_token", self.refresh_token)
            if require_refresh_token:
                refresh_token = data["refresh_token"]
            if not isinstance(token, str) or not token:
                raise ValueError
            if not isinstance(refresh_token, str) or not refresh_token:
                raise ValueError
            # This claim only schedules refreshes; authorization is decided by
            # the cloud API when it receives the opaque access token.
            exp = jwt.decode(token, options={"verify_signature": False})["exp"]
            if type(exp) not in (int, float) or not math.isfinite(exp):
                raise ValueError
        except (jwt.PyJWTError, KeyError, ValueError, OverflowError):
            raise AguaIOTError(
                f"Invalid cloud credentials during {operation}."
            ) from None
        self.token = token
        self.refresh_token = refresh_token
        self.token_expires = exp

    async def register_app_id(self):
        """Register app id with Agua IOT."""
        payload = {
            "phone_type": "Android",
            "phone_id": self.unique_id,
            "phone_version": "1.0",
            "language": "en",
            "id_app": self.unique_id,
            "push_notification_token": self.unique_id,
            "push_notification_active": False,
        }
        response = await self._request(
            "POST",
            self.api_url + API_PATH_APP_SIGNUP,
            payload,
            self._headers(),
            "app registration",
        )
        if response.status_code != 201:
            raise AguaIOTError(
                f"Cloud app registration failed (HTTP {response.status_code})."
            )
        return True

    async def login(self):
        """Authenticate with email and password to Agua IOT."""
        url = self.api_url + API_PATH_LOGIN
        payload = {"email": self.email, "password": self.password}
        headers = {
            **self._headers(),
            "local": "true",
            "Authorization": self.unique_id,
        }
        if self.login_api_url is not None:
            headers.update(
                applicationversion=self.application_version,
                url=API_PATH_LOGIN.lstrip("/"),
                userid="null",
                aguaid="null",
            )
            url = self.login_api_url

        response = await self._request("POST", url, payload, headers, "login")
        if response.status_code in _AUTH_REJECTED:
            raise AguaIOTUnauthorized("Cloud login rejected the credentials.")
        if response.status_code != 200:
            raise AguaIOTError(f"Cloud login failed (HTTP {response.status_code}).")

        self._set_auth_tokens(response, "login", require_refresh_token=True)
        return True

    async def do_refresh_token(self):
        """Refresh auth token or log in once if the refresh token is rejected."""
        if self.refresh_token is None:
            return await self.login()

        response = await self._request(
            "POST",
            self.api_url + API_PATH_REFRESH_TOKEN,
            {"refresh_token": self.refresh_token},
            self._headers(),
            "token refresh",
        )
        if response.status_code in {400, *_AUTH_REJECTED}:
            return await self.login()
        if response.status_code != 201:
            raise AguaIOTError(
                f"Cloud token refresh failed (HTTP {response.status_code})."
            )

        self._set_auth_tokens(response, "token refresh")
        return True

    async def fetch_devices(self):
        """Fetch heating devices"""
        url = self.api_url + API_PATH_DEVICE_LIST

        payload = {}

        res = await self.handle_webcall("POST", url, payload)
        if res is False:
            raise AguaIOTError("Error while fetching devices")

        for dev in res["device"]:
            url = self.api_url + API_PATH_DEVICE_INFO

            payload = {"id_device": dev["id_device"], "id_product": dev["id_product"]}
            res2 = await self.handle_webcall("POST", url, payload)
            if res2 is False:
                raise AguaIOTError("Error while fetching device info")

            self.devices.append(
                Device(
                    dev["id"],
                    dev["id_device"],
                    dev["id_product"],
                    dev["product_serial"],
                    dev["name"],
                    dev["is_online"],
                    dev["name_product"],
                    res2["device_info"][0]["id_registers_map"],
                    self,
                    device_info=res2["device_info"][0],
                    mac=dev.get("mac"),
                )
            )

    async def fetch_device_information(self):
        """Fetch device information of heating devices"""
        for dev in self.devices:
            await dev.update_mapping()

    async def update(self):
        """Update the register values of all devices."""
        await update_devices(self.devices)

    async def _authenticated_request(self, method, url, payload, operation):
        headers = {
            **self._headers(),
            "local": "false",
            "Authorization": self.token,
        }
        return await self._request(method, url, payload, headers, operation)

    async def handle_webcall(self, method, url, payload):
        if self.token_expires is None or time.time() >= self.token_expires:
            async with self._auth_lock:
                if self.token_expires is None or time.time() >= self.token_expires:
                    await self.do_refresh_token()

        # Keep job IDs and arbitrary URL data out of diagnostics.
        candidate = "/" + url.removeprefix(self.api_url).lstrip("/").split("/", 1)[0]
        operation = candidate if candidate in _API_OPERATIONS else "API request"
        sent_token = self.token
        response = await self._authenticated_request(method, url, payload, operation)
        if response.status_code == 401:
            async with self._auth_lock:
                if self.token == sent_token:
                    await self.do_refresh_token()
            response = await self._authenticated_request(
                method, url, payload, operation
            )
            if response.status_code == 401:
                raise AguaIOTUnauthorized("Cloud request rejected the new credentials.")
        if response.status_code != 200:
            _LOGGER.error("Cloud %s failed (HTTP %s).", operation, response.status_code)
            return False

        return self._json_object(response, operation)

    async def _fetch_device_registers_mapping(self, device):
        """Fetch registers map for a device."""
        url = self.api_url + API_PATH_DEVICE_REGISTERS_MAP
        registers = {}

        payload = {
            "id_device": device.id_device,
            "id_product": device.id_product,
            "last_update": "2018-06-03T08:59:54.043",
        }

        res = await self.handle_webcall("POST", url, payload)
        if res is False:
            raise AguaIOTError("Error while fetching registers map")

        for registers_map in res["device_registers_map"]["registers_map"]:
            if registers_map["id"] == device.id_registers_map:
                registers = {
                    reg["reg_key"].lower(): reg for reg in registers_map["registers"]
                }

        return registers

    async def _fetch_device_information(self, device):
        """Fetch current register values for a device."""
        url = self.api_url + API_PATH_DEVICE_BUFFER_READING

        payload = {
            "id_device": device.id_device,
            "id_product": device.id_product,
            "BufferId": 1,
        }

        res_req = await self.handle_webcall("POST", url, payload)
        request_id = res_req.get("idRequest") if isinstance(res_req, dict) else None
        if not isinstance(request_id, str) or not request_id:
            raise AguaIOTUpdateError("Error while making device buffer read request.")

        async def buffer_read_loop():
            job_url = (
                self.api_url + API_PATH_DEVICE_JOB_STATUS + quote(request_id, safe="")
            )
            sleep_secs = 1

            while True:
                await asyncio.sleep(sleep_secs)
                _LOGGER.debug("Polling cloud device buffer, attempt %s.", sleep_secs)
                result = await self.handle_webcall("GET", job_url, {})
                if not isinstance(result, dict):
                    raise AguaIOTUpdateError(
                        "Error while reading device buffer response."
                    )
                if result.get("jobAnswerStatus") != "waiting":
                    return result

                sleep_secs += 1

        try:
            res = await asyncio.wait_for(buffer_read_loop(), self.buffer_read_timeout)
        except TimeoutError:
            raise AguaIOTUpdateError(
                f"Timeout on waiting device buffer read to complete within {self.buffer_read_timeout} seconds."
            ) from None

        if res.get("jobAnswerStatus") != "completed":
            raise AguaIOTUpdateError("Unexpected status while reading device buffer.")

        try:
            data = res["jobAnswerData"]
            items, values = data["Items"], data["Values"]
            if not isinstance(items, list) or not items or not isinstance(values, list):
                raise TypeError
            readings = {}
            for offset, value in zip(items, values, strict=True):
                if type(offset) not in (int, str) or type(value) not in (int, str):
                    raise TypeError
                readings[int(offset)] = int(value)
            return readings
        except (KeyError, TypeError, ValueError):
            raise AguaIOTUpdateError(
                "Invalid data in device buffer response."
            ) from None

    async def _request_writing(self, device, items):
        """Write raw register values for a device."""
        url = self.api_url + API_PATH_DEVICE_WRITING

        set_items = []
        set_masks = []
        set_bits = []
        set_endians = []
        set_values = []

        for key in items:
            set_items.append(int(device.get_register(key)["offset"]))
            set_masks.append(int(device.get_register(key)["mask"]))
            set_values.append(items[key])
            set_bits.append(8)
            set_endians.append("L")

        from .eeprom import reserve_device_write

        await reserve_device_write(
            self.hass, device, set_items, limits=self.eeprom_limits
        )

        payload = {
            "id_device": device.id_device,
            "id_product": device.id_product,
            "Protocol": "RWMSmaster",
            "BitData": set_bits,
            "Endianess": set_endians,
            "Items": set_items,
            "Masks": set_masks,
            "Values": set_values,
        }

        res = await self.handle_webcall("POST", url, payload)
        if res is False:
            raise AguaIOTError("Error while request device writing")

        id_request = res["idRequest"]

        url = self.api_url + API_PATH_DEVICE_JOB_STATUS + id_request

        payload = {}

        retry_count = 0
        res = await self.handle_webcall("GET", url, payload)
        while (
            res is False or res["jobAnswerStatus"] != "completed"
        ) and retry_count < 10:
            await asyncio.sleep(1)
            res = await self.handle_webcall("GET", url, payload)
            retry_count = retry_count + 1

        if (
            res is False
            or res["jobAnswerStatus"] != "completed"
            or "Cmd" not in res["jobAnswerData"]
        ):
            raise AguaIOTError("Error while request device writing")


class Device:
    """Agua IOT heating device representation"""

    def __init__(
        self,
        id,
        id_device,
        id_product,
        product_serial,
        name,
        is_online,
        name_product,
        id_registers_map,
        aguaiot,
        device_info=None,
        register_map=None,
        mac=None,
    ):
        self.id = id
        self.id_device = id_device
        self.id_product = id_product
        self.product_serial = product_serial
        self.name = name
        self.is_online = is_online
        self.name_product = name_product
        self.id_registers_map = id_registers_map
        self.__aguaiot = aguaiot
        self.__device_info = device_info or {}
        self.__register_map_dict = register_map or {}
        self.__register_dict = {}
        self.__register_aliases = None
        self.__mac = mac or self.__device_info.get("mac")
        self.last_successful_update: datetime | None = None
        self.last_update_error = "none"
        self._consecutive_update_failures = 0

    async def update_mapping(self):
        self.__register_map_dict = await self.__aguaiot._fetch_device_registers_mapping(
            self
        )
        self.__register_aliases = None

    async def update(self):
        try:
            raw_data = await self.__aguaiot._fetch_device_information(self)
            registers = self.__build_register_dict(raw_data)
            if not any(
                register.get("value_raw") is not None for register in registers.values()
            ):
                raise AguaIOTUpdateError(
                    "No readable register values returned for the stove."
                )
        except AguaIOTError as err:
            self._consecutive_update_failures += 1
            if isinstance(err, AguaIOTUnauthorized):
                self.last_update_error = "authentication"
            elif isinstance(err, AguaIOTConnectionError):
                self.last_update_error = "connection"
            else:
                self.last_update_error = "update"
            raise

        self.__register_dict = registers
        self.last_successful_update = datetime.now(UTC)
        self.last_update_error = "none"
        self._consecutive_update_failures = 0

    def is_available(self, failure_threshold: int) -> bool:
        """Keep previously read values through temporary stove failures."""
        return self._consecutive_update_failures == 0 or (
            self.last_successful_update is not None
            and self._consecutive_update_failures < failure_threshold
        )

    def apply_raw_data(self, raw_data):
        """Build the register values from a raw buffer read."""
        self.__register_dict = self.__build_register_dict(raw_data)

    def __build_register_dict(self, raw_data):
        register_dict = {}
        for key, register in self.__register_map_dict.items():
            if "offset" not in register:
                continue
            offset = register["offset"]
            register_dict[key] = dict(register)
            if offset in raw_data:
                raw_value = raw_data[offset]
                # Fix for reading errors from wifi module. Check the raw word,
                # as masks and formulas hide the failed read value.
                if int(raw_value) == READING_ERROR_VALUE:
                    _LOGGER.debug(f"Dropped reading error value for register {key}")
                    register_dict[key]["value_raw"] = None
                    register_dict[key]["value"] = None
                    continue
                register_dict[key]["value_raw"] = str(raw_value & register["mask"])
                try:
                    formula = (
                        register["formula"]
                        .replace("#", register_dict[key]["value_raw"])
                        .replace("Mod", "%")
                    )
                    register_dict[key]["value"] = simple_eval(
                        formula,
                        functions={
                            "IF": lambda a, b, c: b if a else c,
                            "int": lambda a: int(a),
                        },
                    )
                except (KeyError, ValueError):
                    register_dict[key]["value"] = None
            else:
                register_dict[key]["value_raw"] = None
                register_dict[key]["value"] = None

        return register_dict

    def __is_described_value(self, item, value) -> bool:
        """Return True when the register map describes the value.

        Uses the same language as the offered fan modes, so a value is only
        accepted when it is also offered.
        """
        return float(value) in {
            float(option) for option in self.get_register_value_options(item)
        }

    def __prepare_value_for_writing(
        self, item, value, limit_value_raw=False, allow_described: bool = False
    ):
        """Return the raw value to write for a register value.

        With allow_described, a value outside the register limits is accepted
        when the register map describes it. Some register maps describe a
        value, such as 0 for off, that their limits exclude.
        """
        set_min = self.__register_map_dict[item]["set_min"]
        set_max = self.__register_map_dict[item]["set_max"]

        if (
            not limit_value_raw
            and (float(value) < set_min or float(value) > set_max)
            and not (allow_described and self.__is_described_value(item, value))
        ):
            raise ValueError(f"Value must be between {set_min} and {set_max}: {value}")

        formula = self.__register_map_dict[item]["formula_inverse"]
        formula = formula.replace("#", str(value))
        formula = formula.replace("Mod", "%")
        eval_formula = simple_eval(
            formula,
            functions={"IF": lambda a, b, c: b if a else c, "int": lambda a: int(a)},
        )
        value = int(eval_formula)

        if limit_value_raw and (float(value) < set_min or float(value) > set_max):
            raise ValueError(
                f"Raw value must be between {set_min} and {set_max}: {value}"
            )

        if self.__register_map_dict[item]["is_hex"]:
            value = int(f"0x{value}", 16)

        return value

    async def __request_writing(self, items):
        await self.__aguaiot._request_writing(self, items)

    @property
    def registers(self):
        return list(self.__register_map_dict.keys())

    def register_aliases(self, key):
        """Return the registers matching the key or a naming variant of it.

        The key itself comes first when it exists, see ``registers.py``.
        """
        if self.__register_aliases is None:
            self.__register_aliases = RegisterAliases(self.__register_map_dict)
        return self.__register_aliases.aliases(key)

    def find_register(self, key, enabled=False, has_value=False):
        """Return the best existing register for the key, or None.

        Naming variants are used when the key itself does not exist or does
        not meet the conditions.
        """
        for candidate in self.register_aliases(key):
            if enabled and not self.get_register_enabled(candidate):
                continue
            if has_value and not self.get_register_value(candidate):
                continue
            return candidate
        return None

    @property
    def device_info_data(self):
        return self.__device_info

    @property
    def wifi_mac(self):
        """Return the Navel Wi-Fi MAC reported by the cloud."""
        return self.__mac

    @property
    def ble_mac(self):
        return self.__device_info.get("mac")

    @property
    def ble_security_code(self):
        return self.__device_info.get("security_code")

    def export_register_map(self):
        return copy.deepcopy(self.__register_map_dict)

    def export_cache(self):
        return {
            "id": self.id,
            "id_device": self.id_device,
            "id_product": self.id_product,
            "product_serial": self.product_serial,
            "name": self.name,
            "is_online": self.is_online,
            "name_product": self.name_product,
            "id_registers_map": self.id_registers_map,
            "mac": self.__mac,
            "device_info": copy.deepcopy(self.__device_info),
            "register_map": self.export_register_map(),
        }

    def get_register(self, key):
        return self.__register_dict.get(key, {})

    def get_register_value(self, key):
        value = self.get_register(key).get("value")

        # Fix for stoves abusing air temp register
        if (
            self.__aguaiot.air_temp_fix
            and key.endswith("air_get")
            and value
            and int(value) > 100
        ):
            _LOGGER.debug(
                f"Applied air_temp_fix. Dropped value {value} for register {key}"
            )
            return

        return value

    def get_register_value_min(self, key):
        return self.get_register(key).get("set_min")

    def get_register_value_max(self, key):
        return self.get_register(key).get("set_max")

    def get_register_value_formatted(self, key):
        return str.format(
            self.get_register(key).get("format_string"),
            self.get_register(key).get("value"),
        )

    def get_register_value_description(self, key, language=None):
        options = self.get_register_value_options(key, language)
        if options:
            return options.get(
                self.get_register_value(key), self.get_register_value(key)
            )
        else:
            return self.get_register_value(key)

    def get_register_value_options(self, key, language=None):
        if "enc_val" in self.get_register(key):
            lang = language if language else self.__aguaiot.language
            if lang not in self.get_register_value_options_languages(key):
                lang = "ENG"

            return {
                item["value"]: item["description"]
                for item in self.get_register(key).get("enc_val")
                if item["lang"] == lang
            }
        return {}

    def get_register_value_options_languages(self, key):
        if "enc_val" in self.get_register(key):
            return {item["lang"] for item in self.get_register(key).get("enc_val")}
        return set()

    def __enable_register_key(self, key):
        """Return the key of the enable register of a register, or None."""
        enable_key = with_role(key, "enable")
        if enable_key not in self.__register_map_dict:
            # The enable register may be named without the variant digit of
            # the register itself (vent_front2_set with vent_front_enable).
            enable_key = canonical_key(enable_key)
        if enable_key not in self.__register_map_dict or not self.get_register(
            enable_key
        ):
            return None

        if self.get_register(enable_key).get("reg_type") != "ENABLE":
            raise AguaIOTError(f"Not a register of type ENABLE: {key}")
        return enable_key

    def get_register_enable_unread(self, key):
        """Return True when the register has an enable register without a value.

        Whether such a register is enabled is not known until a later read.
        """
        enable_key = self.__enable_register_key(key)
        return enable_key is not None and self.get_register_value(enable_key) is None

    def get_register_enabled(self, key):
        enable_key = self.__enable_register_key(key)
        if enable_key is None:
            # Always enabled if no enable register present
            return True

        if "enable_val" in self.get_register(enable_key):
            enabled_values = [
                d["value"] for d in self.get_register(enable_key).get("enable_val")
            ]
            return self.get_register_value(enable_key) in enabled_values
        else:
            return self.get_register_value(enable_key) == 1

    async def set_register_value(
        self, key, value, limit_value_raw=False, allow_described: bool = False
    ):
        if value is None:
            raise AguaIOTError(f"Error while trying to set '{key}' to None")

        value = self.__prepare_value_for_writing(
            key,
            value,
            limit_value_raw=limit_value_raw,
            allow_described=allow_described,
        )
        items = {key: value}

        try:
            await self.__request_writing(items)
        except AguaIOTError as err:
            raise AguaIOTError(
                f"Error while trying to set: key={key} value={value} ({err})"
            ) from err

    async def set_register_values(self, items, limit_value_raw=False):
        for key in items:
            items[key] = self.__prepare_value_for_writing(
                key, items[key], limit_value_raw=limit_value_raw
            )

        try:
            await self.__request_writing(items)
        except AguaIOTError as err:
            raise AguaIOTError(
                f"Error while trying to set: items={items} ({err})"
            ) from err

    async def sync_clock(self, now):
        """Set the stove clock to the given time and date."""
        await self.set_register_values(
            {
                "clock_hour_set": now.hour,
                "clock_minute_set": now.minute,
                "calendar_day_set": now.day,
                "calendar_month_set": now.month,
                "calendar_year_set": now.year,
            },
            limit_value_raw=True,
        )

    async def set_register_value_description(
        self,
        key,
        value_description,
        value_fallback=None,
        language=None,
        allow_described: bool = False,
    ):
        try:
            options = self.get_register_value_options(key, language)
            value = list(options.keys())[
                list(options.values()).index(value_description)
            ]
        except (AttributeError, ValueError):
            value = value_description
        try:
            value = float(value)
        except ValueError:
            value = value_fallback

        await self.set_register_value(key, value, allow_described=allow_described)


class AguaIOTError(Exception):
    """Exception type for Agua IOT"""

    def __init__(self, message):
        Exception.__init__(self, message)


class AguaIOTUnauthorized(AguaIOTError):
    """Unauthorized"""

    def __init__(self, message):
        super().__init__(message)


class AguaIOTConnectionError(AguaIOTError):
    """Connection error"""

    def __init__(self, message):
        super().__init__(message)


class AguaIOTUpdateError(AguaIOTError):
    """Update error"""

    def __init__(self, message):
        super().__init__(message)


async def update_devices(devices, delay=0):
    """Update the register values of all devices.

    A failing device does not stop the other devices from being updated.
    When every device failed the error is raised, so the coordinator can
    mark the update as failed.
    """
    errors = []
    for index, dev in enumerate(devices):
        if index and delay:
            await asyncio.sleep(delay)
        try:
            await dev.update()
        except AguaIOTUnauthorized:
            # Cloud credentials belong to the entire account.
            raise
        except AguaIOTError as err:
            _LOGGER.debug("Could not update a stove (%s)", type(err).__name__)
            errors.append(err)

    if errors and len(errors) == len(devices):
        raise AguaIOTUpdateError("Failed to update all devices") from errors[0]
