import glob
import os
import re
import subprocess

from app_config import MINECRAFT_JAVA_PATH
from build_sync import sync_builds
from http_client import download_file, get_json

FORGE_PROMOTIONS_API = "https://files.minecraftforge.net/maven/net/minecraftforge/forge/promotions_slim.json"
FORGE_MAVEN_REPO = "https://maven.minecraftforge.net/net/minecraftforge/forge"
MIN_MINECRAFT_VERSION = (1, 21)  # starší verze se nesynchronizují


def installer_url(mc_version, forge_version):
    version = f"{mc_version}-{forge_version}"
    return f"{FORGE_MAVEN_REPO}/{version}/forge-{version}-installer.jar"


def install_forge(url, folder):
    installer_path = download_file(url, os.path.join(folder, "installer.jar"))
    subprocess.run([MINECRAFT_JAVA_PATH, "-jar", installer_path, "--installServer"], cwd=folder, check=True)
    os.rename(glob.glob(os.path.join(folder, "forge-*.jar"))[0], os.path.join(folder, "server.jar"))


def run_sync():
    candidates = []
    for key, forge_version in get_json(FORGE_PROMOTIONS_API)["promos"].items():
        match = re.fullmatch(r"([\d.]+)-(recommended|latest)", key)
        if not match:
            continue
        candidate = (match.group(1), forge_version)
        is_supported = tuple(map(int, candidate[0].split("."))) >= MIN_MINECRAFT_VERSION
        if is_supported and candidate not in candidates:
            candidates.append(candidate)

    return sync_builds("FORGE", candidates, installer_url, install_forge)


if __name__ == "__main__":
    from app import app
    with app.app_context():
        run_sync()
