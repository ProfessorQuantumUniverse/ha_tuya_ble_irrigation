"""Set up the integration in a real Home Assistant instance with a fake lamp."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")


from pytest_homeassistant_custom_component.common import MockConfigEntry
from homeassistant.helpers import entity_registry as er

from .test_fixes import _dj_lamp
from custom_components.tuya_ble.const import DPCode


async def test_dj_lamp_sets_up_and_writes_state(hass, caplog):
    status = {
        DPCode.SWITCH_LED: True,
        DPCode.WORK_MODE: 0,
        DPCode.BRIGHT_VALUE_V2: 1000,
        DPCode.TEMP_VALUE_V2: 1000,
    }
    fake = _dj_lamp(status)
    fake.initialize = AsyncMock()
    fake.update = AsyncMock()
    fake.stop = AsyncMock()
    for name in (
        "register_connected_callback",
        "register_callback",
        "register_disconnected_callback",
    ):
        setattr(fake, name, MagicMock(return_value=lambda: None))
    fake.set_ble_device_and_advertisement_data = MagicMock()
    fake.rssi = -50

    entry = MockConfigEntry(
        domain="tuya_ble",
        data={"address": fake.address},
        title="RGBCCT 8002",
        options={},
    )
    entry.add_to_hass(hass)
    hass.config.components.update({"bluetooth_adapters", "tuya", "bluetooth"})
    with patch(
        "custom_components.tuya_ble.bluetooth.async_ble_device_from_address",
        return_value=object(),
    ), patch(
        "custom_components.tuya_ble.bluetooth.async_register_callback",
        return_value=lambda: None,
    ), patch(
        "custom_components.tuya_ble.TuyaBLEDevice", return_value=fake
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    lights = [
        e
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.domain == "light"
    ]
    assert [e.entity_id for e in lights] == ["light.rgbcct_8002_ddeeff"]
    coordinator = hass.data["tuya_ble"][entry.entry_id].coordinator
    coordinator._disconnected = False
    for e in lights:
        hass.data["light"].get_entity(e.entity_id).async_write_ha_state()
    state = hass.states.get(lights[0].entity_id)
    assert state.state == "on"
    assert state.attributes["color_mode"] == "color_temp"
    assert state.attributes["color_temp_kelvin"] == 6535
    assert "sets invalid" not in caplog.text and "wrong domain" not in caplog.text
    assert await hass.config_entries.async_unload(entry.entry_id)
