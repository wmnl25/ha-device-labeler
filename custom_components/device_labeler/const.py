"""Constants for Home Assistant Device Labeler."""

DOMAIN = "device_labeler"
NAME = "Home Assistant Device Labeler"
SIGNAL_PRINTED = f"{DOMAIN}_printed"
SERVICE_PRINT = "print"

CONF_PRINTER = "printer"
CONF_FIELDS = "fields"
CONF_QR = "qr"
CONF_BASE_URL = "base_url"
CONF_SHORTENER_URL = "shortener_url"
CONF_SHORTENER_TOKEN = "shortener_token"
CONF_LENGTH = "label_length"
CONF_HEIGHT = "label_height"
CONF_FICHERO_HEIGHT = "fichero_height"
CONF_FICHERO_PAPER = "fichero_paper"

PAPER_CONTINUOUS = "continuous"
PAPER_STICKERS = "stickers"

ATTR_DEVICE_ID = "device_id"
ATTR_PREVIEW = "preview"

FIELDS = ["name", "area", "model", "manufacturer", "mac", "ieee", "firmware"]
DEFAULT_FIELDS = ["name", "mac", "ieee"]

PRINTER_DOMAINS = ["niimbot", "escpos_printer"]

# Sizes in mm. The length and height apply when the Niimbot roll is unknown.
SIZE_DEFAULTS = {CONF_LENGTH: 30, CONF_HEIGHT: 12, CONF_FICHERO_HEIGHT: 19}
