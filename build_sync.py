"""Společná synchronizace serverových buildů pro sync_*.py."""
import os

from app_config import BASE_BUILD_PATH
from http_client import download_file, get_json
from models import BuildType, BuildVersion, db

PAPERMC_API = "https://fill.papermc.io/v3/projects"


def download_server_jar(url, folder):
    download_file(url, os.path.join(folder, "server.jar"))


def sync_builds(name, candidates, resolve_url, install=download_server_jar):
    """
    Doplní chybějící buildy na disk a do databáze.
    candidates: dvojice (verze Minecraftu, číslo buildu)
    resolve_url(verze, build): adresa ke stažení
    install(url, složka): připraví ve složce server.jar
    """
    build_type = BuildType.query.filter_by(name=name).first()
    if not build_type:
        build_type = BuildType(name=name, description=f"{name.title()} server builds")
        db.session.add(build_type)
        db.session.commit()

    known = {(build.mc_version, build.build_number) for build in build_type.versions}
    added, failed = [], []

    for mc_version, build_number in candidates:
        label = f"{mc_version}-{build_number}"
        folder = os.path.join(BASE_BUILD_PATH, name, "versions", label)
        jar_path = os.path.join(folder, "server.jar")
        has_jar = os.path.exists(jar_path)
        in_db = (mc_version, build_number) in known
        if has_jar and in_db:
            continue

        try:
            url = resolve_url(mc_version, build_number)
            if not has_jar:
                print(f"[{name}] Stahuji {label}")
                install(url, folder)
            if not in_db:
                db.session.add(BuildVersion(
                    build_type=build_type,
                    mc_version=mc_version,
                    build_number=build_number,
                    download_url=url,
                    file_path=jar_path,
                ))
                db.session.commit()
            added.append(label)
        except Exception as e:
            db.session.rollback()
            print(f"[{name}] {label} selhalo: {e}")
            failed.append(label)

    message = f"{name}: přidáno {len(added)} buildů"
    if added:
        message += f" ({', '.join(added)})"
    if failed:
        message += f", selhalo {len(failed)} ({', '.join(failed)})"
    print(message)
    return {"new_versions": added, "failed": failed, "message": message}


def sync_papermc_project(name):
    """Nejnovější build každé verze z PaperMC (Paper, Folia)."""
    api = f"{PAPERMC_API}/{name.lower()}"

    def resolve_url(mc_version, build_number):
        build = get_json(f"{api}/versions/{mc_version}/builds/{build_number}")
        return build["downloads"]["server:default"]["url"]

    candidates = [
        (item["version"]["id"], str(max(item["builds"])))
        for item in get_json(f"{api}/versions")["versions"] if item["builds"]
    ]
    return sync_builds(name, candidates, resolve_url)
