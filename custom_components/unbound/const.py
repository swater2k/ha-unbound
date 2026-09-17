"""Konstanten der Unbound-Integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "unbound"

CONF_SERVER_CERT: Final = "server_cert"
CONF_CONTROL_CERT: Final = "control_cert"
CONF_CONTROL_KEY: Final = "control_key"
CONF_USE_TLS: Final = "use_tls"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_ALLOW_CONTROL: Final = "allow_control"

DEFAULT_PORT: Final = 8953
DEFAULT_SCAN_INTERVAL: Final = 30
MIN_SCAN_INTERVAL: Final = 10
MAX_SCAN_INTERVAL: Final = 300

WINDOW_5M: Final = 5 * 60
WINDOW_1H: Final = 60 * 60
WINDOW_24H: Final = 24 * 60 * 60

QUERY_TYPES: Final = ("A", "AAAA", "HTTPS", "PTR")
RCODES: Final = ("NOERROR", "NXDOMAIN", "SERVFAIL", "REFUSED", "FORMERR", "nodata")
