# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog],
and this project adheres to [Semantic Versioning].

## [0.3.2] - 2026-12-06

### Fixed

- Lights: colour temperature used the mired properties removed in Home Assistant 2026.1, so lights with a temperature DP failed on every state update. Kelvin values are now mapped directly to the device range.
- Lights: BRIGHTNESS was reported together with COLOR_TEMP/HS, which Home Assistant 2026.12 rejects. `color_mode` now always returns a supported mode, and the enum work mode received over BLE (an index) is correctly recognised as "white".
- Lights: RGB-encoded colour strings (`rrggbbhhhhssvv`) are written and read on the correct 0-255 scale.
- Lights: phantom light entities are no longer created for DPs the device does not have, and lights get proper names instead of all being named after the device.
- Product overrides (`update_mapping`, `values_overrides`, `values_defaults`) were applied incorrectly or crashed.
- Enum commands work when the DP is only in `status_range`, and unknown values are no longer sent as `None`.
- Entities no longer force a `sensor.` entity_id on other platforms (breaks in HA 2027.5).
- Options flow: uses `OptionsFlow`, new Tuya credentials are actually used, and changing options reloads the entry.
- Stored credentials without a DP specification are refreshed from the Tuya cloud.
- Number values are rounded instead of truncated, cover tilt is clamped to 0-100.
- Removed duplicated cloud specification requests, duplicated light methods and a dead `hfgdqhho` number mapping.
- Replaced the deprecated `CONCENTRATION_PARTS_PER_MILLION` constant.

### Added

- Tests (`tests/`), runnable with `pytest`.

## [0.3.0] - 2025-04-01

Integrate multiple community maintained forks (#1)
As a result, the following are available.

- Add 'mknd4lci'
- Add 'riecov42'
- Add 'jtmspro'
- Add 'hfgdqhho'
- Add 'fnlw6npo'
- Add 'qycalacn'
- Add 'jjqi2syk'
- Add '4pbr8eig'
- Add 'sfkzq'
- Add 'nxquc5lb'
- Add Lights support


## [0.2.0] - 2025-02-01

- Add support for kg family and model bs3ubslo

## [0.1.0] - 2023-04-22

- Initial release


## [0.1.1] - 2023-04-26

### Added

- Added new product_id for Fingerbot Plus (#1)

### Fixed

- Fixed problem in options flow.

### Changed

- Updated strings.json


## [0.1.2] - 2023-04-26

### Changed

- Changed a way to obtain device credentials from Tuya IOT cloud, possible fix to (#2)

## [0.1.4] - 2023-04-30

### Added

- Added support of CUBETOUCH 1s, thanks @damiano75
- Added new product_ids for Fingerbot.
- Added new product_ids for Fingerbot Plus.
- First attempt to support Smart Lock device.

### Fixed

- Fixed possible disconnect of BLE device.

## [0.1.5] - 2023-06-01

### Added

- Added new product_ids for Fingerbot.
- Added event "fingerbot_button_pressed" which is fired on Fingerbot Plus touch button press.
- First attempt to add support of climate entity.

## [0.1.6] - 2023-06-01

### Added

- Added new product_ids for Fingerbot and Fingerbot Plus.

### Changed

- Updated sources to conform Python 3.11

## [0.1.7] - 2023-06-01

### Added

- Added new product_ids.
- Added full support of BLE TRV provided by @forabi
- Added support of programming mode for Fingerbot Plus, thanks @redphx for information.

### Changed

- Improved connection stability.

## [0.1.8] - 2023-07-09

### Added

- Added support of 'Irrigation computer', thanks to @SanMiggel.
- Added new product_ids for Smart locks, thanks to @drewpo28.

### Changed

- Connection to the device is postponed now. Previously some out of range device might prevents HA from fully booting.
- Improved connection stability.


## [0.2.0] - 2024-03-21

### Added

- Add sfkzq/nxquc5lb device

### Changed

- Update readme (forked from)

### Fixed

- fix: Compatibility with HA 2024.1
- Fix deprecated

## [0.2.1] - 2025-03-26

### Added

- Add ggq/hfgdqhho device

### Fixed

- fix: Compatibility with HA 2025.3
- Fix deprecated

## [0.2.2] - 2025-04-16

### Fixed

- Fix deprecated with Home assistant 2025.4.2

### Update

- Update README about device support

## [0.2.3] - 2025-04-25

### Added

- Add ggq/fnlw6npo device
- Add jtmspro/ebd5e0uauqx0vfsp device
