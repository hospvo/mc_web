import json
from urllib.parse import urlparse

from http_client import get_json

MODRINTH_API = "https://api.modrinth.com/v2/project"


def get_server_loader_and_version(server):
    """Vrátí loader (typ buildu, např. "paper") a MC verzi serveru."""
    build = server.build_version
    return build.build_type.name.lower(), build.mc_version


def extract_slug_from_url(url):
    """Extract the project slug from a Modrinth URL."""
    parsed = urlparse(url or "")
    path_parts = parsed.path.strip("/").split("/")
    if parsed.netloc != "modrinth.com" or len(path_parts) < 2 or path_parts[0] != "plugin":
        raise ValueError("Podporované jsou jen adresy ve tvaru https://modrinth.com/plugin/nazev")
    return path_parts[1]


def get_modrinth_versions(slug, **filters):
    return get_json(f"{MODRINTH_API}/{slug}/version", **filters)


def get_modrinth_plugin_info(slug):
    """Základní údaje o pluginu a jeho autoři."""
    return {
        "basic_info": get_json(f"{MODRINTH_API}/{slug}"),
        "team": [member["user"] for member in get_json(f"{MODRINTH_API}/{slug}/members")],
    }


def find_version(slug, download_url):
    """Verze projektu, ke které soubor patří. Adresu mimo projekt na Modrinthu odmítne."""
    for version in get_modrinth_versions(slug):
        if any(file["url"] == download_url for file in version["files"]):
            return version
    raise ValueError("Soubor k tomuto projektu na Modrinthu nepatří")


def latest_file(slug, server):
    """Adresa souboru a verze nejnovějšího vydání pro daný server, jinak (None, None)."""
    loader, mc_version = get_server_loader_and_version(server)
    versions = get_modrinth_versions(
        slug, loaders=json.dumps([loader]), game_versions=json.dumps([mc_version])
    )
    return (pick_file(versions[0], loader), versions[0]) if versions else (None, None)


def pick_file(version, loader):
    """Vybere správný soubor pro loader z files[]"""
    files = version["files"]
    for file in files:
        if loader in file["filename"].lower():
            return file["url"]
    for file in files:
        if file["primary"]:
            return file["url"]
    return files[0]["url"]


def handle_web_request(url, server):
    """Najde plugin podle adresy a vybere verzi pro server."""
    try:
        slug = extract_slug_from_url(url)
        loader, mc_version = get_server_loader_and_version(server)
        info = get_modrinth_plugin_info(slug)

        download_url, version = latest_file(slug, server)
        compatible = version is not None
        if not compatible:
            versions = get_modrinth_versions(slug, loaders=json.dumps([loader]))
            if not versions:
                raise ValueError(f"Plugin nemá žádnou verzi pro loader '{loader}'")
            version = versions[0]
            download_url = pick_file(version, loader)

        return {
            "success": True,
            "download_url": download_url,
            "plugin_name": info["basic_info"]["title"],
            "info": {"latest_version": {key: version[key] for key in ("version_number", "changelog", "loaders", "game_versions")}},
            "compatible": compatible,
            "reason": "" if compatible else (
                f"Pro loader '{loader}' a Minecraft {mc_version} plugin nevyšel. "
                f"Nabízená verze je pro {', '.join(version['game_versions'])}."
            ),
        }
    except Exception as e:
        return {"success": False, "error": str(e)}
