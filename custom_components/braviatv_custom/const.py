"""Constants for the Bravia TV Custom integration."""

DOMAIN = "braviatv_custom"

CONF_USE_REMOTE = "use_remote"
CONF_USE_ADB = "use_adb"
CONF_USE_REST = "use_rest"
CONF_ADB_PORT = "adb_port"
CONF_PSK = "psk"
CONF_USE_SSL = "use_ssl"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_APP_LIST = "app_list"
CONF_ENABLE_LOGCAT = "enable_logcat"

DEFAULT_ADB_PORT = 5555
DEFAULT_SCAN_INTERVAL = 10
MIN_SCAN_INTERVAL = 2

DEFAULT_NAME = "Sony Bravia TV"
DEFAULT_CLIENT_ID = "HomeAssistantBraviaCustom"
DEFAULT_NICKNAME = "Home Assistant"

REMOTE_CERT = "braviatv_custom_remote_cert.pem"
REMOTE_KEY = "braviatv_custom_remote_key.pem"
ADB_KEY = "braviatv_custom_adbkey"

PLATFORMS = ["button", "media_player", "remote", "select", "sensor"]

SOURCE_INPUT = "input"
SOURCE_APP = "app"
SOURCE_CHANNEL = "channel"

SERVICE_ADB_SHELL = "adb_shell"
SERVICE_ADB_PULL_PUSH = "adb_pull_push"
SERVICE_ADB_SCREENCAP = "adb_screencap"
