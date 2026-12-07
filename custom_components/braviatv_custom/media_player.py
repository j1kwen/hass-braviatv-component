"""Media player support for Bravia TV Custom."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.media_player import (
    BrowseMedia,
    MediaClass,
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, entity_platform
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    SERVICE_ADB_PULL_PUSH,
    SERVICE_ADB_SCREENCAP,
    SERVICE_ADB_SHELL,
    SOURCE_APP,
    SOURCE_CHANNEL,
)
from .coordinator import BraviaTVCoordinator
from .entity import BraviaTVEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the media player."""
    coordinator: BraviaTVCoordinator = entry.runtime_data
    async_add_entities([BraviaTVMediaPlayer(coordinator)])

    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
        SERVICE_ADB_SHELL,
        {vol.Required("command"): cv.string},
        "async_adb_shell",
    )
    platform.async_register_entity_service(
        SERVICE_ADB_PULL_PUSH,
        {
            vol.Required("device_path"): cv.string,
            vol.Required("local_path"): cv.string,
            vol.Required("method"): vol.In(["pull", "push"]),
        },
        "async_adb_pull_push",
    )
    platform.async_register_entity_service(
        SERVICE_ADB_SCREENCAP,
        {vol.Required("local_path"): cv.string},
        "async_adb_screencap",
    )


class BraviaTVMediaPlayer(BraviaTVEntity, MediaPlayerEntity):
    """Bravia TV media player with inputs and apps as sources."""

    _attr_device_class = MediaPlayerDeviceClass.TV
    _attr_assumed_state = True
    _attr_supported_features = (
        MediaPlayerEntityFeature.TURN_ON
        | MediaPlayerEntityFeature.TURN_OFF
        | MediaPlayerEntityFeature.VOLUME_STEP
        | MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.VOLUME_MUTE
        | MediaPlayerEntityFeature.SELECT_SOURCE
        | MediaPlayerEntityFeature.PLAY
        | MediaPlayerEntityFeature.PAUSE
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.NEXT_TRACK
        | MediaPlayerEntityFeature.PREVIOUS_TRACK
        | MediaPlayerEntityFeature.PLAY_MEDIA
        | MediaPlayerEntityFeature.BROWSE_MEDIA
    )

    def __init__(self, coordinator: BraviaTVCoordinator) -> None:
        """Initialize the media player."""
        super().__init__(coordinator, "media_player")
        self._attr_name = None

    @property
    def state(self) -> MediaPlayerState:
        """Return the player state."""
        if not self.coordinator.data.is_on:
            return MediaPlayerState.OFF
        state = self.coordinator.data.media_state
        if state == "playing":
            return MediaPlayerState.PLAYING
        if state == "paused":
            return MediaPlayerState.PAUSED
        return MediaPlayerState.ON

    @property
    def volume_level(self) -> float | None:
        """Return volume level."""
        return self.coordinator.data.volume_level

    @property
    def is_volume_muted(self) -> bool | None:
        """Return mute state."""
        return self.coordinator.data.volume_muted

    @property
    def source(self) -> str | None:
        """Return current source."""
        return self.coordinator.data.source

    @property
    def source_list(self) -> list[str]:
        """Return HDMI inputs, apps and channels."""
        return self.coordinator.data.source_list

    @property
    def media_title(self) -> str | None:
        """Return media title."""
        return self.coordinator.data.media_title

    @property
    def media_artist(self) -> str | None:
        """Return artist."""
        return self.coordinator.data.media_artist

    @property
    def media_album_name(self) -> str | None:
        """Return album."""
        return self.coordinator.data.media_album

    @property
    def media_duration(self) -> int | None:
        """Return duration."""
        return self.coordinator.data.media_duration

    @property
    def media_position(self) -> int | None:
        """Return position."""
        return self.coordinator.data.media_position

    @property
    def media_position_updated_at(self):
        """Return position timestamp."""
        return self.coordinator.data.media_position_updated_at

    @property
    def media_content_id(self) -> str | None:
        """Return content id."""
        return self.coordinator.data.media_content_id

    @property
    def media_content_type(self) -> MediaType | None:
        """Return content type."""
        return self.coordinator.data.media_content_type

    async def async_turn_on(self) -> None:
        """Turn on."""
        await self.coordinator.async_turn_on()

    async def async_turn_off(self) -> None:
        """Turn off."""
        await self.coordinator.async_turn_off()

    async def async_volume_up(self) -> None:
        """Volume up."""
        await self.coordinator.async_volume_up()

    async def async_volume_down(self) -> None:
        """Volume down."""
        await self.coordinator.async_volume_down()

    async def async_set_volume_level(self, volume: float) -> None:
        """Set volume."""
        await self.coordinator.async_set_volume(volume)

    async def async_mute_volume(self, mute: bool) -> None:
        """Mute."""
        await self.coordinator.async_mute(mute)

    async def async_select_source(self, source: str) -> None:
        """Select an input or app."""
        await self.coordinator.async_select_source(source)

    async def async_media_play(self) -> None:
        """Play."""
        await self.coordinator.async_media_control("play")

    async def async_media_pause(self) -> None:
        """Pause."""
        await self.coordinator.async_media_control("pause")

    async def async_media_stop(self) -> None:
        """Stop."""
        await self.coordinator.async_media_control("stop")

    async def async_media_next_track(self) -> None:
        """Next."""
        await self.coordinator.async_media_control("next")

    async def async_media_previous_track(self) -> None:
        """Previous."""
        await self.coordinator.async_media_control("previous")

    async def async_play_media(
        self, media_type: MediaType | str, media_id: str, **kwargs: Any
    ) -> None:
        """Open an app, channel or URL."""
        await self.coordinator.async_play_media(media_type, media_id)

    async def async_browse_media(
        self, media_content_type: MediaType | str | None = None, media_content_id: str | None = None
    ) -> BrowseMedia:
        """Browse apps and channels."""
        children = []
        for uri, item in self.coordinator.data.source_map.items():
            if item.get("type") not in (SOURCE_APP, SOURCE_CHANNEL):
                continue
            children.append(
                BrowseMedia(
                    title=item.get("title", uri),
                    media_class=MediaClass.APP
                    if item.get("type") == SOURCE_APP
                    else MediaClass.CHANNEL,
                    media_content_type=MediaType.APP
                    if item.get("type") == SOURCE_APP
                    else MediaType.CHANNEL,
                    media_content_id=uri,
                    thumbnail=item.get("icon"),
                    can_play=True,
                    can_expand=False,
                )
            )
        return BrowseMedia(
            title="Bravia sources",
            media_class=MediaClass.DIRECTORY,
            media_content_id="sources",
            media_content_type=MediaType.APPS,
            children_media_class=MediaClass.APP,
            can_play=False,
            can_expand=True,
            children=children,
        )

    async def async_adb_shell(self, command: str) -> str:
        """Run an ADB shell command."""
        return await self.coordinator.async_adb_shell(command)

    async def async_adb_pull_push(
        self, device_path: str, local_path: str, method: str
    ) -> None:
        """Transfer a file via ADB."""
        if method == "pull":
            await self.coordinator.async_adb_pull(device_path, local_path)
        else:
            await self.coordinator.async_adb_push(local_path, device_path)

    async def async_adb_screencap(self, local_path: str) -> str:
        """Save a screenshot."""
        return await self.coordinator.async_adb_screencap(local_path)
