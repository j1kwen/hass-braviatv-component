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

# The stock androidtv_remote integration stores its paired certificate here.
# Reusing it avoids forcing the user to pair the same TV a second time: the
# TV only trusts certificates that completed the pairing handshake.
CORE_REMOTE_CERT = "androidtv_remote_cert.pem"
CORE_REMOTE_KEY = "androidtv_remote_key.pem"


def _remote_cert_paths(hass: HomeAssistant) -> tuple[str, str]:
    """Return cert/key paths, preferring an already-paired certificate."""
    core_cert = hass.config.path(STORAGE_DIR, CORE_REMOTE_CERT)
    core_key = hass.config.path(STORAGE_DIR, CORE_REMOTE_KEY)
    if os.path.isfile(core_cert) and os.path.isfile(core_key):
        return core_cert, core_key
    return (
        hass.config.path(STORAGE_DIR, REMOTE_CERT),
        hass.config.path(STORAGE_DIR, REMOTE_KEY),
    )


def create_remote(hass: HomeAssistant, host: str) -> AndroidTVRemote:
    """Create an Android TV Remote protocol client."""
    certfile, keyfile = _remote_cert_paths(hass)
    return AndroidTVRemote(
        client_name="Home Assistant",
        certfile=certfile,
        keyfile=keyfile,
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
