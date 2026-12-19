import json
import shutil
from pathlib import Path

from app import app
from app_config import BASE_MODS_PATH, BASE_PLUGIN_PATH
from models import Mod, Plugin, db


ROOT = Path(__file__).resolve().parent

PAPER_SOURCE = ROOT / "minecraft-plugin" / "target" / "MCWebLink.jar"
PAPER_DEST = Path(BASE_PLUGIN_PATH) / "plugins" / "core" / "MCWebLink.jar"

FABRIC_SOURCE = ROOT / "fabric-mod" / "build" / "libs" / "MCWebLink-Fabric-26.2-1.0.0.jar"
FABRIC_DEST = Path(BASE_MODS_PATH) / "mods" / "core" / "MCWebLink-Fabric-26.2.jar"


def copy_if_exists(source, destination):
    if not source.exists():
        print(f"Missing build artifact: {source}")
        return False

    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    print(f"Copied {source.name} -> {destination}")
    return True


def upsert_plugin():
    plugin = Plugin.query.filter_by(name="mcweblink").first()
    if plugin is None:
        plugin = Plugin(name="mcweblink", file_path=str(PAPER_DEST))
        db.session.add(plugin)

    plugin.display_name = "MCWebLink"
    plugin.description = (
        "Propoji Minecraft hrace s webovym uctem a posila na web herni cas, "
        "online stav a posledni aktivitu. Varianta pro Paper, Spigot a Purpur servery."
    )
    plugin.version = "1.0.0"
    plugin.author = "mc_web"
    plugin.file_path = str(PAPER_DEST)
    plugin.plugin_type = "core"
    plugin.compatible_with = "paper,spigot,purpur; minecraft=1.20.x-1.21.x; api=1.20"
    plugin.category = "integration"
    plugin.source = "local"
    plugin.dependencies = json.dumps([], ensure_ascii=True)
    return plugin


def upsert_fabric_mod():
    mod = Mod.query.filter_by(name="mcweblink-fabric-26-2").first()
    if mod is None:
        mod = Mod(name="mcweblink-fabric-26-2", file_path=str(FABRIC_DEST))
        db.session.add(mod)

    mod.display_name = "MCWebLink Fabric"
    mod.description = (
        "Server-side Fabric mod pro propojeni Minecraft hracu s webovym uctem "
        "a zapis playtime statistik na web."
    )
    mod.version = "1.0.0"
    mod.author = "mc_web"
    mod.file_path = str(FABRIC_DEST)
    mod.download_url = None
    mod.source = "local"
    mod.plugin_type = "core"
    mod.can_be_plugin = False
    mod.project_type = "mod"
    mod.category = "integration"
    mod.minecraft_versions = json.dumps(["26.2"], ensure_ascii=True)
    mod.supported_loaders = json.dumps(["fabric"], ensure_ascii=True)
    mod.loader = "fabric"
    mod.minecraft_version = "26.2"
    mod.client_side = "unsupported"
    mod.server_side = "required"
    return mod


def main():
    paper_copied = copy_if_exists(PAPER_SOURCE, PAPER_DEST)
    fabric_copied = copy_if_exists(FABRIC_SOURCE, FABRIC_DEST)

    with app.app_context():
        plugin = upsert_plugin()
        mod = upsert_fabric_mod()
        db.session.commit()
        print(f"Database plugin record: {plugin.display_name} -> {plugin.file_path}")
        print(f"Database mod record: {mod.display_name} -> {mod.file_path}")

    if not paper_copied or not fabric_copied:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
