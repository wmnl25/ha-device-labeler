import asyncio
import sys
from base64 import b64decode
from contextlib import asynccontextmanager
from io import BytesIO
from types import ModuleType, SimpleNamespace

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.device_labeler.const import DOMAIN
from custom_components.device_labeler.label import Line, _wrap_name, qr_fits, render_label

BASE = {"fields": ["name", "mac", "ieee", "model"], "qr": True, "base_url": "https://ha.example.com"}

SECTIONS = {"niimbot": {}, "escpos": {}, "links": {"shortener_token": "t"}}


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
        flow["flow_id"], {"printer": printer.id, "fields": [], "qr": False, **SECTIONS})
    assert bad["errors"] == {"fields": "empty_label"}
    bad = await hass.config_entries.options.async_configure(flow["flow_id"], {
        "printer": printer.id, "fields": ["name"], "qr": False, **SECTIONS,
        "links": {"shortener_url": "https://s.example.com"}})
    assert bad["errors"] == {"base": "token_required"}
    links = next(field for key, field in bad["data_schema"].schema.items() if key == "links")
    shown = {str(key): key.description for key in links.schema.schema}
    assert shown["shortener_url"] == {"suggested_value": "https://s.example.com"}
    good = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"printer": printer.id, "fields": ["name"], "qr": False, **SECTIONS})
    assert good["type"] == "create_entry" and entry.options["fields"] == ["name"]
    assert entry.options["label_length"] == 30 and "niimbot" not in entry.options
    assert entry.options["shortener_token"] == "t"
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.config_entries.async_remove(entry.entry_id)
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    done = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"printer": printer.id, "fields": ["name"], "qr": True, **SECTIONS})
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


@pytest.fixture
def escpos(monkeypatch):
    """Stand-in for the parts of the ESC/POS integration that stickers use."""
    sent = []

    class Link:
        status = b"\x00"
        fail_query = fail_write = 0

        async def query(self, command, accepts):
            if Link.fail_query:
                Link.fail_query -= 1
                raise TimeoutError
            assert accepts(self.status)
            return self.status

        async def write(self, data):
            sent.append(data)
            if Link.fail_write:
                raise OSError

        async def request(self, command, accepts, timeout):
            sent.append(command)
            assert accepts(b"OK")

    @asynccontextmanager
    async def open_ble_printer(hass, mac, timeout, profile):
        assert (mac, profile) == ("AA:BB:CC:DD:EE:FF", "profile")
        yield Link()

    base = "custom_components.escpos_printer"
    for name in (base, base + ".capabilities", base + ".printer"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    profiles = ModuleType("p")
    profiles.get_ble_profiles = lambda: {"luckprinter_384": "profile"}
    transport = ModuleType("t")
    transport.BLE_ERRORS, transport.open_ble_printer = (OSError, TimeoutError), open_ble_printer
    monkeypatch.setitem(sys.modules, base + ".capabilities.ble_profiles", profiles)
    monkeypatch.setitem(sys.modules, base + ".printer.ble_transport", transport)
    return SimpleNamespace(sent=sent, link=Link)


async def sticker_setup(hass):
    printer, device, _ = await setup(
        hass, "escpos_printer", fichero_paper="stickers", fichero_height=15)
    owner = hass.config_entries.async_entries("escpos_printer")[0]
    hass.config_entries.async_update_entry(
        owner, data={"ble_profile": "luckprinter_384", "bt_mac": "AA:BB:CC:DD:EE:FF"})
    owner.runtime_data = SimpleNamespace(adapter=SimpleNamespace(_lock=asyncio.Lock()))
    return device


async def test_stickers(hass, escpos):
    device = await sticker_setup(hass)
    label = (await call(hass, device_id=device.id))["labels"][0]
    picture = escpos.sent.pop(4)
    assert [item.hex() for item in escpos.sent] == [
        "10ff8400", "10fff103", "00" * 12, "1f1151", "1d0c", "1f1150", "10fff145"]
    assert picture[:8].hex() == "1d76300030007800" and len(picture) == 8 + 48 * 120
    black = png(label["image"]).convert("L").histogram()[0]
    assert sum(byte.bit_count() for byte in picture[8:]) == black > 0


async def test_stickers_paper_out(hass, escpos):
    device = await sticker_setup(hass)
    escpos.link.status = b"\x04"
    with pytest.raises(HomeAssistantError):
        await call(hass, device_id=device.id)
    assert not escpos.sent


def test_long_name_wraps():
    lines = [Line("name", "Temperatuursensor café zolder"), Line("ieee", "0x1")]
    wrapped = _wrap_name(lines, 150, 96)
    assert [line.text for line in wrapped] == ["Temperatuursensor", "café zolder", "0x1"]
    short = [Line("name", "Lamp hal"), Line("ieee", "0x1")]
    assert _wrap_name(short, 150, 96) == short


async def test_stickers_reconnect_only_before_printing(hass, escpos, monkeypatch):
    monkeypatch.setattr("custom_components.device_labeler.stickers._ATTEMPTS", 2)
    device = await sticker_setup(hass)
    escpos.link.fail_query = 1
    await call(hass, device_id=device.id)
    assert len(escpos.sent) == 8
    escpos.sent.clear()
    escpos.link.fail_write = 1
    with pytest.raises(HomeAssistantError):
        await call(hass, device_id=device.id)
    assert len(escpos.sent) == 1


@pytest.mark.parametrize(("head", "dpi", "direction", "roll", "expected", "rotate"), [
    (96, 203, "left", (30, 15), (240, 96), 90),
    (142, 300, "left", (40, 12), (472, 142), 90),
    (384, 203, "top", (50, 30), (384, 240), 0),
    (567, 300, "top", (50, 30), (567, 354), 0),
    (384, 203, "top", (40, 60), (480, 320), 90),
])
async def test_niimbot_models(hass, head, dpi, direction, roll, expected, rotate):
    printer, device, _ = await setup(hass)
    owner = hass.config_entries.async_entries("niimbot")[0]
    meta = {"printheadPixels": head, "dpi": dpi, "printDirection": SimpleNamespace(value=direction)}
    owner.runtime_data = SimpleNamespace(device=SimpleNamespace(get_model_meta=lambda: meta))
    sku = er.async_get(hass).async_get_or_create("sensor", "niimbot", "sku", device_id=printer.id)
    hass.states.async_set(sku.entity_id, "1", {
        "barcode": "1", "label_width_mm": roll[0], "label_height_mm": roll[1]})
    calls = async_mock_service(hass, "niimbot", "print")
    label = (await call(hass, device_id=device.id))["labels"][0]
    data = calls[0].data
    assert (data["width"], data["height"]) == expected == png(label["image"]).size
    assert data["rotate"] == rotate and not label["warning"]


@pytest.mark.parametrize(("profile", "size"), [("luckjingle_l2", (576, 228)), (None, (384, 152))])
async def test_escpos_models(hass, profile, size):
    _, device, _ = await setup(hass, "escpos_printer")
    owner = hass.config_entries.async_entries("escpos_printer")[0]
    hass.config_entries.async_update_entry(owner, data={"ble_profile": profile})
    label = (await call(hass, device_id=device.id, preview=True))["labels"][0]
    assert png(label["image"]).size == size and label["width_mm"] == 48
    hass.config_entries.async_update_entry(owner, data={"ble_profile": "fichero_label_d11s"})
    with pytest.raises(ServiceValidationError):
        await call(hass, device_id=device.id)


async def test_last_label_and_new_title(hass):
    _, device, entry = await setup(hass)
    async_mock_service(hass, "niimbot", "print")
    image = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)[0].entity_id
    await call(hass, device_id=device.id, preview=True)
    assert hass.states.get(image).state == "unknown"
    await call(hass, device_id=device.id)
    await hass.async_block_till_done()
    assert hass.states.get(image).state != "unknown"
    hass.config_entries.async_update_entry(entry, title="Device Labeler")
    await hass.async_block_till_done()
    assert entry.title == "Home Assistant Device Labeler"
