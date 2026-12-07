# Sony Bravia TV

A Home Assistant custom integration for Sony BRAVIA TVs. It uses separate domain
`braviatv_custom`, so it can be installed alongside the core `braviatv`
integration and the `bravia_tv_grpc` integration.

## Design

State is push-first, with configurable fallback polling:

- **Android TV Remote protocol** (`androidtvremote2`) pushes power, foreground
  app and volume changes. No polling is needed for these.
- **ADB** uses the built-in pure-Python client from `adb-shell`. No external
  `adb` binary or ADB server is required. ADB logcat events trigger refresh on
  app/media focus changes.
- **Sony REST IP Control** (`pybravia`) is used for inputs, channels, app
  lists, absolute volume, picture settings, reboot and other commands that
  the push channels do not expose.
- Anything that cannot be pushed is polled at a configurable interval
  (default 10 seconds, minimum 2 seconds). The standby interval is longer.

## Features

- `media_player` with HDMI inputs, installed apps and TV channels as sources.
- `remote` entity that sends keys over Android TV Remote, REST or ADB.
- Playback details from Android media sessions via ADB where available.
- Sensors for current app, connection transport and Wi-Fi RSSI.
- Buttons for restart and terminating all apps.
- Picture mode select via Sony REST IP Control.
- ADB services: `braviatv_custom.adb_shell`, `adb_pull_push`, `adb_screencap`.
- Automatic discovery through Android TV Remote zeroconf and Sony SSDP.

## Requirements

- Home Assistant with Python 3.10+.
- The TV must support the Android TV Remote Service for push state. If not,
  disable that transport and use ADB/REST fallback.
- For ADB, enable network ADB debugging on the TV and accept the authorization
  prompt once. The integration generates its own ADB key.
- For REST, enable IP Control on the TV and use a pre-shared key.

## Installation

### HACS

1. HACS → Integrations → three-dot menu → **Custom repositories**.
2. Add `https://github.com/j1kwen/hass-braviatv-component` as **Integration**.
3. Install **Sony Bravia TV** and restart Home Assistant.

### Manual

Copy `custom_components/braviatv_custom` into your Home Assistant `config/custom_components`
directory and restart.

## Configuration

Add **Sony Bravia TV** from Settings → Devices & services. Discovered
TVs appear automatically. Choose which transports to enable and complete the
Android TV Remote pairing by entering the PIN shown on the TV.

### Discovery

Home Assistant can discover the TV through three channels:

- **Android TV Remote mDNS** (`_androidtvremote2._tcp.local.`): the TV must be
  awake with the Android TV Remote Service running.
- **Sony SSDP** (`urn:schemas-sony-com:service:ScalarWebAPI:1`): IP Control and
  UPnP/SSDP must be enabled on the TV.
- **DHCP**: updates the host of an already configured TV when its IP changes.
  It does not discover new TVs.

mDNS and SSDP use multicast and require the TV and Home Assistant to be on the
same Layer 2 network. If your router or Wi-Fi access point blocks multicast
between clients, discovery will not work — add the TV manually with its IP
address instead.

Options let you change the fallback poll interval, enable/disable ADB logcat
events, and add extra app names to the source list.

## Limitations

- Sony cloud-only commands (sleep timer, Picture Off, on-screen search, deep
  links) are not available on TVs that do not support BRAVIA Connect.
- True video signal/HDR format and remote battery require the newer gRPC
  protocol and are not available here.
- The HA TV Agent requires Android 12+ and is not supported on Android 10 TVs.
