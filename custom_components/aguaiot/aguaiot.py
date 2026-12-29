"""py_agua_iot provides controlling heating devices connected via
the IOT Agua platform of Micronova
"""

import asyncio
import copy
import logging
import time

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

# Raw value returned by the wifi module when a register read fails
READING_ERROR_VALUE = 0x8000

# Offsets at or above this threshold reside in stove EEPROM.
EEPROM_OFFSET_THRESHOLD = 32768

# RAM command registers that must never be suppressed as no-ops.
_COMMAND_REGISTERS = frozenset({"status_managed_get", "allarm_reset_set"})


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
        self.async_client = async_client
        self.http_timeout = http_timeout
        self.buffer_read_timeout = buffer_read_timeout

        # Vendor specific fixes
        self.air_temp_fix = air_temp_fix
        self.language = language
        self.hass = hass
        self.eeprom_limits = eeprom_limits or {}

        if not self.async_client:
            self.async_client = httpx.AsyncClient()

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

    async def register_app_id(self):
        """Register app id with Agua IOT"""

        url = self.api_url + API_PATH_APP_SIGNUP

        payload = {
            "phone_type": "Android",
            "phone_id": self.unique_id,
            "phone_version": "1.0",
            "language": "en",
            "id_app": self.unique_id,
            "push_notification_token": self.unique_id,
            "push_notification_active": False,
        }

        try:
            _LOGGER.debug(
                "POST Register app - HEADERS: %s DATA: %s", self._headers(), payload
            )
            async with self.async_client as client:
                response = await client.post(
                    url,
                    json=payload,
                    headers=self._headers(),
                    follow_redirects=False,
                    timeout=self.http_timeout,
                )
                _LOGGER.debug(
                    "RESPONSE Register app - CODE: %s DATA: %s",
                    response.status_code,
                    response.text,
                )
        except httpx.TransportError as e:
            raise AguaIOTConnectionError(f"Connection error to {url}: {e}")

        if response.status_code != 201:
            _LOGGER.error(
                "Failed to register app id. Code: %s, Response: %s",
                response.status_code,
                response.text,
            )
            raise AguaIOTUnauthorized("Failed to register app id")

        return True

    async def login(self):
        """Authenticate with email and password to Agua IOT"""

        url = self.api_url + API_PATH_LOGIN

        payload = {"email": self.email, "password": self.password}
        extra_headers = {"local": "true", "Authorization": self.unique_id}

        headers = self._headers()
        headers.update(extra_headers)

        if self.login_api_url is not None:
            extra_login_headers = {
                "applicationversion": self.application_version,
                "url": API_PATH_LOGIN.lstrip("/"),
                "userid": "null",
                "aguaid": "null",
            }
            headers.update(extra_login_headers)
            url = self.login_api_url

        try:
            _LOGGER.debug("POST Login - HEADERS: %s DATA: ***", headers)
            async with self.async_client as client:
                response = await client.post(
                    url,
                    json=payload,
                    headers=headers,
                    follow_redirects=False,
                    timeout=self.http_timeout,
                )
                _LOGGER.debug(
                    "RESPONSE Login - CODE: %s DATA: %s",
                    response.status_code,
                    response.text,
                )
        except httpx.TransportError as e:
            raise AguaIOTConnectionError(f"Connection error to {url}: {e}")

        if response.status_code != 200:
            _LOGGER.error(
                "Failed to login. Code: %s, Response: %s",
                response.status_code,
                response.text,
            )
            raise AguaIOTUnauthorized("Failed to login, please check credentials")

        res = response.json()
        self.token = res["token"]
        self.refresh_token = res["refresh_token"]

        claimset = jwt.decode(
            res["token"], options={"verify_signature": False}, algorithms=["none"]
        )
        self.token_expires = claimset.get("exp")

        return True

    async def do_refresh_token(self):
        """Refresh auth token for Agua IOT"""

        url = self.api_url + API_PATH_REFRESH_TOKEN

        payload = {"refresh_token": self.refresh_token}

        try:
            _LOGGER.debug(
                "POST Refresh token - HEADERS: %s DATA: %s", self._headers(), payload
            )
            async with self.async_client as client:
                response = await client.post(
                    url,
                    json=payload,
                    headers=self._headers(),
                    follow_redirects=False,
                    timeout=self.http_timeout,
                )
                _LOGGER.debug(
                    "RESPONSE Refresh token - CODE: %s DATA: %s",
                    response.status_code,
                    response.text,
                )
        except httpx.TransportError as e:
            raise AguaIOTConnectionError(f"Connection error to {url}: {e}")

        if response.status_code != 201:
            _LOGGER.warning("Refresh auth token failed, forcing new login...")
            await self.login()
            return

        res = response.json()
        self.token = res["token"]

        claimset = jwt.decode(
            res["token"], options={"verify_signature": False}, algorithms=["none"]
        )
        self.token_expires = claimset.get("exp")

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

    async def handle_webcall(self, method, url, payload):
        if time.time() > self.token_expires:
            await self.do_refresh_token()

        extra_headers = {"local": "false", "Authorization": self.token}

        headers = self._headers()
        headers.update(extra_headers)

        try:
            _LOGGER.debug("%s %s - HEADERS: %s DATA: %s", method, url, headers, payload)
            if method == "POST":
                async with self.async_client as client:
                    response = await client.post(
                        url,
                        json=payload,
                        headers=headers,
                        follow_redirects=False,
                        timeout=self.http_timeout,
                    )
            else:
                async with self.async_client as client:
                    response = await client.get(
                        url,
                        params=payload,
                        headers=headers,
                        follow_redirects=False,
                        timeout=self.http_timeout,
                    )
            _LOGGER.debug(
                "RESPONSE %s - CODE: %s DATA: %s",
                url,
                response.status_code,
                response.text,
            )
        except httpx.TransportError as e:
            raise AguaIOTConnectionError(f"Connection error to {url}: {e}")

        if response.status_code == 401:
            await self.do_refresh_token()
            return await self.handle_webcall(method, url, payload)
        elif response.status_code != 200:
            _LOGGER.error(
                "Webcall failed. Code: %s, Response: %s",
                response.status_code,
                response.text,
            )
            return False

        return response.json()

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
        if res_req is False:
            raise AguaIOTError("Error while making device buffer read request.")

        async def buffer_read_loop(id_request):
            url = self.api_url + API_PATH_DEVICE_JOB_STATUS + id_request
            sleep_secs = 1
            attempts = 1

            while True:
                await asyncio.sleep(sleep_secs)

                _LOGGER.debug("BUFFER READ (%s) ATTEMPT %s", id_request, attempts)
                res_get = await self.handle_webcall("GET", url, {})
                _LOGGER.debug(
                    "BUFFER READ (%s) STATUS: %s",
                    id_request,
                    res_get.get("jobAnswerStatus"),
                )
                if res_get.get("jobAnswerStatus") != "waiting":
                    return res_get

                sleep_secs += 1
                attempts += 1

        try:
            res = await asyncio.wait_for(
                buffer_read_loop(res_req["idRequest"]),
                self.buffer_read_timeout,
            )
        except TimeoutError:
            raise AguaIOTUpdateError(
                f"Timeout on waiting device buffer read to complete within {self.buffer_read_timeout} seconds."
            )

        if not res:
            raise AguaIOTUpdateError("Error while reading device buffer response.")

        if res.get("jobAnswerStatus") == "completed":
            current_i = 0
            information_dict = {}
            try:
                for item in res["jobAnswerData"]["Items"]:
                    information_dict.update(
                        {item: res["jobAnswerData"]["Values"][current_i]}
                    )
                    current_i = current_i + 1
            except KeyError:
                raise AguaIOTUpdateError("Error in data received from device.")

            return information_dict

        raise AguaIOTUpdateError(
            f"Received unexpected 'jobAnswerStatus' while reading buffers: {res.get('jobAnswerStatus')}"
        )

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

    async def update_mapping(self):
        self.__register_map_dict = await self.__aguaiot._fetch_device_registers_mapping(
            self
        )
        self.__register_aliases = None

    async def update(self):
        raw_data = await self.__aguaiot._fetch_device_information(self)
        self.apply_raw_data(raw_data)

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

    def __register_definition(self, key):
        """Return cached register metadata, falling back to the register map."""
        return self.get_register(key) or self.__register_map_dict.get(key, {})

    def __resolve_value(self, item, value, language=None):
        """Normalize a register value, resolving enc_val descriptions when given a string."""
        if isinstance(value, bool):
            return int(value)
        if not isinstance(value, str):
            return value

        text = value.strip()
        if not text:
            raise ValueError(f"Empty value for register '{item}'")

        text_upper = text.upper()
        options = self.get_register_value_options(item, language)
        for opt_val, desc in options.items():
            if str(desc).strip().upper() == text_upper:
                return opt_val

        reg = self.__register_definition(item)
        if "enc_val" in reg:
            for lang in ("ENG", None):
                for entry in reg["enc_val"]:
                    if lang is not None and entry.get("lang") != lang:
                        continue
                    if str(entry.get("description", "")).strip().upper() == text_upper:
                        return entry["value"]

        try:
            num = float(text)
        except ValueError as err:
            raise ValueError(f"Invalid value '{value}' for register '{item}'") from err
        return int(num) if num.is_integer() else num

    def __is_described_value(self, item, value) -> bool:
        """Return True when the register map describes the value.

        Uses the same language as the offered fan modes, so a value is only
        accepted when it is also offered.
        """
        return float(value) in {
            float(option) for option in self.get_register_value_options(item)
        }

    def __is_noop_write(self, key, prepared_value) -> bool:
        """Return True when a cached config/EEPROM register already holds prepared_value.

        RAM command registers (such as status_managed_get or allarm_reset_set) and
        unread/errored registers are never treated as no-ops.
        """
        reg = self.get_register(key)
        if not reg:
            return False
        current_raw = reg.get("value_raw")
        if current_raw is None or reg.get("value") is None:
            return False
        if key in _COMMAND_REGISTERS or canonical_key(key) in _COMMAND_REGISTERS:
            return False

        offset = reg.get("offset")
        is_eeprom = bool(reg.get("is_eeprom")) or (
            offset is not None and int(offset) >= EEPROM_OFFSET_THRESHOLD
        )
        if not (is_eeprom or reg.get("reg_type") == "SET"):
            return False

        mask = int(reg.get("mask", 0xFFFF))
        try:
            return int(current_raw) == (int(prepared_value) & mask)
        except (TypeError, ValueError):
            return False

    def __prepare_value_for_writing(
        self, item, value, limit_value_raw=False, allow_described: bool = False
    ):
        """Return the raw value to write for a register value.

        With allow_described, a value outside the register limits is accepted
        when the register map describes it. Some register maps describe a
        value, such as 0 for off, that their limits exclude.
        """
        if item not in self.__register_map_dict:
            raise AguaIOTError(f"Unknown register: {item}")

        value = self.__resolve_value(item, value)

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
        reg = self.__register_definition(key)
        if "enc_val" in reg:
            lang = language if language else self.__aguaiot.language
            if lang not in self.get_register_value_options_languages(key):
                lang = "ENG"

            return {
                item["value"]: item["description"]
                for item in reg.get("enc_val")
                if item["lang"] == lang
            }
        return {}

    def get_register_value_options_languages(self, key):
        reg = self.__register_definition(key)
        if "enc_val" in reg:
            return {item["lang"] for item in reg.get("enc_val")}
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

    async def set_register_values(
        self,
        items,
        limit_value_raw=False,
        allow_described: bool = False,
        skip_unchanged: bool = False,
    ) -> bool:
        prepared_items = {}
        for key, raw_value in items.items():
            if raw_value is None:
                raise AguaIOTError(f"Error while trying to set '{key}' to None")
            prepared_value = self.__prepare_value_for_writing(
                key,
                raw_value,
                limit_value_raw=limit_value_raw,
                allow_described=allow_described,
            )
            if skip_unchanged and self.__is_noop_write(key, prepared_value):
                _LOGGER.debug(
                    "Skipping no-op write for register '%s' (already raw=%s)",
                    key,
                    prepared_value,
                )
                continue
            prepared_items[key] = prepared_value

        if not prepared_items:
            _LOGGER.debug(
                "Skipping write request: all registers already at target values"
            )
            return False

        try:
            await self.__request_writing(prepared_items)
        except AguaIOTError as err:
            raise AguaIOTError(
                f"Error while trying to set: items={prepared_items} ({err})"
            ) from err
        return True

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
        except AguaIOTError as e:
            _LOGGER.error("Failed to update device '%s': %s", dev.name, e)
            errors.append(e)

    if errors and len(errors) == len(devices):
        raise AguaIOTUpdateError(
            "Failed to update all devices: " + ", ".join(str(error) for error in errors)
        )
