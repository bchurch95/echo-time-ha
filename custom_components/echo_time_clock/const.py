"""Constants for the Echo Time Clock integration."""

DOMAIN = "echo_time_clock"
DEFAULT_PORT = 8787
DEFAULT_SCAN_INTERVAL = 5

CONF_HOST = "host"
CONF_PORT = "port"
CONF_NAME = "name"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_ESPHOME_KEY = "esphome_key"
CONF_ESPHOME_PORT = "esphome_port"
DEFAULT_ESPHOME_PORT = 6053

CLOCKFACES: dict[str, str] = {
    "BLUSH_BAUHAUS": "Blush Bauhaus",
    "CHRONOGRAPH": "Chronograph",
    "HAIRLINE_OLED": "Hairline OLED",
    "FLOAT_3D": "Float 3D",
    "POP_OUTLINE": "Pop Outline",
    "CIRCADIAN_DAWN": "Circadian Dawn",
    "IMMICH_PHOTO": "Immich Photos",
    "ROMAN_DARK": "Roman Dark",
    "PERIMETER_DOT_OLED": "Dot OLED",
    "IMPRESSIONIST": "Impressionist",
    "BLOSSOM": "Blossom",
    "TWILIGHT_ALPINE": "Twilight Alpine",
    "FLUID_SILK": "Fluid Silk",
    "HAPPY_CLOUD": "Sunny Cloud",
}

CLOCKFACE_LABELS = list(CLOCKFACES.values())
LABEL_TO_CLOCKFACE_ID = {v: k for k, v in CLOCKFACES.items()}

SERVICE_START_TIMER = "start_timer"
SERVICE_PAUSE_TIMER = "pause_timer"
SERVICE_ADD_TIMER_TIME = "add_timer_time"
SERVICE_CANCEL_TIMER = "cancel_timer"
SERVICE_SET_ALARM = "set_alarm"
SERVICE_RING_ALARM = "ring_alarm"
SERVICE_DISMISS_ALARM = "dismiss_alarm"
SERVICE_SNOOZE_ALARM = "snooze_alarm"
SERVICE_START_SUNRISE = "start_sunrise"
SERVICE_ANNOUNCE = "announce"
SERVICE_SET_VOICE_STATE = "set_voice_state"
SERVICE_PUSH_UPDATE = "push_update"
SERVICE_PAIR_ESPHOME = "pair_esphome"

DAY_NAME_TO_CALENDAR: dict[str, int] = {
    "sun": 1,
    "mon": 2,
    "tue": 3,
    "wed": 4,
    "thu": 5,
    "fri": 6,
    "sat": 7,
}
