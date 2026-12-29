# Device Labeler for Home Assistant

Adds **Print label** and **Preview** buttons to every Home Assistant device page. Home Assistant prints the label over Bluetooth, so any browser and the companion app work.

[![Open the repository in Home Assistant.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=wmnl25&repository=ha-device-labeler&category=integration)
[![Add the integration to Home Assistant.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=device_labeler)

![Two example labels: one with a QR code and one with text only](docs/labels.png)

## Requirements

One of these integrations, with a working printer:

- [Niimbot](https://github.com/eigger/hass-niimbot): 30 × 12 mm print area, made for the D110.
- [ESC/POS Thermal Printer](https://github.com/cognitivegears/ha-escpos-thermal-printer): 48 mm wide, for a Fichero pocket printer. Not yet tested on a printer.

## Install

### With HACS (called Marketplace since Home Assistant 2026.11)

1. Select the first button above. You can also add `https://github.com/wmnl25/ha-device-labeler` yourself as a custom repository of the type *Integration*.
2. Download **Device Labeler** and restart Home Assistant.
3. Select the second button above, or go to **Settings > Devices & services > Add integration** and choose **Device Labeler**.
4. Choose the printer and the fields for the label.
5. Reload the browser page.

While this repository is private, HACS can only open it if its GitHub connection has access to it.

### By hand

Copy `custom_components/device_labeler` to `/config/custom_components/`, restart Home Assistant and continue with step 3.

## QR code

The QR code opens the device page. The full URL gives modules of 0.25 mm. For a code that is easier to scan, enter the URL and API token of the Cloudflare Worker from the [Chrome extension](https://github.com/wmnl25/niimbot-ha-device-labeler-chrome-plugin#short-links-with-a-cloudflare-worker). If the shortener fails, the label gets the full URL.

## Action

```yaml
action: device_labeler.print
data:
  device_id:
    - <device id>
  preview: false      # true returns the image without printing
  # printer: <device id of another printer>
```

## Limitations

- The button is placed on top of the Home Assistant page and depends on its URL. The action does not.
- The printer must be on and within range of a connectable Bluetooth adapter or proxy.

## Tests

```sh
pip install pytest-homeassistant-custom-component segno home-assistant-frontend
pytest
```

## License

MIT, see [LICENSE](LICENSE). The DejaVu fonts have [their own license](custom_components/device_labeler/fonts/LICENSE).
