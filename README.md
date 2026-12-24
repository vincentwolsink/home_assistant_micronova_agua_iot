# Micronova Agua IOT

[![GitHub Release][releases-shield]][releases]
[![Maintainer][maintainer-shield]][maintainer]
[![HACS Custom][hacs-shield]][hacs-url]

Home Assistant integration for controlling heating devices (pellet stoves) connected via the Agua IOT platform of Micronova.

Supports the following vendors (mobile apps):
* Alfaplam
* APP-O BIOEN
* Boreal Home
* Bronpi Home
* Darwin Evolution
* Easy Connect
* Easy Connect Plus
* Easy Connect Poêle
* EK Home (Edilkamin)
* Elcofire Pellet Home
* Elfire Wifi
* EOSS WIFI
* EvaCalòr - PuntoFuoco
* Fontana Forni
* Fonte Flamme contrôle 1
* Globe-fire
* GO HEAT
* Hotomatic
* Jolly Mec Wi Fi
* Karmek Wifi
* Klover Home
* LAMINOX Remote Control (2.0)
* Lorflam Home
* Moretti design
* My Corisit
* MyPiazzetta
* MySuperior
* Nina
* Nobis-Fi
* Nordic Fire 2.0
* Ravelli Wi-Fi
* Stufe a pellet Italia
* Thermoflux
* Total Control 3.0 (Extraflame)
* TS Smart
* Wi-Phire

Vendor apps **NOT** compatible (using a different platform or abstraction layer):
* Ravelli Smart Wi-Fi
* Total Control 2.0/1.x

## Screenshots
<img width="671" alt="micronova_screenshot1" src="https://github.com/vincentwolsink/home_assistant_micronova_agua_iot/assets/1639734/4c646550-637d-4e20-bc64-a6977bfee3af">
<img width="330" alt="micronova_screenshot3" src="https://github.com/vincentwolsink/home_assistant_micronova_agua_iot/assets/1639734/3a06b135-eaee-4ff2-94e4-c3da268fb7a9">

## Installation

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=vincentwolsink&repository=home_assistant_micronova_agua_iot&category=integration)

Or folow these steps:
1. Install the plugin via Marketplace: Micronova Agua IOT
2. Add the integration through the home assistant configuration flow

## Loading pellets

Stoves with the `load_pellet_set` register (for example Jolly Mec) get a **Load Pellets** button, which runs the auger to refill it after the hopper ran empty. **Stop Loading Pellets** ends the load early. Both are only available while the stove is off. **Pellet Load Duration** sets the length of the load in seconds and **Pellet Load Remaining** shows the countdown.

The pellets fall into the brazier. Always empty it before starting the stove, and do not press the button from an automation.

## EEPROM protection

Some stove settings are stored in EEPROM memory, which has a limited number of write cycles. Repeatedly writing those settings can eventually wear out the controller's memory. To reduce that risk, the integration limits how many EEPROM write commands it sends to each stove per day. This applies to cloud, Bluetooth, and local MQTT alike.

The default limit is 20 attempts per day per stove and resets at local midnight. It can be changed in the integration options. A diagnostic sensor, **EEPROM Writes (today)**, shows the current count. See [EEPROM protection](docs/EEPROM.md) for what is counted, failure handling, and settings.

## Local Bluetooth mode

This integration includes an experimental `Bluetooth` connection mode for Micronova stoves equipped with a local BLE module (for example the Micronova / Navel `T009_*` module seen by Home Assistant).

You can enable this mode via the integration options after setup.

For more information see [BLUETOOTH](docs/BLUETOOTH.md).

## Local Wi-Fi MQTT mode (advanced)

This integration supports local control for Micronova stoves equipped with a Navel 2.0 Wi-Fi module.

Connect through Home Assistant MQTT or configure one shared MQTT endpoint for all stoves. See [local MQTT setup](docs/LOCAL_MQTT.md) for connection and DNS settings.

## Credits

Some parts of the code are based on [py-agua-iot](https://github.com/fredericvl/py-agua-iot)

## Related

For local stove control with custom hardware on the stove bus, take a look at one of these projects.
* https://esphome.io/components/micronova.html
* https://github.com/eni23/micronova-controller
* https://github.com/fabrizioromanelli/Pellet-Stove-Control
* https://github.com/philibertc/micronova_controller
* https://github.com/Shad107/OpenXtraflame

[releases-shield]: https://img.shields.io/github/v/release/vincentwolsink/home_assistant_micronova_agua_iot.svg?style=for-the-badge
[releases]: https://github.com/vincentwolsink/home_assistant_micronova_agua_iot/releases
[maintainer-shield]: https://img.shields.io/badge/maintainer-vincentwolsink-blue.svg?style=for-the-badge
[maintainer]: https://github.com/vincentwolsink
[hacs-shield]: https://img.shields.io/badge/HACS-Default-41BDF5.svg?style=for-the-badge
[hacs-url]: https://github.com/vincentwolsink/home_assistant_micronova_agua_iot
