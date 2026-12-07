"""Coordinator for the Bravia TV Custom integration.

State is push-first: Android TV Remote protocol pushes power, app and volume,
ADB logcat pushes app/media focus changes. REST and ADB dumpsys are used only
as fallback and for data that the push channels do not provide.
"""

from __future__ import annotations

import asyncio
import inspect
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
import re
import time
from typing import Any

from adb_shell.adb_device_async import AdbDeviceTcpAsync
from adb_shell.exceptions import AdbConnectionError
from androidtvremote2 import (
    AndroidTVRemote,
    CannotConnect,
    ConnectionClosed,
    InvalidAuth,
)
from aiohttp import CookieJar
from pybravia import BraviaClient

from homeassistant.components.media_player import MediaType
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_ADB_PORT,
    CONF_APP_LIST,
    CONF_ENABLE_LOGCAT,
    CONF_PSK,
    CONF_SCAN_INTERVAL,
    CONF_USE_ADB,
    CONF_USE_REMOTE,
    CONF_USE_REST,
    CONF_USE_SSL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    SOURCE_APP,
    SOURCE_CHANNEL,
    SOURCE_INPUT,
)

_LOGGER = logging.getLogger(__name__)

KEY_MAP: dict[str, str] = {
    "POWER": "Power",
    "VOLUME_UP": "VolumeUp",
    "VOLUME_DOWN": "VolumeDown",
    "MUTE": "Mute",
    "HOME": "Home",
    "BACK": "Return",
    "DPAD_UP": "Up",
    "DPAD_DOWN": "Down",
    "DPAD_LEFT": "Left",
    "DPAD_RIGHT": "Right",
    "DPAD_CENTER": "Confirm",
    "MEDIA_PLAY": "Play",
    "MEDIA_PAUSE": "Pause",
    "MEDIA_PLAY_PAUSE": "PlayPause",
    "MEDIA_STOP": "Stop",
    "MEDIA_NEXT": "Next",
    "MEDIA_PREVIOUS": "Prev",
    "CHANNEL_UP": "ChannelUp",
    "CHANNEL_DOWN": "ChannelDown",
}


@dataclass
class BraviaData:
    """State shared by all entities."""

    is_on: bool = False
    app_id: str | None = None
    app_name: str | None = None
    volume_level: float | None = None
    volume_muted: bool | None = None
    source: str | None = None
    source_list: list[str] = field(default_factory=list)
    source_map: dict[str, dict[str, str]] = field(default_factory=dict)
    media_title: str | None = None
    media_artist: str | None = None
    media_album: str | None = None
    media_duration: int | None = None
    media_position: int | None = None
    media_position_updated_at: datetime | None = None
    media_content_id: str | None = None
    media_content_type: MediaType | None = None
    media_state: str = "idle"
    wifi_rssi: int | None = None
    wifi_ssid: str | None = None
    display_state: str | None = None
    model: str | None = None
    firmware: str | None = None
    audio_output: str | None = None
    picture_mode: str | None = None
    picture_options: list[str] = field(default_factory=list)
    remote_available: bool = False
    adb_available: bool = False
    rest_available: bool = False
    connection_reason: str = ""


class BraviaTVCoordinator(DataUpdateCoordinator[BraviaData]):
    """Manage push channels and fallback polling."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        remote: AndroidTVRemote | None,
        adb: AdbDeviceTcpAsync | None,
    ) -> None:
        """Initialize the coordinator."""
        interval = max(
            int(config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
            2,
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=interval),
            request_refresh_debouncer=Debouncer(
                hass, _LOGGER, cooldown=0.5, immediate=False
            ),
            # The data object is mutated in place by push callbacks and polled
            # updates alike. With always_update=False the coordinator sees the
            # same object each cycle and never notifies entities, leaving them
            # stuck at the value from the very first refresh.
            always_update=True,
        )
        self.remote = remote
        self.adb = adb
        # logcat streaming needs a dedicated connection: adb-shell serialises
        # commands per device, so a long-running stream starves shell() calls.
        self._logcat_adb: AdbDeviceTcpAsync | None = None
        self.host: str = config_entry.data["host"]
        self.mac: str = config_entry.data.get("mac", "00:00:00:00:00:00")
        self.psk: str | None = config_entry.data.get(CONF_PSK)
        self.use_remote = bool(config_entry.data.get(CONF_USE_REMOTE, True))
        self.use_adb = bool(config_entry.data.get(CONF_USE_ADB, True))
        self.use_rest = bool(config_entry.data.get(CONF_USE_REST, True))
        self.app_list: list[str] = list(
            config_entry.options.get(CONF_APP_LIST, config_entry.data.get(CONF_APP_LIST, []))
        )
        self.rest: BraviaClient | None = None
        self._logcat_task: asyncio.Task[None] | None = None
        self._last_event = 0.0
        self.data = BraviaData()
        self.remote_auth_failed = False
        self._register_remote_callbacks()

    @callback
    def _register_remote_callbacks(self) -> None:
        """Register Android TV Remote push callbacks."""
        if self.remote is None:
            return

        def on_power(is_on: bool) -> None:
            self.data.is_on = is_on
            self.data.connection_reason = "remote"
            self.async_set_updated_data(self.data)

        def on_app(current_app: str) -> None:
            self.data.app_id = current_app
            self.data.app_name = self._friendly_app(current_app)
            self.data.media_title = self.data.app_name
            self.data.media_content_type = MediaType.APP
            self.data.media_content_id = current_app
            self.data.source = self.data.app_name
            self.async_set_updated_data(self.data)

        def on_volume(volume: dict[str, Any]) -> None:
            if volume.get("max"):
                self.data.volume_level = volume.get("level", 0) / volume["max"]
            self.data.volume_muted = volume.get("muted")
            self.async_set_updated_data(self.data)

        def on_available(is_available: bool) -> None:
            self.data.remote_available = is_available
            if not is_available:
                self.data.connection_reason = "remote_unavailable"
            self.async_set_updated_data(self.data)

        self.remote.add_is_on_updated_callback(on_power)
        self.remote.add_current_app_updated_callback(on_app)
        self.remote.add_volume_info_updated_callback(on_volume)
        self.remote.add_is_available_updated_callback(on_available)

    async def async_connect(self) -> None:
        """Connect to all enabled channels."""
        if self.use_remote and self.remote is not None:
            try:
                await self.remote.async_connect()
                self.data.remote_available = True
                self.remote_auth_failed = False
                self.data.is_on = bool(self.remote.is_on)
                if self.remote.current_app:
                    self.data.app_id = self.remote.current_app
                    self.data.app_name = self._friendly_app(self.remote.current_app)
                if self.remote.volume_info:
                    volume = self.remote.volume_info
                    if volume.get("max"):
                        self.data.volume_level = volume["level"] / volume["max"]
                    self.data.volume_muted = volume.get("muted")
                # Keep reconnecting when the TV goes offline/standby so the
                # protocol comes back automatically when it powers on.
                self.remote.keep_reconnecting(self._on_remote_reauth)
            except InvalidAuth as err:
                # The TV does not trust our certificate - pairing is required.
                self.data.remote_available = False
                self.remote_auth_failed = True
                self.data.connection_reason = "remote: need to pair again"
                _LOGGER.warning("Android TV Remote needs pairing: %s", err)
                self.config_entry.async_start_reauth(self.hass)
            except (CannotConnect, ConnectionClosed) as err:
                self.data.remote_available = False
                self.data.connection_reason = f"remote: {err}"
                _LOGGER.debug("Android TV Remote unavailable: %s", err)
                # Even if the first connect failed, keep retrying in the
                # background - the TV may be in standby right now.
                self.remote.keep_reconnecting(self._on_remote_reauth)

        if self.use_adb and self.adb is not None:
            self.data.adb_available = await self._adb_connect()

        if self.use_rest:
            await self._rest_connect()

        if self.data.adb_available and self.config_entry.options.get(CONF_ENABLE_LOGCAT, True):
            from .helpers import create_adb, ensure_adb_key

            self._logcat_adb = create_adb(
                self.hass, self.host, int(self.config_entry.data.get("adb_port", 5555))
            )
            try:
                signer = await self.hass.async_add_executor_job(ensure_adb_key, self.hass)
                connected = await self._logcat_adb.connect(
                    rsa_keys=[signer], auth_timeout_s=1.0
                )
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("ADB logcat connection failed: %s", err)
                connected = False
            if connected:
                self._logcat_task = self.config_entry.async_create_background_task(
                    self.hass, self._watch_logcat(), f"{DOMAIN} logcat {self.host}"
                )
            else:
                self._logcat_adb = None

    @callback
    def _on_remote_reauth(self) -> None:
        """Handle a pairing loss detected during background reconnect."""
        self.data.remote_available = False
        self.remote_auth_failed = True
        self.data.connection_reason = "remote: need to pair again"
        self.config_entry.async_start_reauth(self.hass)

    async def _adb_connect(self) -> bool:
        """Connect the built-in Python ADB client."""
        assert self.adb is not None
        from .helpers import ensure_adb_key

        try:
            signer = await self.hass.async_add_executor_job(ensure_adb_key, self.hass)
            return await self.adb.connect(rsa_keys=[signer], auth_timeout_s=1.0)
        except Exception as err:  # noqa: BLE001 - ADB has many exception types
            _LOGGER.warning("ADB connect failed: %s", err)
            return False

    async def _rest_connect(self) -> None:
        """Connect the REST IP control client."""
        try:
            session = async_create_clientsession(
                self.hass,
                cookie_jar=CookieJar(unsafe=True, quote_cookie=False),
            )
            client_kwargs: dict[str, Any] = {"session": session}
            # pybravia >= 0.5 accepts ssl; the 0.3.x bundled with core does not.
            # Pass it only when the installed client supports it so this
            # integration works with either version.
            if "ssl" in inspect.signature(BraviaClient).parameters:
                client_kwargs["ssl"] = bool(
                    self.config_entry.data.get(CONF_USE_SSL, False)
                )
            self.rest = BraviaClient(self.host, self.mac, **client_kwargs)
            if self.psk:
                await self.rest.connect(psk=self.psk)
            self.data.rest_available = True
        except Exception as err:  # noqa: BLE001
            self.rest = None
            self.data.rest_available = False
            self.data.connection_reason = f"rest: {err}"
            _LOGGER.warning("Bravia REST unavailable: %s", err)

    async def async_disconnect(self) -> None:
        """Close all connections."""
        if self._logcat_task:
            self._logcat_task.cancel()
            self._logcat_task = None
        if self.adb is not None and self.adb.available:
            await self.adb.close()
        if self._logcat_adb is not None and self._logcat_adb.available:
            await self._logcat_adb.close()
        if self.remote is not None:
            self.remote.disconnect()
        if self.rest is not None:
            await self.rest.disconnect()

    async def _watch_logcat(self) -> None:
        """Stream ADB logcat and turn relevant events into refreshes."""
        logcat_adb = self._logcat_adb
        assert logcat_adb is not None
        pattern = re.compile(r"(ActivityTaskManager|MediaSession|am_|WindowManager)", re.I)
        while True:
            try:
                async for line in logcat_adb.streaming_shell(
                    "logcat -b events,main -v brief ActivityTaskManager:I MediaSessionService:I WindowManager:I *:S"
                ):
                    if pattern.search(line) and time.monotonic() - self._last_event > 1.0:
                        self._last_event = time.monotonic()
                        await self.async_request_refresh()
            except asyncio.CancelledError:
                raise
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("ADB logcat stream ended: %s", err)
                await asyncio.sleep(10)

    def _friendly_app(self, app_id: str) -> str:
        """Translate a package/uri to a friendly source name."""
        for uri, item in self.data.source_map.items():
            if app_id and (app_id in uri or uri in app_id):
                return str(item.get("title", app_id))
        for source in self.app_list:
            if app_id.lower() in source.lower() or source.lower() in app_id.lower():
                return source
        return app_id.rsplit(".", 1)[-1] if "." in app_id else app_id

    async def _async_update_data(self) -> BraviaData:
        """Fetch data from fallback channels."""
        data = self.data
        try:
            if data.remote_available and self.remote is not None:
                data.is_on = bool(self.remote.is_on)
                if self.remote.current_app:
                    data.app_id = self.remote.current_app
                    data.app_name = self._friendly_app(self.remote.current_app)
                    data.source = data.app_name
                if self.remote.volume_info:
                    volume = self.remote.volume_info
                    if volume.get("max"):
                        data.volume_level = volume["level"] / volume["max"]
                    data.volume_muted = volume.get("muted")
            elif self.rest is not None:
                try:
                    data.is_on = await self.rest.get_power_status() == "active"
                    volume = await self.rest.get_volume_info()
                    if (level := volume.get("volume")) is not None:
                        data.volume_level = level / 100
                    data.volume_muted = volume.get("mute", False)
                except Exception as err:  # noqa: BLE001
                    _LOGGER.debug("REST status failed: %s", err)
                    # A TV that is off rejects most REST calls. Reflect that
                    # instead of keeping the stale on state forever.
                    data.is_on = False

            if data.adb_available and self.adb is not None and data.is_on:
                await self._adb_update(data)

            if self.rest is not None and data.is_on:
                await self._rest_update(data)

            if not data.source_list:
                data.source_list = sorted(set(self.app_list))
        except Exception as err:  # noqa: BLE001
            raise UpdateFailed(str(err)) from err
        return data

    async def _adb_update(self, data: BraviaData) -> None:
        """Read fast-changing data from ADB."""
        assert self.adb is not None
        try:
            window = await self.adb.shell(
                "dumpsys window | grep -E 'mTopFullscreenOpaqueWindowState|mCurrentFocus'",
                timeout_s=4,
            )
            if match := re.search(r"Window\{[^\s]+\s+[^\s]+\s+([^\s/]+)/", window):
                package = match.group(1)
                data.app_id = package
                data.app_name = self._friendly_app(package)
                data.source = data.app_name
                data.media_title = data.app_name
                data.media_content_type = MediaType.APP
                data.media_content_id = package
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("ADB window query failed: %s", err)

        try:
            media = await self.adb.shell(
                "dumpsys media_session | grep -E 'active:|state=PlaybackState|title=|artist=|album='",
                timeout_s=4,
            )
            self._parse_media_session(media, data)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("ADB media query failed: %s", err)

        try:
            wifi = await self.adb.shell("dumpsys wifi | grep -m1 -E 'RSSI:|SSID:'", timeout_s=4)
            if rssi := re.search(r"RSSI:\s*(-\d+)", wifi):
                data.wifi_rssi = int(rssi.group(1))
            if ssid := re.search(r'SSID:\s*"?([^",\n]+)', wifi):
                data.wifi_ssid = ssid.group(1).strip()
        except Exception:  # noqa: BLE001
            pass

    def _parse_media_session(self, output: str, data: BraviaData) -> None:
        """Extract now-playing metadata from dumpsys media_session."""
        if "active: true" not in output and "state=PlaybackState" not in output:
            return
        states = {"3": "playing", "4": "paused", "2": "stopped", "1": "idle"}
        if match := re.search(r"state=PlaybackState\s*\{state:(\d+)", output):
            data.media_state = states.get(match.group(1), "idle")
        for key, attr in (("title=", "media_title"), ("artist=", "media_artist"), ("album=", "media_album")):
            if match := re.search(rf"{key}([^\n,]+)", output):
                setattr(data, attr, match.group(1).strip())
        if data.media_title:
            data.media_content_type = MediaType.MUSIC

    async def _rest_update(self, data: BraviaData) -> None:
        """Read source lists and details from REST."""
        assert self.rest is not None
        if not data.source_map:
            source_map: dict[str, dict[str, str]] = {}
            try:
                for item in await self.rest.get_external_status():
                    if uri := item.get("uri"):
                        source_map[uri] = {
                            "title": item.get("label") or uri,
                            "type": SOURCE_INPUT,
                        }
                for item in await self.rest.get_app_list():
                    if uri := item.get("uri"):
                        source_map[uri] = {
                            "title": item.get("title") or uri,
                            "type": SOURCE_APP,
                            "icon": item.get("iconUri") or item.get("icon"),
                        }
                for item in await self.rest.get_content_list_all("tv"):
                    if uri := item.get("uri"):
                        source_map[uri] = {
                            "title": item.get("title") or uri,
                            "type": SOURCE_CHANNEL,
                        }
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("REST source list failed: %s", err)
            data.source_map = source_map
        data.source_list = sorted(
            {item["title"] for item in data.source_map.values()} | set(self.app_list)
        )

        if not data.model or not data.firmware:
            try:
                info = await self.rest.get_system_info()
                data.model = info.get("model")
                data.firmware = info.get("version")
            except Exception:  # noqa: BLE001
                pass

        if not data.audio_output:
            try:
                data.audio_output = await self.rest.get_sound_settings()
            except Exception:  # noqa: BLE001
                pass

        if not data.picture_options:
            try:
                settings = await self.rest.get_picture_setting("pictureMode")
                for setting in settings:
                    if isinstance(setting, dict) and str(setting.get("target", "")).endswith("pictureMode"):
                        data.picture_mode = setting.get("currentValue")
                        values = setting.get("candidateValues") or []
                        data.picture_options = [
                            str(value.get("value", value))
                            if isinstance(value, dict)
                            else str(value)
                            for value in values
                        ]
                        break
            except Exception:  # noqa: BLE001
                pass

        if not data.media_title and data.is_on:
            try:
                playing = await self.rest.get_playing_info()
                if playing.get("title"):
                    data.media_title = playing.get("programTitle") or playing["title"]
                    data.media_content_id = playing.get("uri")
                    data.media_content_type = (
                        MediaType.CHANNEL
                        if str(playing.get("uri", "")).startswith("tv")
                        else MediaType.TV
                    )
            except Exception:  # noqa: BLE001
                pass

    def _find_source_uri(self, source: str) -> tuple[str, str]:
        """Return (uri, type) for a friendly source name."""
        for uri, item in self.data.source_map.items():
            if item.get("title") == source:
                return uri, item.get("type", SOURCE_INPUT)
        if source in self.app_list:
            return source, SOURCE_APP
        raise ValueError(f"Unknown source: {source}")

    async def async_select_source(self, source: str) -> None:
        """Select an HDMI input, app, or channel."""
        try:
            uri, source_type = self._find_source_uri(source)
        except ValueError:
            if self.remote is not None and self.data.remote_available:
                self.remote.send_launch_app_command(source)
                return
            raise
        if source_type == SOURCE_APP:
            if self.remote is not None and self.data.remote_available:
                self.remote.send_launch_app_command(uri)
            elif self.rest is not None:
                await self.rest.set_active_app(uri)
        else:
            if self.rest is not None:
                await self.rest.set_play_content(uri)
            else:
                raise RuntimeError("REST is required to switch inputs")
        await self.async_request_refresh()

    async def async_send_key(self, key: str) -> None:
        """Send a remote key, preferring the push protocol."""
        if self.remote is not None and self.data.remote_available:
            self.remote.send_key_command(key)
            return
        if self.rest is not None:
            await self.rest.send_command(KEY_MAP.get(key, key))
            return
        if self.adb is not None and self.data.adb_available:
            await self.adb.shell(f"input keyevent {key}")
            return
        raise RuntimeError("No available transport for remote command")

    async def async_turn_on(self) -> None:
        """Turn the TV on."""
        if self.remote is not None and self.data.remote_available:
            self.remote.send_key_command("POWER")
        elif self.rest is not None:
            await self.rest.turn_on()
        else:
            raise RuntimeError("No available transport to turn on TV")

    async def async_turn_off(self) -> None:
        """Turn the TV off."""
        if self.remote is not None and self.data.remote_available:
            self.remote.send_key_command("POWER")
        elif self.rest is not None:
            await self.rest.turn_off()
        else:
            raise RuntimeError("No available transport to turn off TV")

    async def async_volume_up(self) -> None:
        """Volume up."""
        if self.remote is not None and self.data.remote_available:
            self.remote.send_key_command("VOLUME_UP")
        elif self.rest is not None:
            await self.rest.volume_up()
        else:
            raise RuntimeError("No available transport")

    async def async_volume_down(self) -> None:
        """Volume down."""
        if self.remote is not None and self.data.remote_available:
            self.remote.send_key_command("VOLUME_DOWN")
        elif self.rest is not None:
            await self.rest.volume_down()
        else:
            raise RuntimeError("No available transport")

    async def async_mute(self, mute: bool) -> None:
        """Mute/unmute."""
        if self.remote is not None and self.data.remote_available:
            if mute != bool(self.data.volume_muted):
                self.remote.send_key_command("MUTE")
        elif self.rest is not None:
            await self.rest.volume_mute(mute)
        else:
            raise RuntimeError("No available transport")

    async def async_set_volume(self, level: float) -> None:
        """Set absolute volume via REST."""
        if self.rest is None:
            raise RuntimeError("REST is required for absolute volume")
        await self.rest.volume_level(round(level * 100))

    async def async_media_control(self, action: str) -> None:
        """Playback control."""
        keys = {
            "play": ("MEDIA_PLAY", self.rest.play if self.rest else None),
            "pause": ("MEDIA_PAUSE", self.rest.pause if self.rest else None),
            "stop": ("MEDIA_STOP", self.rest.stop if self.rest else None),
            "next": ("MEDIA_NEXT", self.rest.next_track if self.rest else None),
            "previous": ("MEDIA_PREVIOUS", self.rest.previous_track if self.rest else None),
        }
        key, rest_call = keys[action]
        if self.remote is not None and self.data.remote_available:
            self.remote.send_key_command(key)
        elif rest_call is not None:
            await rest_call()
        else:
            raise RuntimeError("No available transport")

    async def async_play_media(self, media_type: MediaType | str, media_id: str) -> None:
        """Open an app, channel or URL."""
        if media_type in (MediaType.APP, MediaType.URL):
            if self.remote is not None and self.data.remote_available:
                self.remote.send_launch_app_command(media_id)
            elif self.rest is not None:
                await self.rest.set_active_app(media_id)
            else:
                raise RuntimeError("No available transport")
        elif media_type == MediaType.CHANNEL and self.rest is not None:
            await self.rest.set_play_content(media_id)
        else:
            raise ValueError(f"Unsupported media type: {media_type}")
        await self.async_request_refresh()

    async def async_reboot(self) -> None:
        """Reboot the TV via REST."""
        if self.rest is None:
            raise RuntimeError("REST is required")
        await self.rest.reboot()

    async def async_terminate_apps(self) -> None:
        """Close all apps via REST."""
        if self.rest is None:
            raise RuntimeError("REST is required")
        await self.rest.terminate_apps()

    async def async_set_picture_setting(self, target: str, value: str) -> None:
        """Set a picture setting via REST."""
        if self.rest is None:
            raise RuntimeError("REST is required")
        await self.rest.set_picture_setting(target, value)

    async def async_adb_shell(self, command: str) -> str:
        """Run an ADB shell command, reconnecting once if the socket is stale."""
        from adb_shell.exceptions import TcpTimeoutException

        for attempt in range(2):
            if self.adb is None or not self.adb.available:
                await self._adb_connect()
            if self.adb is None or not self.adb.available:
                raise RuntimeError("ADB is not available")
            try:
                return await self.adb.shell(command, timeout_s=20)
            except (TcpTimeoutException, ConnectionError) as err:
                if attempt:
                    raise RuntimeError(f"ADB command failed: {err}") from err
                _LOGGER.debug("ADB shell timed out, reconnecting: %s", err)
                try:
                    await self.adb.close()
                except Exception:  # noqa: BLE001
                    pass
                self.data.adb_available = await self._adb_connect()
        raise RuntimeError("ADB is not available")

    async def async_adb_pull(self, device_path: str, local_path: str) -> None:
        """Pull a file from the TV."""
        if self.adb is None or not self.adb.available:
            raise RuntimeError("ADB is not available")
        await self.adb.pull(device_path, local_path)

    async def async_adb_push(self, local_path: str, device_path: str) -> None:
        """Push a file to the TV."""
        if self.adb is None or not self.adb.available:
            raise RuntimeError("ADB is not available")
        await self.adb.push(local_path, device_path)

    async def async_adb_screencap(self, local_path: str) -> str:
        """Take a screenshot and save it on the HA host."""
        if self.adb is None or not self.adb.available:
            await self._adb_connect()
        if self.adb is None or not self.adb.available:
            raise RuntimeError("ADB is not available")
        data: bytes = await self.adb.shell("screencap -p", decode=False)
        filename = (
            f"{local_path.rstrip('/')}/bravia_{datetime.now():%Y%m%d_%H%M%S}.png"
        )

        def _write() -> None:
            with open(filename, "wb") as stream:
                stream.write(data)

        await self.hass.async_add_executor_job(_write)
        return filename
