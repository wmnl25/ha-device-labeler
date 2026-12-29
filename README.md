# Home Assistant Device Labeler

![A Fichero pocket printer and a Niimbot D110, each with a printed device label](docs/hero.jpg)

Print a label with a QR code from any Home Assistant device page. Scan the label later to open that device in Home Assistant.

[![Open the repository in Home Assistant.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=wmnl25&repository=ha-device-labeler&category=integration)
[![Add the integration to Home Assistant.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=device_labeler)

- **One click:** every device page gets a **Print label** and a **Preview** button.
- **More than one printer:** choose the printer next to the button. The browser remembers your choice.
- **Fits the label:** the label follows the roll in a Niimbot printer, and long names use two lines.
- **Your choice of fields:** name, area, model, manufacturer, MAC address, Zigbee address and firmware.
- **No browser extension:** Home Assistant sends the label, so the companion app works too.
- **Automations:** print labels for one or more devices with an action.

![The printer choice with the Preview and Print label buttons](docs/buttons.png)

![Preview of a label with its size](docs/preview.png)

## Supported printers

Home Assistant Device Labeler draws the label. One of these integrations sends it to the printer, so install the one for your printer first:

| Integration | Printers |
| --- | --- |
| [Niimbot](https://github.com/eigger/hass-niimbot) (`eigger/hass-niimbot`) | Niimbot label printers over Bluetooth |
| [ESC/POS Thermal Printer](https://github.com/cognitivegears/ha-escpos-thermal-printer) (`cognitivegears/ha-escpos-thermal-printer`) | Fichero and other LuckPrinter pocket printers, and receipt printers |

### Tested with Device Labeler

| Printer | Integration | Labels |
| --- | --- | --- |
| Niimbot D110 | Niimbot | 30 × 15 mm roll, 12 mm high in print |
| Fichero pocket printer that calls itself `LuckP_D1S` | ESC/POS Thermal Printer, profile **LuckPrinter (384 dots, continuous paper)** | 50 × 15 mm stickers, 48 mm wide in print |

The printers below are supported by the integrations, but have not been tested with Device Labeler. Use **Preview** and print one label first. Does yours work? Please [open an issue](https://github.com/wmnl25/ha-device-labeler/issues) with the model and label size.

### Niimbot

The label size, resolution and direction follow the model that the Niimbot integration reports.

| | Models |
| --- | --- |
| Users report working prints with the Niimbot integration | B1, B1 Pro, B2 Pro, B21 Pro, B21S, B21-C2B, D11, D101, D110, D110_M |
| Known to the Niimbot integration, without a recorded print | A20, A203, A63, A8, B16, B18, B18S, B2, B203, B21, B21S-C2B, B21-L2B, B31, B32, B32R, B3S, B4, B4 Pro, D11S, D11_H, D11 Pro, H1, H1S, K2, K3, K4, M2_H, M3, N1, P1, P1S, P18, S6, T8S, Z401 and others |

See the [full Niimbot list](https://github.com/eigger/hass-niimbot/blob/master/docs/devices.md) for firmware versions and known problems.

### ESC/POS Thermal Printer

| Printer | Tested by that integration | Notes |
| --- | --- | --- |
| Crafts&Co Fichero Mini Pocket Printer (4777) | Yes | Continuous paper |
| Luck Jingle L2 | Yes | Continuous paper |
| Fichero Mini Pocket Printer (3561) | Not yet | Continuous paper or stickers |
| Other LuckPrinter models | Generic profile | Continuous paper or stickers |
| Epson TM, Star Micronics, Citizen and generic 58 mm and 80 mm receipt printers | See its documentation | Prints 384 dots wide on receipt paper |
| Fichero Label Printer (D11s) | Not yet | **Not supported by Device Labeler** |

See the [full ESC/POS list](https://github.com/cognitivegears/ha-escpos-thermal-printer#supported-printers).

## Install

You need Home Assistant 2026.8 or later, and a printer that already works in one of the integrations above.

### With HACS (called Marketplace since Home Assistant 2026.11)

1. Select the first button at the top. You can also add `https://github.com/wmnl25/ha-device-labeler` yourself as a custom repository of the type *Integration*.
2. Download **Home Assistant Device Labeler** and restart Home Assistant.
3. Select the second button at the top, or go to **Settings > Devices & services > Add integration** and choose **Home Assistant Device Labeler**.
4. Choose the default printer and the fields for the label.
5. Reload the browser page and open a device.

While this repository is private, HACS can only open it if its GitHub connection has access to it.

### By hand

Copy `custom_components/device_labeler` to `/config/custom_components/`, restart Home Assistant and continue with step 3.

## Settings

Go to **Settings > Devices & services > Home Assistant Device Labeler** and select the gear.

<img src="docs/settings.png" alt="The settings: printer, fields, QR code, label size and links" width="440">

| Setting | What it does |
| --- | --- |
| Printer | The default printer, used until you choose another one next to the button. |
| Fields on the label | A field without a value is left out. Fewer fields give larger text. |
| QR code to the device page | Turn it off for a label with text only. |
| Niimbot label size | Only for rolls that the printer does not recognize. |
| Fichero and ESC/POS paper | A continuous roll or separate stickers, and the label height. |
| QR code links | Another Home Assistant URL, or your own link shortener. |

### Label size

- **Niimbot:** turn on **Fetch label info online** in the Niimbot integration, because the size of the roll comes from there. After you change the roll, the new size applies once that integration has read the printer again (every 10 minutes by default). A label is never larger than the print head: a D110 prints at most 12 mm high, also on a 15 mm roll.
- **Fichero and ESC/POS:** set the height yourself. With **Separate stickers**, a LuckPrinter model stops at the gap after each label.

### QR code

The QR code opens the device page. The full URL gives small blocks: 0.25 mm on a D110. For a code that is easier to scan, enter the URL and API token of the Cloudflare Worker from the [Chrome extension](https://github.com/wmnl25/niimbot-ha-device-labeler-chrome-plugin#short-links-with-a-cloudflare-worker). If the shortener fails, the label gets the full URL. A QR code that does not fit is left out, with a message.

## Action

```yaml
action: device_labeler.print
data:
  device_id:
    - <device id>
  preview: false      # true returns the image without printing
  # printer: <device id of another printer>
```

The image entity **Last label** shows the last label that was printed. It is empty after a restart.

## Limitations

- The buttons are placed on top of the Home Assistant page and depend on its URL. The action does not.
- Stickers on a LuckPrinter use internal code of ESC/POS Thermal Printer 1.4.0. A later version can break this; the label is then not printed and you get a message.
- A Bluetooth printer must be on and within range of a connectable Bluetooth adapter or proxy.

## Tests

```sh
pip install pytest-homeassistant-custom-component segno home-assistant-frontend
pytest
```

## License

MIT, see [LICENSE](LICENSE). The DejaVu fonts have [their own license](custom_components/device_labeler/fonts/LICENSE). The background of the photo was cleaned up with AI, and its QR codes do not work on purpose.

This is a community project. It is not made or endorsed by Home Assistant, Niimbot or Fichero.
