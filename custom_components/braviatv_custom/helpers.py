"""Helpers for creating protocol clients."""

from __future__ import annotations

import os

from androidtvremote2 import AndroidTVRemote
from adb_shell.adb_device_async import AdbDeviceTcpAsync
from adb_shell.auth.keygen import keygen
from adb_shell.auth.sign_pythonrsa import PythonRSASigner

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import STORAGE_DIR

from .const import ADB_KEY, REMOTE_CERT, REMOTE_KEY


def create_remote(hass: HomeAssistant, host: str) -> AndroidTVRemote:
    """Create an Android TV Remote protocol client."""
    return AndroidTVRemote(
        client_name="Home Assistant",
        certfile=hass.config.path(STORAGE_DIR, REMOTE_CERT),
        keyfile=hass.config.path(STORAGE_DIR, REMOTE_KEY),
        host=host,
        loop=hass.loop,
        enable_ime=False,
    )


async def ensure_remote_cert(hass: HomeAssistant) -> None:
    """Generate the client certificate for the remote protocol if needed."""
    api = create_remote(hass, "127.0.0.1")
    await api.async_generate_cert_if_missing()


def ensure_adb_key(hass: HomeAssistant) -> PythonRSASigner:
    """Generate/load an ADB key and return its signer.

    This is a pure Python key; no external adb binary or server is used.
    """
    path = hass.config.path(STORAGE_DIR, ADB_KEY)
    if not os.path.isfile(path) or not os.path.isfile(f"{path}.pub"):
        keygen(path)
    with open(path, encoding="utf-8") as priv_file:
        private_key = priv_file.read()
    with open(f"{path}.pub", encoding="utf-8") as pub_file:
        public_key = pub_file.read()
    return PythonRSASigner(public_key, private_key)


def create_adb(hass: HomeAssistant, host: str, port: int) -> AdbDeviceTcpAsync:
    """Create an ADB-over-TCP client (pure Python, no adb server)."""
    return AdbDeviceTcpAsync(host, port, default_transport_timeout_s=9.0)


async def async_remote_name_and_mac(hass: HomeAssistant, host: str) -> tuple[str, str]:
    """Get name and MAC via the remote protocol."""
    api = create_remote(hass, host)
    await api.async_generate_cert_if_missing()
    return await api.async_get_name_and_mac()
