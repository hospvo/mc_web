import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
ENV_PATH = PROJECT_ROOT / ".env"


def _load_env_file(path=ENV_PATH):
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")

        if key and key not in os.environ:
            os.environ[key] = value


def get_config_value(key, default=None):
    return os.environ.get(key, default)


def get_config_bool(key, default=False):
    value = os.environ.get(key)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def get_config_int(key, default):
    value = os.environ.get(key)
    if value is None or value == "":
        return default
    try:
        return int(value)
    except ValueError:
        return default


_load_env_file()

SECRET_KEY = os.environ["SECRET_KEY"]
DATABASE_URI = get_config_value("DATABASE_URI", "sqlite:///db.sqlite3")

BASE_SERVERS_PATH = get_config_value(
    "BASE_SERVERS_PATH",
    r"C:\Users\hospv\Documents\minecraft_server"
)
BASE_PLUGIN_PATH = get_config_value(
    "BASE_PLUGIN_PATH",
    r"C:\Users\hospv\Documents\minecraft_plugins"
)
BASE_BUILD_PATH = get_config_value(
    "BASE_BUILD_PATH",
    r"C:\Users\hospv\Documents\minecraft_builds"
)
BASE_MODS_PATH = get_config_value(
    "BASE_MODS_PATH",
    r"C:\Users\hospv\Documents\minecraft_mods"
)

MINECRAFT_JAVA_PATH = get_config_value("MINECRAFT_JAVA_PATH", "java")
PORT_RANGE_START = get_config_int("PORT_RANGE_START", 25566)
PORT_RANGE_END = get_config_int("PORT_RANGE_END", 30000)

WEB_HOST = get_config_value("WEB_HOST", "127.0.0.1")
WEB_PORT = get_config_int("WEB_PORT", 5000)
WEB_DEBUG = get_config_bool("WEB_DEBUG")

SERVER_STOP_TIMEOUT = get_config_int("SERVER_STOP_TIMEOUT", 120)

# Jediné místo, kde se určuje, co server dané úrovně dostane
SERVICE_LEVELS = {
    1: {"label": "Basic", "cores": 2, "ram_gb": 4, "disk_gb": 20},
    2: {"label": "Advanced", "cores": 4, "ram_gb": 6, "disk_gb": 30},
    3: {"label": "Premium", "cores": 6, "ram_gb": 8, "disk_gb": 50},
}

MOD_LOADERS = {
    "FABRIC", "FORGE", "NEOFORGE", "QUILT", "BABRIC", "BTA",
    "JAVA_AGENT", "LEGACY_FABRIC", "LITELOADER", "MODLOADER",
    "NILLOADER", "ORNITHE", "RIFT", "RISUGAMI",
}
PLUGIN_LOADERS = {"BUKKIT", "FOLIA", "PAPER", "PURPUR", "SPIGOT", "SPONGE"}

JAVA_LOADER_ARGS = {
    "FORGE": [
        "-XX:+UseG1GC", "-XX:+ParallelRefProcEnabled", "-XX:MaxGCPauseMillis=200",
        "-XX:+UnlockExperimentalVMOptions", "-XX:+DisableExplicitGC", "-XX:+AlwaysPreTouch",
    ],
}
