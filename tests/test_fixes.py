"""Regression tests for bugs found during the HA 2026.12 review."""

from __future__ import annotations

import asyncio
import dataclasses
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from homeassistant.helpers.entity import EntityDescription

from custom_components.tuya_ble import base, cloud, config_flow, devices, light
from custom_components.tuya_ble import _async_update_listener
from custom_components.tuya_ble.const import DPCode, DPType, WorkMode
from custom_components.tuya_ble.tuya_ble.tuya_ble import (
    TuyaBLEDataPointType,
    TuyaBLEDevice,
    TuyaBLEDeviceFunction,
)


def _func(code, dp_id, dptype, values):
    return TuyaBLEDeviceFunction(code=code, dp_id=dp_id, type=dptype, values=values)


def _fake_device(function=None, status_range=None, status=None):
    return SimpleNamespace(
        function=function or {},
        status_range=status_range or {},
        status=status or {},
    )


def _light(device, **attrs) -> light.TuyaBLELight:
    entity = object.__new__(light.TuyaBLELight)
    entity._device = device
    entity.entity_description = light.TuyaLightEntityDescription(key=DPCode.SWITCH_LED)
    for key, value in attrs.items():
        setattr(entity, key, value)
    return entity


TEMP = base.IntegerTypeData(DPCode.TEMP_VALUE, min=0, max=1000, scale=0, step=1)


# 1. Colour temperature must work without the removed mired properties


def test_color_temp_kelvin_maps_device_range_to_kelvin():
    entity = _light(_fake_device(status={DPCode.TEMP_VALUE: 1000}), _color_temp=TEMP)
    assert entity.color_temp_kelvin == entity.max_color_temp_kelvin
    entity._device.status[DPCode.TEMP_VALUE] = 0
    assert entity.color_temp_kelvin == entity.min_color_temp_kelvin


def test_turn_on_with_kelvin_sends_device_range_value():
    entity = _light(_fake_device(), _color_temp=TEMP)
    sent = []
    entity._send_command = sent.extend

    entity.turn_on(color_temp_kelvin=entity.max_color_temp_kelvin)
    assert {"code": DPCode.TEMP_VALUE, "value": 1000} in sent

    sent.clear()
    entity.turn_on(color_temp_kelvin=entity.min_color_temp_kelvin)
    assert {"code": DPCode.TEMP_VALUE, "value": 0} in sent


# Enum DPs arrive over BLE as an index, not as the string name


def test_color_mode_is_color_temp_when_work_mode_index_is_white():
    work_mode = _func(
        DPCode.WORK_MODE, 2, "Enum", {"range": ["white", "colour", "scene", "music"]}
    )
    device = _fake_device(
        function={DPCode.WORK_MODE: work_mode},
        status={DPCode.WORK_MODE: 0},
    )
    entity = _light(
        device,
        _color_temp=TEMP,
        _color_mode_dpcode=DPCode.WORK_MODE,
        _color_data_dpcode=DPCode.COLOUR_DATA,
        _attr_supported_color_modes={light.ColorMode.COLOR_TEMP, light.ColorMode.HS},
    )
    assert entity.color_mode == light.ColorMode.COLOR_TEMP

    device.status[DPCode.WORK_MODE] = 1
    assert entity.color_mode == light.ColorMode.HS


# 2. Entities must not force a `sensor.` entity_id on other platforms


def test_entity_does_not_force_sensor_entity_id():
    device = SimpleNamespace(
        category="dj",
        product_id="fr2ztrki",
        address="AA:BB:CC:DD:EE:FF",
        name="lamp",
        hardware_version="1",
        product_model="m",
        device_version="1",
        protocol_version="3",
        device_id="dev1",
    )
    entity = devices.TuyaBLEEntity(
        MagicMock(), MagicMock(), device, None, EntityDescription(key="switch_led")
    )
    assert entity.entity_id is None


# 3. update_mapping merges product overrides into the category descriptions


def test_update_mapping_merges_overrides_per_description():
    cat = (
        light.TuyaLightEntityDescription(
            key=DPCode.SWITCH_LED,
            brightness=DPCode.BRIGHT_VALUE,
            function=[{"code": "a", "dp_id": 1, "type": "Boolean", "values": {}}],
        ),
        light.TuyaLightEntityDescription(key=DPCode.SWITCH_1),
    )
    overrides = (
        light.TuyaLightEntityDescription(
            key="",
            color_temp=DPCode.TEMP_VALUE,
            function=[{"code": "b", "dp_id": 2, "type": "Boolean", "values": {}}],
            values_overrides={DPCode.WORK_MODE: {"range": ["white"]}},
        ),
        light.TuyaLightEntityDescription(key=""),
    )

    result = light.update_mapping(cat, overrides)

    assert [d.key for d in result] == [DPCode.SWITCH_LED, DPCode.SWITCH_1]
    first = result[0]
    assert first.brightness == DPCode.BRIGHT_VALUE
    assert first.color_temp == DPCode.TEMP_VALUE
    assert [f["code"] for f in first.function] == ["a", "b"]
    assert first.values_overrides == {DPCode.WORK_MODE: {"range": ["white"]}}
    # The category table itself must stay untouched
    assert [f["code"] for f in cat[0].function] == ["a"]


def test_product_override_enum_ranges_are_ordered_lists():
    for products in light.ProductsMapping.values():
        for descs in products.values():
            for desc in descs:
                for values in (desc.values_overrides or {}).values():
                    if "range" in values:
                        assert isinstance(values["range"], list)


# Device.update_description applies overrides and defaults


def _device_with(function=None, status_range=None):
    device = object.__new__(TuyaBLEDevice)
    device._function = function or {}
    device._status_range = status_range or {}
    return device


def test_update_description_applies_values_overrides():
    device = _device_with(
        {"work_mode": _func("work_mode", 2, "Enum", {"range": ["x"]})}
    )
    desc = light.TuyaLightEntityDescription(
        key="", values_overrides={"work_mode": {"range": ["white", "colour"]}}
    )
    device.update_description(desc)
    assert device.function["work_mode"].values == {"range": ["white", "colour"]}


def test_update_description_applies_values_defaults_only_when_empty():
    device = _device_with(
        {
            "a": _func("a", 1, "Integer", None),
            "b": _func("b", 2, "Integer", {"min": 5}),
        }
    )
    desc = light.TuyaLightEntityDescription(
        key="", values_defaults={"a": {"min": 1}, "b": {"min": 1}}
    )
    device.update_description(desc)
    assert device.function["a"].values == {"min": 1}
    assert device.function["b"].values == {"min": 5}


def test_update_description_accepts_status_range_without_function():
    device = _device_with()
    desc = light.TuyaLightEntityDescription(
        key="",
        status_range=[{"code": "s", "dp_id": 3, "type": "Integer", "values": {}}],
    )
    device.update_description(desc)
    assert "s" in device.status_range


def test_update_description_accepts_function_without_status_range():
    device = _device_with()
    desc = light.TuyaLightEntityDescription(
        key="", function=[{"code": "f", "dp_id": 3, "type": "Integer", "values": {}}]
    )
    device.update_description(desc)
    assert "f" in device.function


# 4. Enum commands


def _entity_for_commands(device):
    entity = object.__new__(devices.TuyaBLEEntity)
    entity._device = device
    sent = []
    entity.send_dp_value = lambda code, dp_type, value: sent.append(
        (code, dp_type, value)
    )
    return entity, sent


def test_enum_command_uses_status_range_when_no_function():
    wm = _func("work_mode", 2, "Enum", {"range": ["white", "colour"]})
    entity, sent = _entity_for_commands(_fake_device(status_range={"work_mode": wm}))
    entity._send_command([{"code": "work_mode", "value": "colour"}])
    assert sent == [("work_mode", TuyaBLEDataPointType.DT_ENUM, 1)]


def test_enum_command_with_unknown_value_is_not_sent():
    wm = _func("work_mode", 2, "Enum", {"range": ["white", "colour"]})
    entity, sent = _entity_for_commands(_fake_device(function={"work_mode": wm}))
    entity._send_command([{"code": "work_mode", "value": "disco"}])
    assert sent == []


# 5. IntegerTypeData.from_dict


def test_integer_type_from_dict():
    data = base.IntegerTypeData.from_dict(
        DPCode.TEMP_VALUE, {"min": 0, "max": 1000, "scale": 0, "step": 1}
    )
    assert (data.min, data.max, data.step) == (0, 1000, 1)
    assert base.IntegerTypeData.from_dict(DPCode.TEMP_VALUE, None) is None


# 7. Options flow must not use the phased-out base class


def test_options_flow_does_not_use_deprecated_base():
    from homeassistant.config_entries import OptionsFlow, OptionsFlowWithConfigEntry

    assert issubclass(config_flow.TuyaBLEOptionsFlow, OptionsFlow)
    assert not issubclass(config_flow.TuyaBLEOptionsFlow, OptionsFlowWithConfigEntry)
    flow = config_flow.TuyaBLEConfigFlow.async_get_options_flow(MagicMock())
    assert isinstance(flow, config_flow.TuyaBLEOptionsFlow)


# 8. Changing options (e.g. new Tuya credentials) must reload the entry


def test_options_update_reloads_entry():
    hass = MagicMock()
    hass.config_entries.async_reload = AsyncMock()
    hass.data = {"tuya_ble": {"e1": SimpleNamespace(title="same")}}
    entry = SimpleNamespace(entry_id="e1", title="same")
    asyncio.run(_async_update_listener(hass, entry))
    hass.config_entries.async_reload.assert_awaited_once_with("e1")


# 9. Cloud: device specification is requested once per device


def test_cloud_requests_specification_once_per_device():
    calls = []

    def api_get(url):
        calls.append(url)
        if url.endswith("/devices"):
            return {"result": [{"id": "dev1", "uuid": "u"}]}
        if "factory-infos" in url:
            return {"result": [{"mac": "aabbccddeeff"}]}
        return {"result": {"functions": [], "status": []}}

    api = SimpleNamespace(get=api_get, token_info=SimpleNamespace(uid="uid"))

    async def executor(func, *args):
        return func(*args)

    manager = cloud.HASSTuyaBLEDeviceManager(
        SimpleNamespace(async_add_executor_job=executor), {}
    )
    item = cloud.TuyaCloudCacheItem(api, {}, {})
    asyncio.run(manager._fill_cache_item(item))
    spec_calls = [u for u in calls if "specification" in u]
    assert len(spec_calls) == 1


# 10. No deprecated HA constants are used


def test_no_deprecated_constants_used(caplog):
    import importlib

    from custom_components.tuya_ble import number, sensor

    caplog.set_level(logging.WARNING)
    importlib.reload(number)
    importlib.reload(sensor)
    assert "deprecated constant" not in caplog.text


# End-to-end: a dj RGBCCT lamp builds and reports its state without errors


def _dj_lamp(status):
    spec = {
        DPCode.SWITCH_LED: ("Boolean", 20, {}),
        DPCode.WORK_MODE: (
            "Enum",
            21,
            {"range": ["white", "colour", "scene", "music"]},
        ),
        DPCode.BRIGHT_VALUE_V2: (
            "Integer",
            22,
            {"min": 10, "max": 1000, "scale": 0, "step": 1},
        ),
        DPCode.TEMP_VALUE_V2: (
            "Integer",
            23,
            {"min": 0, "max": 1000, "scale": 0, "step": 1},
        ),
        DPCode.COLOUR_DATA_V2: (
            "Json",
            24,
            {
                "h": {"min": 0, "scale": 0, "unit": "", "max": 360, "step": 1},
                "s": {"min": 0, "scale": 0, "unit": "", "max": 1000, "step": 1},
                "v": {"min": 0, "scale": 0, "unit": "", "max": 1000, "step": 1},
            },
        ),
    }
    function = {
        code: _func(code, dp_id, dptype, values)
        for code, (dptype, dp_id, values) in spec.items()
    }
    return SimpleNamespace(
        function=function,
        status_range=dict(function),
        status=status,
        update_description=lambda description: None,
        category="dj",
        product_id="fr2ztrki",
        address="AA:BB:CC:DD:EE:FF",
        name="RGBCCT 8002",
        hardware_version="1",
        product_model="",
        device_version="1",
        protocol_version="3",
        device_id="bfcff2oolxnv5tpe",
    )


@pytest.mark.parametrize(
    ("status", "expected_mode"),
    [
        (
            {
                DPCode.SWITCH_LED: True,
                DPCode.WORK_MODE: 0,
                DPCode.BRIGHT_VALUE_V2: 500,
                DPCode.TEMP_VALUE_V2: 0,
            },
            light.ColorMode.COLOR_TEMP,
        ),
        (
            {
                DPCode.SWITCH_LED: True,
                DPCode.WORK_MODE: 1,
                DPCode.COLOUR_DATA_V2: "007803e803e8",
            },
            light.ColorMode.HS,
        ),
    ],
)
def test_dj_lamp_reports_state(status, expected_mode):
    device = _dj_lamp(status)
    desc = light.get_mapping_by_device(device)[0]
    entity = light.TuyaBLELight(MagicMock(), MagicMock(), device, None, desc)

    assert entity.supported_color_modes == {
        light.ColorMode.COLOR_TEMP,
        light.ColorMode.HS,
    }
    attrs = {**entity.capability_attributes, **entity.state_attributes}
    assert attrs["color_mode"] == expected_mode
    if expected_mode == light.ColorMode.COLOR_TEMP:
        assert attrs["color_temp_kelvin"] == entity.min_color_temp_kelvin
    else:
        assert attrs["hs_color"] == (120.0, 100.0)


# ---- Findings from the code review -------------------------------------


def test_light_entities_are_not_all_named_after_the_device():
    assert "_attr_name" not in vars(light.TuyaBLELight)


def test_light_translation_keys_have_english_names():
    import json
    from pathlib import Path

    root = Path(light.__file__).parent
    keys = {
        d.translation_key
        for descs in light.LIGHTS.values()
        for d in descs
        if d.translation_key
    }
    for fname in ("strings.json", "translations/en.json"):
        names = json.loads((root / fname).read_text())["entity"].get("light", {})
        assert keys <= names.keys(), fname


def test_color_mode_is_always_a_supported_mode():
    # `fs` style light: work_mode + colour temperature, no colour data
    device = _fake_device(status={DPCode.WORK_MODE: 1})
    entity = _light(
        device,
        _color_temp=TEMP,
        _color_mode_dpcode=DPCode.WORK_MODE,
        _attr_supported_color_modes={light.ColorMode.COLOR_TEMP},
    )
    assert entity.color_mode == light.ColorMode.COLOR_TEMP

    # brightness + colour, white mode, no colour temperature DP
    entity = _light(
        _fake_device(status={DPCode.WORK_MODE: "white"}),
        _brightness=base.IntegerTypeData(DPCode.BRIGHT_VALUE, 10, 1000, 0, 1),
        _color_mode_dpcode=DPCode.WORK_MODE,
        _color_data_dpcode=DPCode.COLOUR_DATA,
        _attr_supported_color_modes={light.ColorMode.HS},
    )
    assert entity.color_mode == light.ColorMode.HS


def _rgb_light(status):
    return _light(
        _fake_device(status=status),
        _color_data_dpcode=DPCode.COLOUR_DATA,
        _color_data_type=light.DEFAULT_COLOR_TYPE_DATA_V2,
        _attr_supported_color_modes={light.ColorMode.HS},
    )


def test_rgb_encoded_colour_is_written_in_14_hex_chars():
    entity = _rgb_light({DPCode.COLOUR_DATA: "ff00000000ffff"})
    sent = []
    entity._send_command = sent.extend
    entity.turn_on(hs_color=(0, 100), brightness=255)
    colour = next(c["value"] for c in sent if c["code"] == DPCode.COLOUR_DATA)
    assert colour == "ff00000000ffff"


def test_rgb_encoded_colour_is_read_on_its_own_scale():
    entity = _rgb_light({DPCode.COLOUR_DATA: "00ff000078ff80"})
    assert entity.hs_color == (120.0, 100.0)
    assert entity.brightness == 128


@pytest.mark.parametrize(("raw", "expected"), [("{}", {}), ("", None)])
def test_device_function_values_string_is_always_parsed(raw, expected):
    func = _func("bright_value", 3, "Integer", raw)
    assert func.values == expected


def test_values_defaults_apply_to_empty_cloud_values():
    device = _device_with({"bright_value": _func("bright_value", 3, "Integer", "{}")})
    desc = light.TuyaLightEntityDescription(
        key="", values_defaults={"bright_value": {"min": 10, "max": 1000}}
    )
    device.update_description(desc)
    assert device.function["bright_value"].values == {"min": 10, "max": 1000}


def test_integer_type_from_json_without_range_is_none():
    assert base.IntegerTypeData.from_json(DPCode.BRIGHT_VALUE, {}) is None
    assert base.IntegerTypeData.from_json(DPCode.BRIGHT_VALUE, "{}") is None


def test_enum_type_from_json_accepts_parsed_dict():
    data = base.EnumTypeData.from_json(
        DPCode.WORK_MODE, {"range": ["white", "colour"], "unit": ""}
    )
    assert data.range == ["white", "colour"]


def test_number_value_is_rounded_not_truncated():
    from custom_components.tuya_ble import number

    entity = object.__new__(number.TuyaBLENumber)
    entity._mapping = SimpleNamespace(setter=None, coefficient=100, dp_id=5)
    created = []
    datapoints = SimpleNamespace(
        get_or_create=lambda dp_id, dp_type, value: created.append(value) or None
    )
    entity._device = SimpleNamespace(datapoints=datapoints)
    entity.set_native_value(0.29)
    assert created == [29]


def test_options_flow_uses_the_new_credentials():
    from homeassistant.config_entries import ConfigEntry  # noqa: F401

    seen = {}

    class FakeManager:
        def __init__(self):
            self.data = {"access_id": "old"}

        async def _login(self, data, add_to_cache):
            return {"success": True}

        async def get_device_credentials(self, address, force_update, save_data):
            seen["access_id"] = self.data.get("access_id")
            return object()

    manager = FakeManager()
    flow = config_flow.TuyaBLEOptionsFlow()
    flow.hass = SimpleNamespace(
        data={"tuya_ble": {"e1": SimpleNamespace(manager=manager)}}
    )
    entry = SimpleNamespace(
        entry_id="e1", title="t", data={"address": "AA"}, options={}
    )
    type(flow).config_entry = property(lambda self: entry)
    flow.async_create_entry = lambda title, data: {"data": data}
    try:
        user_input = {
            "country_code": config_flow.TUYA_COUNTRIES[0].name,
            "access_id": "new",
            "access_secret": "s",
            "username": "u",
            "password": "p",
        }
        asyncio.run(flow.async_step_login(user_input))
    finally:
        del type(flow).config_entry
    assert seen["access_id"] == "new"


def test_stored_credentials_without_specification_are_refreshed():
    stored = {
        "uuid": "u",
        "local_key": "k",
        "device_id": "d",
        "category": "dj",
        "product_id": "p",
        "device_name": "n",
        "product_name": "pn",
        "product_model": "pm",
    }
    manager = cloud.HASSTuyaBLEDeviceManager(SimpleNamespace(), dict(stored))
    refreshed = {**stored, "functions": [{"code": "switch_led"}], "status_range": []}

    async def fake_refresh(address):
        return refreshed

    manager._refresh_credentials = fake_refresh
    result = asyncio.run(manager.get_device_credentials("AA"))
    assert result.functions == [{"code": "switch_led"}]


def test_stored_credentials_are_kept_when_refresh_fails():
    stored = {
        "uuid": "u",
        "local_key": "k",
        "device_id": "d",
        "category": "dj",
        "product_id": "p",
        "device_name": "n",
        "product_name": "pn",
        "product_model": "pm",
    }
    manager = cloud.HASSTuyaBLEDeviceManager(SimpleNamespace(), dict(stored))

    async def fake_refresh(address):
        return None

    manager._refresh_credentials = fake_refresh
    result = asyncio.run(manager.get_device_credentials("AA"))
    assert result.local_key == "k"


def test_only_lights_whose_switch_dp_exists_are_created():
    device = _dj_lamp({})
    hass = MagicMock()
    hass.data = {
        "tuya_ble": {
            "e1": SimpleNamespace(device=device, coordinator=MagicMock(), product=None)
        }
    }
    added = []
    asyncio.run(
        light.async_setup_entry(hass, SimpleNamespace(entry_id="e1"), added.extend)
    )
    assert [e.entity_description.key for e in added] == [DPCode.SWITCH_LED]
