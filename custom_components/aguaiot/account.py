"""Identity of a vendor account, independent of stored credentials."""

import hashlib
import json
from collections.abc import Mapping
from typing import Any

from homeassistant.const import CONF_EMAIL

from .const import (
    CONF_API_URL,
    CONF_BRAND,
    CONF_BRAND_ID,
    CONF_CUSTOMER_CODE,
    CONF_LOGIN_API_URL,
)


def account_unique_id(data: Mapping[str, Any]) -> str:
    """Identify accounts on a shared API without storing email in the ID."""
    identity = (
        data[CONF_EMAIL].strip().casefold(),
        data[CONF_API_URL].rstrip("/"),
        str(data.get(CONF_CUSTOMER_CODE) or ""),
        str(data.get(CONF_BRAND_ID) or ""),
        str(data.get(CONF_BRAND) or ""),
        (data.get(CONF_LOGIN_API_URL) or "").rstrip("/"),
    )
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()
