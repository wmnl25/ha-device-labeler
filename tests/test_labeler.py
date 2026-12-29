from base64 import b64decode
from io import BytesIO

import pytest
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.device_labeler.const import DOMAIN
from custom_components.device_labeler.label import Line, qr_fits, render_label

BASE = {"fields": ["name", "mac", "ieee", "model"], "qr": True, "base_url": "https://ha.example.com"}


def png(uri):
    return Image.open(BytesIO(b64decode(uri.split(",")[1])))


async def setup(hass, printer_domain="niimbot", **options):
    assert await async_setup_component(hass, "http", {})
    registry = dr.async_get(hass)
    owner = MockConfigEntry(domain=printer_domain)
    owner.add_to_hass(hass)
    other = MockConfigEntry(domain="mqtt")
    other.add_to_hass(hass)
    printer = registry.async_get_or_create(
        config_entry_id=owner.entry_id, identifiers={(printer_domain, "p")}, name="Printer")
    device = registry.async_get_or_create(
        config_entry_id=other.entry_id, identifiers={("mqtt", "zigbee2mqtt_0x00124b0012345678")},
        name="Sensor café", model="A very long model name that never fits", model_id="TS0201")
    entry = MockConfigEntry(domain=DOMAIN, options={**BASE, "printer": printer.id, **options})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return printer, device, entry


async def call(hass, **data):
    return await hass.services.async_call(DOMAIN, "print", data, blocking=True, return_response=True)


async def test_niimbot(hass):
    printer, device, _ = await setup(hass)
    calls = async_mock_service(hass, "niimbot", "print")
    result = await call(hass, device_id=device.id)
    assert len(calls) == 1
    data = calls[0].data
    assert data["device_id"] in (printer.id, [printer.id])
    assert (data["width"], data["height"], data["rotate"]) == (240, 96, 90)
    assert result["labels"][0]["image"] == data["payload"][0]["url"]
    assert png(data["payload"][0]["url"]).size == (240, 96)


async def test_fichero(hass):
    _, device, _ = await setup(hass, "escpos_printer")
    calls = async_mock_service(hass, "escpos_printer", "print_image")
    await call(hass, device_id=device.id)
    assert png(calls[0].data["image"]).size == (384, 152)


async def test_preview_does_not_print(hass):
    _, device, _ = await setup(hass)
    calls = async_mock_service(hass, "niimbot", "print")
    result = await call(hass, device_id=device.id, preview=True)
    assert not calls and result["labels"][0]["printed"] is False


async def test_unknown_device_prints_nothing(hass):
    _, device, _ = await setup(hass)
    calls = async_mock_service(hass, "niimbot", "print")
    with pytest.raises(ServiceValidationError):
        await call(hass, device_id=[device.id, "nope"])
    assert not calls


async def test_printer_must_be_a_printer(hass):
    _, device, _ = await setup(hass)
    with pytest.raises(ServiceValidationError):
        await call(hass, device_id=device.id, printer=device.id)


async def test_shortener(hass, aioclient_mock, monkeypatch):
    seen = []
    import custom_components.device_labeler as mod
    monkeypatch.setattr(mod, "render_label", lambda lines, qr, size: seen.append((lines, qr)) or b"x")
    _, device, _ = await setup(hass, shortener_url="https://s.example.com/", shortener_token="t")
    aioclient_mock.post("https://s.example.com/api/shorten", json={"shortUrl": "https://s.example.com/Ab2"})
    await call(hass, device_id=device.id, preview=True)
    assert seen[0][1] == "HTTPS://S.EXAMPLE.COM/AB2"
    assert [(l.field, l.text) for l in seen[0][0]][:2] == [
        ("name", "Sensor café"), ("ieee", "0x00124b0012345678")]
    aioclient_mock.clear_requests()
    aioclient_mock.post("https://s.example.com/api/shorten", status=500)
    result = await call(hass, device_id=device.id, preview=True)
    assert result["labels"][0]["warning"] == "shortener_failed"
    assert seen[1][1] == f"https://ha.example.com/config/devices/device/{device.id}"


async def test_flows(hass):
    printer, _, entry = await setup(hass)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    bad = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"printer": printer.id, "fields": [], "qr": False})
    assert bad["errors"] == {"fields": "empty_label"}
    good = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"printer": printer.id, "fields": ["name"], "qr": False})
    assert good["type"] == "create_entry" and entry.options["fields"] == ["name"]
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.config_entries.async_remove(entry.entry_id)
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    done = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"printer": printer.id, "fields": ["name"], "qr": True})
    assert done["type"] == "create_entry"


async def test_script_is_served(hass, hass_client_no_auth):
    await setup(hass)
    client = await hass_client_no_auth()
    response = await client.get("/device_labeler/device-labeler.js")
    assert response.status == 200 and "Label printen" in await response.text()


@pytest.mark.parametrize("size", [(240, 96), (384, 152)])
@pytest.mark.parametrize("count", range(1, 8))
def test_ink_stays_inside(size, count):
    lines = [Line("name", "Heel lange naam " * 5)] * count
    image = Image.open(BytesIO(render_label(lines, "https://ha.example.com/x", size))).convert("L")
    assert image.size == size
    left, top, right, bottom = image.point(lambda v: 255 - v).getbbox()
    assert left >= 2 and top >= 1 and right <= size[0] - 2 and bottom <= size[1] - 1


@pytest.mark.parametrize(("sides", "barcode", "expected", "source"), [
    ((30, 15), "1", (240, 96), "roll"),
    ((12, 40), "1", (320, 96), "roll"),
    ((22, 10), "1", (176, 80), "roll"),
    ((40, 12), "old", (240, 96), "settings"),
    ((None, None), "1", (240, 96), "settings"),
])
async def test_size_follows_roll(hass, sides, barcode, expected, source):
    printer, device, _ = await setup(hass)
    sku = er.async_get(hass).async_get_or_create("sensor", "niimbot", "sku", device_id=printer.id)
    hass.states.async_set(sku.entity_id, "1", {
        "barcode": barcode, "label_width_mm": sides[0], "label_height_mm": sides[1]})
    calls = async_mock_service(hass, "niimbot", "print")
    label = (await call(hass, device_id=device.id))["labels"][0]
    assert png(label["image"]).size == expected == (calls[0].data["width"], calls[0].data["height"])
    assert (label["size_source"], label["width_mm"]) == (source, expected[0] / 8)


async def test_size_settings_and_qr_left_out(hass):
    _, device, _ = await setup(hass, label_length=20, label_height=8)
    label = (await call(hass, device_id=device.id, preview=True))["labels"][0]
    assert png(label["image"]).size == (160, 64)
    assert label["warning"] == "qr_too_big"


def test_qr_fits():
    url = "https://ha.example.com/config/devices/device/" + "a" * 32
    assert qr_fits(url, (240, 96), True)
    assert not qr_fits(url, (120, 96), True)
    assert not qr_fits(url, (240, 64), True)
    assert qr_fits("HTTPS://S.EXAMPLE.COM/AB2CD", (240, 64), True)
