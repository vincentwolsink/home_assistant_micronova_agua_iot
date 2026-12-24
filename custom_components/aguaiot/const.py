"""Agua IOT constants."""

from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntityDescription,
)
from homeassistant.components.button import ButtonEntityDescription
from homeassistant.components.climate import (
    ClimateEntityDescription,
)
from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntityDescription,
)
from homeassistant.components.select import SelectEntityDescription
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.components.switch import (
    SwitchDeviceClass,
    SwitchEntityDescription,
)
from homeassistant.const import (
    REVOLUTIONS_PER_MINUTE,
    EntityCategory,
    Platform,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
)


@dataclass
class AguaIOTBinarySensorEntityDescription(BinarySensorEntityDescription):
    force_enabled: bool = False
    hybrid_only: bool = False
    icon_on: str | None = None


@dataclass
class AguaIOTSensorEntityDescription(SensorEntityDescription):
    force_enabled: bool = False
    hybrid_only: bool = False
    hybrid_exclude: bool = False
    raw_value: bool = False


@dataclass
class AguaIOTNumberEntityDescription(NumberEntityDescription):
    force_enabled: bool = False
    hybrid_only: bool = False
    hybrid_exclude: bool = False


@dataclass
class AguaIOTButtonEntityDescription(ButtonEntityDescription):
    sync_clock: bool = False
    pellet_load: bool = False


@dataclass
class AguaIOTCanalizationEntityDescription(ClimateEntityDescription):
    key_temp_set: str | None = None
    key_temp_get: str | None = None
    key_vent_set: str | None = None
    key_enable: str | None = None


DOMAIN = "aguaiot"
CONF_API_URL = "api_url"
CONF_CUSTOMER_CODE = "customer_code"
CONF_LOGIN_API_URL = "login_api_url"
CONF_UUID = "uuid"
CONF_ENDPOINT = "endpoint"
CONF_BRAND_ID = "brand_id"
CONF_BRAND = "brand"
CONF_LANGUAGE = "language"
CONF_AIR_TEMP_FIX = "air_temp_fix"
CONF_FAN_MODES_FIX = "fan_modes_fix"
CONF_DEVICE_FIXES = "device_fixes"
CONF_UPDATE_INTERVAL = "update_interval"
CONF_FAILURE_THRESHOLD = "failure_threshold"
DEFAULT_FAILURE_THRESHOLD = 3
CONF_HTTP_TIMEOUT = "http_timeout"
CONF_BUFFER_READ_TIMEOUT = "buffer_read_timeout"
CONF_CONNECTION_MODE = "connection_mode"
CONF_MQTT_SETTINGS = "mqtt_settings"
CONF_BLE_BOOTSTRAP_DEVICES = "ble_bootstrap_devices"
CONF_BLE_SERVICE_UUID = "ble_service_uuid"
CONF_BLE_CHAR_UUID = "ble_char_uuid"

CONNECTION_MODE_CLOUD = "connection_cloud"
CONNECTION_MODE_BLUETOOTH = "connection_bluetooth"
CONNECTION_MODE_LOCAL_MQTT = "connection_local_mqtt"

# Naming variants such as temp_air2_get are found by the register aliases.
AIR_VARIANTS = ["air", "air_palm"]
WATER_VARIANTS = ["water", "water_boiler", "water_puffer", "h2o", "h2o_mandata"]

MODE_WOOD = "Wood"
MODE_PELLETS = "Pellet"

CLOCK_REGISTERS = (
    "clock_hour_set",
    "clock_minute_set",
    "calendar_day_set",
    "calendar_month_set",
    "calendar_year_set",
)

STATUS_OFF = [
    "OFF",
    "FINAL CLEANING",
    "CLEANING FINAL",
    "FINAL CLEAN",
    "STOP",
    "SHUT OFF",
    "0",
    "6",
]
STATUS_IDLE = [
    "ECO STOP",
    "STANDBY",
    "STAND BY",
    "STAND-BY",
    "ALARM",
    "ALLARM",
    "MEMORY ALARM",
    "ALARM MEMORY",
    "ALARM MEM.",
    "MEM.ALM",
    "MEM. ALARM",
    "MEM-ALARM",
    "M. ALLARM",
    "7",
    "8",
    "9",
]

PLATFORMS = [
    Platform.CLIMATE,
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.BUTTON,
]

ENDPOINTS = {
    "Alfapalm": {
        CONF_CUSTOMER_CODE: "862148",
        CONF_API_URL: "https://alfaplam.agua-iot.com",
    },
    "APP-O BIOEN": {
        CONF_CUSTOMER_CODE: "289982",
        CONF_API_URL: "https://unical.agua-iot.com",
    },
    "Boreal Home": {
        CONF_CUSTOMER_CODE: "173118",
        CONF_API_URL: "https://boreal.agua-iot.com",
    },
    "Bronpi Home": {
        CONF_CUSTOMER_CODE: "164873",
        CONF_API_URL: "https://bronpi.agua-iot.com",
    },
    "Darwin Evolution": {
        CONF_CUSTOMER_CODE: "475219",
        CONF_API_URL: "https://cola.agua-iot.com",
    },
    "Easy Connect": {
        CONF_CUSTOMER_CODE: "354924",
        CONF_API_URL: "https://remote.mcz.it",
    },
    "Easy Connect Plus": {
        CONF_CUSTOMER_CODE: "746318",
        CONF_API_URL: "https://remote.mcz.it",
    },
    "Easy Connect Poêle": {
        CONF_CUSTOMER_CODE: "354925",
        CONF_API_URL: "https://remote.mcz.it",
    },
    "EK Home (Edilkamin)": {
        CONF_CUSTOMER_CODE: "315792",
        CONF_API_URL: "https://iot-01.edilkamin.com",
        CONF_BRAND_ID: "1",
    },
    "Elcofire Pellet Home": {
        CONF_CUSTOMER_CODE: "132679",
        CONF_API_URL: "https://elcofire.agua-iot.com",
    },
    "Elfire Wifi": {
        CONF_CUSTOMER_CODE: "402762",
        CONF_API_URL: "https://elfire.agua-iot.com",
    },
    "EOSS Wifi": {
        CONF_CUSTOMER_CODE: "326495",
        CONF_API_URL: "https://solartecnik.agua-iot.com",
    },
    "EvaCalòr - PuntoFuoco": {
        CONF_CUSTOMER_CODE: "635987",
        CONF_API_URL: "https://evastampaggi.agua-iot.com",
    },
    "Fontana Forni": {
        CONF_CUSTOMER_CODE: "505912",
        CONF_API_URL: "https://fontanaforni.agua-iot.com",
    },
    "Fonte Flamme contrôle 1": {
        CONF_CUSTOMER_CODE: "848324",
        CONF_API_URL: "https://fonteflame.agua-iot.com",
    },
    "Globe-fire": {
        CONF_CUSTOMER_CODE: "634876",
        CONF_API_URL: "https://globefire.agua-iot.com",
    },
    "GO HEAT": {
        CONF_CUSTOMER_CODE: "859435",
        CONF_API_URL: "https://amg.agua-iot.com",
    },
    "Hotomatic": {
        CONF_CUSTOMER_CODE: "015142",
        CONF_API_URL: "https://stufepelletitalia.agua-iot.com",
        CONF_BRAND_ID: "2",
    },
    "Jolly Mec Wi Fi": {
        CONF_CUSTOMER_CODE: "732584",
        CONF_API_URL: "https://jollymec.agua-iot.com",
    },
    "Karmek Wifi": {
        CONF_CUSTOMER_CODE: "403873",
        CONF_API_URL: "https://karmekone.agua-iot.com",
    },
    "Klover Home": {
        CONF_CUSTOMER_CODE: "143789",
        CONF_API_URL: "https://klover.agua-iot.com",
    },
    "LAMINOX Remote Control (2.0)": {
        CONF_CUSTOMER_CODE: "352678",
        CONF_API_URL: "https://laminox.agua-iot.com",
    },
    "Lorflam Home": {
        CONF_CUSTOMER_CODE: "121567",
        CONF_API_URL: "https://lorflam.agua-iot.com",
    },
    "Moretti design": {
        CONF_CUSTOMER_CODE: "624813",
        CONF_API_URL: "https://moretti.agua-iot.com",
    },
    "My Corisit": {
        CONF_CUSTOMER_CODE: "101427",
        CONF_API_URL: "https://mycorisit.agua-iot.com",
    },
    "MyPiazzetta": {
        CONF_CUSTOMER_CODE: "458632",
        CONF_API_URL: "https://piazzetta.agua-iot.com",
        CONF_LOGIN_API_URL: "https://piazzetta-iot.app2cloud.it/api/bridge/endpoint/",
    },
    "MySuperior": {
        CONF_CUSTOMER_CODE: "458632",
        CONF_API_URL: "https://piazzetta.agua-iot.com",
        CONF_LOGIN_API_URL: "https://piazzetta-iot.app2cloud.it/api/bridge/endpoint/",
        CONF_BRAND_ID: "2",
        CONF_BRAND: "superior",
    },
    "Nina": {
        CONF_CUSTOMER_CODE: "999999",
        CONF_API_URL: "https://micronova.agua-iot.com",
    },
    "Nobis-Fi": {
        CONF_CUSTOMER_CODE: "700700",
        CONF_API_URL: "https://nobis.agua-iot.com",
    },
    "Nordic Fire 2.0": {
        CONF_CUSTOMER_CODE: "132678",
        CONF_API_URL: "https://nordicfire.agua-iot.com",
    },
    "Ravelli Wi-Fi": {
        CONF_CUSTOMER_CODE: "953712",
        CONF_API_URL: "https://ravelli.agua-iot.com",
    },
    "Stufe a pellet Italia": {
        CONF_CUSTOMER_CODE: "015142",
        CONF_API_URL: "https://stufepelletitalia.agua-iot.com",
    },
    "Thermoflux": {
        CONF_CUSTOMER_CODE: "391278",
        CONF_API_URL: "https://thermoflux.agua-iot.com",
    },
    "Total Control 3.0 (Extraflame)": {
        CONF_CUSTOMER_CODE: "195764",
        CONF_API_URL: "https://extraflame.agua-iot.com/",
    },
    "TS Smart": {
        CONF_CUSTOMER_CODE: "046629",
        CONF_API_URL: "https://timsistem.agua-iot.com",
    },
    "TurboFonte": {
        CONF_CUSTOMER_CODE: "354924",
        CONF_API_URL: "https://remote.mcz.it",
        CONF_BRAND_ID: "2",
        CONF_BRAND: "turbofonte",
    },
    "Wi-Phire": {
        CONF_CUSTOMER_CODE: "521228",
        CONF_API_URL: "https://lineavz.agua-iot.com",
    },
}

BINARY_SENSORS = (
    AguaIOTBinarySensorEntityDescription(
        key="ris_pellet_ris_get",
        name="Pellet Level Low",
        icon="mdi:fire",
        icon_on="mdi:fire-alert",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    AguaIOTBinarySensorEntityDescription(
        key="ris_pellet_empty_get",
        name="Pellet Hopper Empty",
        icon="mdi:fire",
        icon_on="mdi:fire-alert",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    AguaIOTBinarySensorEntityDescription(
        key="pellet_reserve_get",
        name="Pellet Level Low",
        icon="mdi:fire",
        icon_on="mdi:fire-alert",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    AguaIOTBinarySensorEntityDescription(
        key="popup_riserva_wood_get",
        name="Wood Reserve",
        icon="mdi:fire",
        icon_on="mdi:fire-alert",
        device_class=BinarySensorDeviceClass.PROBLEM,
        force_enabled=True,
    ),
    AguaIOTBinarySensorEntityDescription(
        key="popup_pellet_empty_get",
        name="Pellet Empty",
        icon="mdi:fire",
        icon_on="mdi:fire-alert",
        device_class=BinarySensorDeviceClass.PROBLEM,
        force_enabled=True,
    ),
    AguaIOTBinarySensorEntityDescription(
        key="popup_pellet_open_get",
        name="Pellet Hopper Open",
        icon="mdi:storage-tank-outline",
        icon_on="mdi:storage-tank",
        device_class=BinarySensorDeviceClass.OPENING,
        force_enabled=True,
    ),
    AguaIOTBinarySensorEntityDescription(
        key="popup_door_open_get",
        name="Door Open",
        icon="mdi:door-closed",
        icon_on="mdi:door-open",
        device_class=BinarySensorDeviceClass.DOOR,
        force_enabled=True,
    ),
    AguaIOTBinarySensorEntityDescription(
        key="popup_pa_get",
        name="Pressure Sensor Fault",
        icon="mdi:gauge",
        icon_on="mdi:gauge-empty",
        device_class=BinarySensorDeviceClass.PROBLEM,
        force_enabled=True,
    ),
    AguaIOTBinarySensorEntityDescription(
        key="popup_tcj_get",
        name="Thermocouple J Fault",
        icon="mdi:thermometer",
        icon_on="mdi:thermometer-alert",
        device_class=BinarySensorDeviceClass.PROBLEM,
        force_enabled=True,
    ),
    AguaIOTBinarySensorEntityDescription(
        key="popup_tck_get",
        name="Thermocouple K Fault",
        icon="mdi:thermometer",
        icon_on="mdi:thermometer-alert",
        device_class=BinarySensorDeviceClass.PROBLEM,
        force_enabled=True,
    ),
    AguaIOTBinarySensorEntityDescription(
        key="popup_boiler_fault_get",
        name="Boiler Fault",
        icon="mdi:water-boiler",
        icon_on="mdi:water-boiler-alert",
        device_class=BinarySensorDeviceClass.PROBLEM,
        force_enabled=True,
    ),
    AguaIOTBinarySensorEntityDescription(
        key="popup_pufferh_fault_get",
        name="Puffer Fault",
        icon="mdi:storage-tank-outline",
        icon_on="mdi:alert",
        device_class=BinarySensorDeviceClass.PROBLEM,
        force_enabled=True,
    ),
    AguaIOTBinarySensorEntityDescription(
        key="popup_water_fault_get",
        name="Water Fault",
        icon="mdi:water",
        icon_on="mdi:water-alert",
        device_class=BinarySensorDeviceClass.PROBLEM,
        force_enabled=True,
    ),
    AguaIOTBinarySensorEntityDescription(
        key="popup_pwmp_fault_get",
        name="Pump Fault",
        icon="mdi:pump",
        icon_on="mdi:pump-off",
        device_class=BinarySensorDeviceClass.PROBLEM,
        force_enabled=True,
    ),
    AguaIOTBinarySensorEntityDescription(
        key="popup_brazier_clr_get",
        name="Brazier Cleaning",
        icon="mdi:broom",
        icon_on="mdi:alert",
        device_class=BinarySensorDeviceClass.PROBLEM,
        force_enabled=True,
    ),
    AguaIOTBinarySensorEntityDescription(
        key="thermostat_contact_get",
        name="External Thermostat",
        icon="mdi:electric-switch",
        icon_on="mdi:electric-switch-closed",
    ),
    AguaIOTBinarySensorEntityDescription(
        key="thermostat_contact_rear_get",
        name="External Thermostat Rear",
        icon="mdi:electric-switch",
        icon_on="mdi:electric-switch-closed",
    ),
    AguaIOTBinarySensorEntityDescription(
        key="ext_puffertherm_get",
        name="External Puffer Thermostat",
        icon="mdi:electric-switch",
        icon_on="mdi:electric-switch-closed",
    ),
    AguaIOTBinarySensorEntityDescription(
        key="ext_boiltherm_get",
        name="External Boiler Thermostat",
        icon="mdi:electric-switch",
        icon_on="mdi:electric-switch-closed",
    ),
    AguaIOTBinarySensorEntityDescription(
        key="flussostat_group_get",
        name="Flow Switch",
        icon="mdi:water-pump-off",
        icon_on="mdi:water-pump",
    ),
)

SENSORS = (
    # The enable register follows the stove state (only enabled while it is off)
    AguaIOTSensorEntityDescription(
        key="load_pellet_get",
        name="Pellet Load Remaining",
        icon="mdi:timer-sand",
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        force_enabled=True,
        raw_value=True,
    ),
    AguaIOTSensorEntityDescription(
        key="status_get",
        name="Status",
        icon="mdi:fire",
        native_unit_of_measurement=None,
        state_class=None,
        device_class=SensorDeviceClass.ENUM,
    ),
    AguaIOTSensorEntityDescription(
        key="alarms_get",
        name="Alarm",
        icon="mdi:alert-outline",
        native_unit_of_measurement=None,
        state_class=None,
        device_class=SensorDeviceClass.ENUM,
        force_enabled=True,
    ),
    AguaIOTSensorEntityDescription(
        key="real_power_get",
        name="Real Power",
        icon="mdi:gauge",
        native_unit_of_measurement=None,
        state_class=SensorStateClass.MEASUREMENT,
        force_enabled=True,
        raw_value=True,
        hybrid_exclude=True,
    ),
    AguaIOTSensorEntityDescription(
        key="real_power_get",
        name="Real Pellet Power",
        icon="mdi:gauge",
        native_unit_of_measurement=None,
        state_class=SensorStateClass.MEASUREMENT,
        force_enabled=True,
        raw_value=True,
        hybrid_only=True,
    ),
    AguaIOTSensorEntityDescription(
        key="real_power_wood_get",
        name="Real Wood Power",
        icon="mdi:gauge",
        native_unit_of_measurement=None,
        state_class=SensorStateClass.MEASUREMENT,
        force_enabled=True,
        hybrid_only=True,
        raw_value=True,
    ),
    AguaIOTSensorEntityDescription(
        key="vent_front2_get",
        name="Real Vent Front",
        icon="mdi:fan",
        native_unit_of_measurement=None,
        state_class=None,
        device_class=SensorDeviceClass.ENUM,
    ),
    AguaIOTSensorEntityDescription(
        key="vent_rear2_get",
        name="Real Vent Rear",
        icon="mdi:fan",
        native_unit_of_measurement=None,
        state_class=None,
        device_class=SensorDeviceClass.ENUM,
    ),
    AguaIOTSensorEntityDescription(
        key="type_combustible_get",
        name="Fuel",
        icon="mdi:gas-burner",
        native_unit_of_measurement=None,
        state_class=None,
        device_class=SensorDeviceClass.ENUM,
    ),
    AguaIOTSensorEntityDescription(
        key="pres_h2o_get",
        name="Water Pressure",
        native_unit_of_measurement=UnitOfPressure.BAR,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.PRESSURE,
    ),
    AguaIOTSensorEntityDescription(
        key="press_water_get",
        name="Water Pressure",
        native_unit_of_measurement=UnitOfPressure.BAR,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.PRESSURE,
    ),
    AguaIOTSensorEntityDescription(
        key="pascal_get",
        name="Brazier Pressure",
        native_unit_of_measurement=UnitOfPressure.PA,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.PRESSURE,
    ),
    AguaIOTSensorEntityDescription(
        key="giri_estrattore_get",
        name="Extractor Fan",
        icon="mdi:fan",
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=None,
    ),
    AguaIOTSensorEntityDescription(
        key="pomp_h2o_get",
        name="Water Pump",
        icon="mdi:pump",
        native_unit_of_measurement=None,
        state_class=None,
        device_class=None,
    ),
    # Temperature sensors
    AguaIOTSensorEntityDescription(
        key="temp_gas_flue_get",
        name="Smoke Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_probe_k_get",
        name="Flame Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_air_get",
        name="Air Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_air2_get",
        name="Air Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_air3_get",
        name="Air Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_air_palm_get",
        name="Remote Air Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_rear2_get",
        name="Vent Rear Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_front2_get",
        name="Vent Front Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_water_get",
        name="Water Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_water_boiler_get",
        name="Boiler Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_water_puffer_get",
        name="Puffer Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_h2o_mandata_get",
        name="Water Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_h2o_get",
        name="Water Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_legna_get",
        name="Wood Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="sonda_1_temp_get",
        name="Wireless Probe Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="pellet_level_get",
        name="Pellet Level",
        native_unit_of_measurement="%",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:percent",
    ),
    AguaIOTSensorEntityDescription(
        key="p_quality_p12_get",
        name="Pellet Quality",
        icon="mdi:quality-high",
        native_unit_of_measurement=None,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=None,
    ),
    AguaIOTSensorEntityDescription(
        key="c_quality_p12_get",
        name="Combustion Quality",
        icon="mdi:fire-circle",
        native_unit_of_measurement=None,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=None,
    ),
    AguaIOTSensorEntityDescription(
        key="ore_lavoro_tot_get",
        name="Total Hours",
        icon="mdi:clock-outline",
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        device_class=SensorDeviceClass.DURATION,
    ),
    AguaIOTSensorEntityDescription(
        key="ore_lavoro_par_get",
        name="Partial Hours",
        icon="mdi:clock-outline",
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        device_class=SensorDeviceClass.DURATION,
    ),
    AguaIOTSensorEntityDescription(
        key="ore_service_get",
        name="Service Hours",
        icon="mdi:wrench-clock",
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        device_class=SensorDeviceClass.DURATION,
    ),
    AguaIOTSensorEntityDescription(
        key="ore_service_soglia_get",
        name="Threshold Service Hours",
        icon="mdi:wrench-clock",
        native_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
    ),
    AguaIOTSensorEntityDescription(
        key="accensioni_get",
        name="Ignitions",
        icon="mdi:fire-circle",
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_h2o_boiler2_get",
        name="Boiler Temperature",
        icon="mdi:water-boiler",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_h2o_puffer_h_get",
        name="Puffer Temperature High",
        icon="mdi:storage-tank",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="temp_h2o_puffer_l_get",
        name="Puffer Temperature Low",
        icon="mdi:storage-tank-outline",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
    ),
    AguaIOTSensorEntityDescription(
        key="vie_3_get",
        name="Three-way Valve",
        icon="mdi:valve",
        native_unit_of_measurement=None,
        state_class=None,
        device_class=SensorDeviceClass.ENUM,
    ),
    AguaIOTSensorEntityDescription(
        key="season_get",
        name="Season",
        icon="mdi:sun-snowflake-variant",
        native_unit_of_measurement=None,
        state_class=None,
        device_class=SensorDeviceClass.ENUM,
    ),
)

SWITCHES = (
    SwitchEntityDescription(
        key="natural_mode_manual_set",
        name="Natural Mode",
        icon="mdi:fan-off",
        device_class=SwitchDeviceClass.SWITCH,
    ),
    SwitchEntityDescription(
        key="standby_set",
        name="Standby",
        icon="mdi:power-standby",
        device_class=SwitchDeviceClass.SWITCH,
    ),
    SwitchEntityDescription(
        key="fun_auto_set",
        name="Auto Mode",
        icon="mdi:fan-auto",
        device_class=SwitchDeviceClass.SWITCH,
    ),
    SwitchEntityDescription(
        key="fun_pwf_set",
        name="Powerful Mode",
        icon="mdi:speedometer",
        device_class=SwitchDeviceClass.SWITCH,
    ),
    SwitchEntityDescription(
        key="eco_stop_set",
        name="ECO Stop",
        icon="mdi:leaf-off",
        device_class=SwitchDeviceClass.SWITCH,
    ),
    SwitchEntityDescription(
        key="sleep_mode_set",
        name="Sleep Mode",
        icon="mdi:sleep",
        device_class=SwitchDeviceClass.SWITCH,
        entity_category=EntityCategory.CONFIG,
    ),
)

BUTTONS = (
    AguaIOTButtonEntityDescription(
        key="allarm_reset_set",
        name="Reset Alarm",
        icon="mdi:alarm-light-off-outline",
    ),
    AguaIOTButtonEntityDescription(
        key="load_pellet_set",
        name="Load Pellets",
        icon="mdi:tray-arrow-down",
        pellet_load=True,
    ),
    AguaIOTButtonEntityDescription(
        key="sync_clock",
        name="Sync Clock",
        icon="mdi:clock-check-outline",
        sync_clock=True,
        entity_category=EntityCategory.CONFIG,
    ),
)

# Seconds the "Load Pellets" button runs the auger. Only kept in Home Assistant,
# the button writes it to load_pellet_set.
PELLET_LOAD_DEFAULT_DURATION = 60
# The remote control loads for 200 seconds, while the register map of the cloud
# limits load_pellet_set to 100.
PELLET_LOAD_MAX_DURATION = 200
# Written together with load_pellet_set, like the remote control does
PELLET_LOAD_MODE_REGISTERS = {"stpr_set", "toutp_set"}
# Seconds between the start of the load and the write of stpr_set
PELLET_LOAD_MODE_DELAY = 3
# Seconds after the end of the load before stpr_set is checked
PELLET_LOAD_STOP_MARGIN = 3
PELLET_LOAD_CHECK_ATTEMPTS = 5
PELLET_LOAD_CHECK_INTERVAL = 2
PELLET_LOAD_STOP = AguaIOTButtonEntityDescription(
    key="load_pellet_stop",
    name="Stop Loading Pellets",
    icon="mdi:stop-circle-outline",
)
PELLET_LOAD_DURATION = AguaIOTNumberEntityDescription(
    key="load_pellet_duration",
    name="Pellet Load Duration",
    icon="mdi:timer-cog-outline",
    native_step=1,
    native_min_value=1,
    native_unit_of_measurement=UnitOfTime.SECONDS,
    device_class=NumberDeviceClass.DURATION,
    entity_category=EntityCategory.CONFIG,
)

NUMBERS = (
    AguaIOTNumberEntityDescription(
        key="es_air_start_set",
        name="Energy Saving Start",
        native_step=1,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
    ),
    AguaIOTNumberEntityDescription(
        key="es_air_stop_set",
        name="Energy Saving Stop",
        native_step=1,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
    ),
    AguaIOTNumberEntityDescription(
        key="power_set",
        name="Power",
        icon="mdi:fire",
        native_step=1,
        force_enabled=True,
        hybrid_exclude=True,
    ),
    AguaIOTNumberEntityDescription(
        key="power_set",
        name="Pellet Power",
        icon="mdi:fire",
        native_step=1,
        force_enabled=True,
        hybrid_only=True,
    ),
    AguaIOTNumberEntityDescription(
        key="power_wood_set",
        name="Wood Power",
        icon="mdi:fire",
        native_step=1,
        hybrid_only=True,
    ),
    AguaIOTNumberEntityDescription(
        key="eco_temp_stop",
        name="ECO Stop Time",
        native_step=1,
        native_unit_of_measurement="min",
        native_min_value=0,
        native_max_value=30,
        force_enabled=True,
    ),
    AguaIOTNumberEntityDescription(
        key="p_quality_p12_set",
        name="Pellet Quality",
        icon="mdi:quality-high",
        native_step=1,
    ),
    AguaIOTNumberEntityDescription(
        key="c_quality_p12_set",
        name="Combustion Quality",
        icon="mdi:fire-circle",
        native_step=1,
    ),
    AguaIOTNumberEntityDescription(
        key="temp_h2o_boiler_set",
        name="Boiler Setpoint",
        icon="mdi:water-boiler",
        native_step=1,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
    ),
    AguaIOTNumberEntityDescription(
        key="temp_water_boiler_set",
        name="Boiler Setpoint",
        icon="mdi:water-boiler",
        native_step=1,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
    ),
    AguaIOTNumberEntityDescription(
        key="temp_h2o_puffer_set",
        name="Puffer Setpoint",
        icon="mdi:storage-tank",
        native_step=1,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
    ),
    AguaIOTNumberEntityDescription(
        key="temp_water_puffer_set",
        name="Puffer Setpoint",
        icon="mdi:storage-tank",
        native_step=1,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=NumberDeviceClass.TEMPERATURE,
    ),
)

CLIMATE_CANALIZATIONS = (
    AguaIOTCanalizationEntityDescription(
        name="Multifire {id}",
        key=r"multifire_(?P<id>\d+)(_\d+)?_set",
        icon="mdi:fan",
    ),
    AguaIOTCanalizationEntityDescription(
        name="Canalization {id}",
        key=r"canalization_(?P<id>[a-zA-Z0-9]+)_set",
        key_enable="canalization_{id}_enable",
        key_temp_set="canalization_{id}_temp_air_set",
        key_temp_get="canalization_{id}_temp_air_get",
        key_vent_set="canalization_{id}_vent_set",
        icon="mdi:fan",
    ),
    AguaIOTCanalizationEntityDescription(
        name="Canalization Single",
        key=r"canalization_single_vent_set",
        icon="mdi:fan",
    ),
    AguaIOTCanalizationEntityDescription(
        name="Vent {id}",
        key=r"vent_(?P<id>(front|rear))_set",
        key_enable="vent_{id}_enable",
        key_temp_set="temp_{id}_set",
        key_temp_get="temp_{id}_get",
        icon="mdi:fan",
    ),
    AguaIOTCanalizationEntityDescription(
        name="Vent {id}",
        key=r"vent_(?!(front|rear))(?P<id>\w+)_set",
        key_temp_set="temp_{id}_set",
        key_temp_get="temp_{id}_get",
        icon="mdi:fan",
    ),
    AguaIOTCanalizationEntityDescription(
        name="Sweet Air",
        key="vent_front_sweetair_set",
        icon="mdi:fan",
    ),
    AguaIOTCanalizationEntityDescription(
        name="Sweet Air {id}",
        key=r"sweetair_(?P<id>\d+)(_\d+)?_set",
        icon="mdi:fan",
    ),
)

SELECTS = (
    SelectEntityDescription(
        key="fan_mode_set",
        name="Fan Mode",
        icon="mdi:fan",
    ),
    SelectEntityDescription(
        key="fan2_mode_set",
        name="Fan Mode",
        icon="mdi:fan",
    ),
    SelectEntityDescription(
        key="season_set",
        name="Season",
        icon="mdi:sun-snowflake-variant",
        entity_category=EntityCategory.CONFIG,
    ),
)
