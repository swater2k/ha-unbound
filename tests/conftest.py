"""Pytest-Setup."""

from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FIXTURES = Path(__file__).parent / "fixtures"
REAL_STATS = (FIXTURES / "stats_1.22.0.txt").read_text()

STATUS_TEXT = """version: 1.22.0
verbosity: 0
threads: 1
modules: 2 [ validator iterator ]
uptime: 257 seconds
options: reuseport control(ssl)
unbound (pid 6243) is running...
"""


import pytest  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: E402

from custom_components.unbound.const import DOMAIN  # noqa: E402

HOST = "192.0.2.121"
PORT = 8953
ENTRY_DATA = {
    "host": HOST,
    "port": PORT,
    "use_tls": False,
    "server_cert": "unused",
    "control_cert": "unused",
    "control_key": "unused",
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def config_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"Unbound ({HOST})",
        data=ENTRY_DATA,
        unique_id=f"{HOST}:{PORT}",
        options={"scan_interval": 30},
    )
