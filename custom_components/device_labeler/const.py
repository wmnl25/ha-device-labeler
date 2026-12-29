"""Constants for Device Labeler."""

DOMAIN = "device_labeler"
SERVICE_PRINT = "print"

CONF_PRINTER = "printer"
CONF_FIELDS = "fields"
CONF_QR = "qr"
CONF_BASE_URL = "base_url"
CONF_SHORTENER_URL = "shortener_url"
CONF_SHORTENER_TOKEN = "shortener_token"

ATTR_DEVICE_ID = "device_id"
ATTR_PREVIEW = "preview"

FIELDS = ["name", "area", "model", "manufacturer", "mac", "ieee", "firmware"]
DEFAULT_FIELDS = ["name", "mac", "ieee"]

# Label canvas in dots at 203 dpi (8 dots/mm), text running left to right.
# Niimbot D110: 30 x 12 mm, rotated on the way to the 96-dot printhead.
# Fichero pocket printer: the full 384-dot (48 mm) printhead, not rotated.
CANVAS = {"niimbot": (240, 96), "escpos_printer": (384, 154)}
