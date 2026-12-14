"""Names and the meaning of the purifier's numbered settings."""

DOMAIN = "jelly_coway"
DEFAULT_PORT = 9090
CONF_PORT = "port"

# Settings (messages A1010 / A1012, written with A1011)
POWER = "0001"
MODE = "0002"
SPEED = "0003"
LIGHT = "0007"
TIMER = "0008"
SENSITIVITY = "000A"
AIR_QUALITY_LEVEL = ("000E", "002F")
PREFILTER_ALERT = "0018"
MAX2_ALERT = "0019"

MODES = {1: "smart", 2: "sleep"}  # 0 = a manual speed. The 400S has no other mode (it ignores 6).
SENSITIVITIES = {1: "sensitive", 2: "moderate", 3: "insensitive"}
TIMERS = {0: "off", 60: "1_hour", 240: "4_hours", 480: "8_hours"}

# Measurements (message A1020)
PM25 = "0001"
PM10 = "0002"
ILLUMINANCE = "0007"
PREFILTER_USED = "0011"
MAX2_USED = "0012"
