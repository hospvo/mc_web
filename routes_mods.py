import json
import os
import shutil
import tempfile
import zipfile
from datetime import datetime
from functools import wraps
from urllib.parse import urlparse

import requests
from flask import Blueprint, abort, jsonify, request, send_file
from flask_login import current_user, login_required

from app_config import BASE_MODS_PATH, PLUGIN_LOADERS
from http_client import download_file, get_json, url_filename
from mc_server import (
    find_server_process,
    get_json_body,
    get_server_paths,
    is_mod_server,
    replace_server_file,
    server_manager_required,
    user_can_manage_server,
    user_can_view_player_server,
)
from models import Mod, ModPack, ModUpdateLog, Server, db
from plugin_instaler_modrinth import (
    MODRINTH_API,
    find_version,
    get_modrinth_versions,
    get_server_loader_and_version,
    latest_file,
    pick_file,
)

BASE_MODPACKS_PATH = os.path.join(BASE_MODS_PATH, "data", "modpacks")
MODRINTH_PROJECT_TYPES = {'mod', 'plugin', 'resourcepack', 'datapack', 'modpack', 'shader'}

mods_api = Blueprint("mods_api", __name__)


def mod_server_required(view):
    """Pustí dál jen správce serveru s podporou módů a předá view tento server."""
    @wraps(view)
    @server_manager_required
    def wrapper(server_id):
        server = Server.query.get(server_id)
        if not is_mod_server(server):
            return jsonify({"error": "Server nepodporuje módy"}), 400
        return view(server)
    return wrapper


# ---- Modrinth ----

def extract_modrinth_slug(url):
    """Vrátí slug z URL typu https://modrinth.com/mod/<slug> nebo /plugin/<slug>"""
    parsed = urlparse(url or "")
    parts = parsed.path.strip("/").split("/")
    if parsed.netloc != "modrinth.com" or len(parts) < 2 or parts[0] not in MODRINTH_PROJECT_TYPES:
        raise ValueError("Neplatná Modrinth URL - očekáváno https://modrinth.com/mod/<nazev>")
    return parts[1]


def get_modrinth_info(slug):
    """Vrátí projekt z Modrinthu, jeho verze a autory - funguje pro mody i pluginy."""
    project = get_json(f"{MODRINTH_API}/{slug}")
    versions = get_modrinth_versions(slug)
    return {
        "project": project,
        "versions": versions,
        "team": [member["user"]["username"] for member in get_json(f"{MODRINTH_API}/{slug}/members")],
        "project_type": project["project_type"],
        "can_be_plugin": any(loader.upper() in PLUGIN_LOADERS for version in versions for loader in version["loaders"]),
        "client_side": project["client_side"],
        "server_side": project["server_side"],
    }


def pick_best_version(versions, loader, mc_version):
    """Nejnovější verze pro loader i Minecraft, jinak pro loader, jinak pro Minecraft, jinak jakákoli."""
    return max(versions, default=None, key=lambda version: (
        loader in version["loaders"],
        mc_version in version["game_versions"],
        version["date_published"],
    ))


# ---- Knihovna módů a instalace na server ----

def mod_is_compatible(mod, server):
    loader, mc_version = get_server_loader_and_version(server)
    return (
        loader in json.loads(mod.supported_loaders or "[]")
        and mc_version in json.loads(mod.minecraft_versions or "[]")
    )


def get_or_download_mod(slug, download_url):
    """Vrátí mod z knihovny podle souboru na Modrinthu, chybějící stáhne."""
    mod = Mod.query.filter_by(download_url=download_url).first()
    if mod:
        return mod

    version = find_version(slug, download_url)
    info = get_modrinth_info(slug)
    project = info["project"]
    mod = Mod(
        name=project["slug"],
        display_name=project["title"],
        version=version["version_number"],
        author=", ".join(info["team"]),
        description=project["description"],
        file_path=download_file(
            download_url,
            os.path.join(BASE_MODS_PATH, "mods", "core", version["id"], url_filename(download_url)),
        ),
        download_url=download_url,
        source="modrinth",
        category=", ".join(project["categories"]),
        loader=version["loaders"][0],
        minecraft_version=version["game_versions"][0],
        supported_loaders=json.dumps(version["loaders"]),
        minecraft_versions=json.dumps(version["game_versions"]),
        can_be_plugin=info["can_be_plugin"],
        project_type=info["project_type"],
        client_side=info["client_side"],
        server_side=info["server_side"],
    )
    db.session.add(mod)
    db.session.flush()
    return mod


def server_mods_dir(server):
    return os.path.join(get_server_paths(server.id)['server_path'], "mods")


def log_mod_action(mod, action, server, version_from=None, version_to=None):
    db.session.add(ModUpdateLog(
        mod_id=mod.id,
        user_id=current_user.id,
        action=action,
        version_from=version_from,
        version_to=version_to,
        notes=f"Server {server.name}"
    ))


def install_mod_to_server(mod, server):
    """Zkopíruje mod na server a zapíše ho do databáze. Vrací JSON odpověď."""
    if any(installed.name == mod.name for installed in server.mods):
        return jsonify({
            "success": False,
            "mod_exists": True,
            "mod_id": mod.id,
            "mod_name": mod.display_name or mod.name,
            "error": f"Mod {mod.display_name or mod.name} je již nainstalován na tomto serveru."
        }), 409

    os.makedirs(server_mods_dir(server), exist_ok=True)
    shutil.copy2(mod.file_path, server_mods_dir(server))
    server.mods.append(mod)
    log_mod_action(mod, "install", server, version_to=mod.version)
    db.session.commit()
    return jsonify({
        "success": True,
        "mod_id": mod.id,
        "message": f"Mod {mod.display_name or mod.name} byl nainstalován na server {server.name}"
    })


@mods_api.errorhandler(OSError)
def handle_file_or_network_error(error):
    """Chyby disku a sítě (včetně requests) vrátí jako JSON, databázi nechá beze změny."""
    db.session.rollback()
    return jsonify({"success": False, "error": str(error)}), 500


@mods_api.errorhandler(ValueError)
def handle_invalid_value(error):
    db.session.rollback()
    return jsonify({"success": False, "error": str(error)}), 400


@mods_api.route("/api/mods/installed")
@mod_server_required
def get_installed_mods(server):
    return jsonify([{
        "id": mod.id,
        "name": mod.name,
        "display_name": mod.display_name or mod.name,
        "version": mod.version,
        "author": mod.author,
        "is_active": True,
        "installed_at": None,
        "description": mod.description,
        "loader": mod.loader,
        "minecraft_version": mod.minecraft_version
    } for mod in server.mods])


@mods_api.route("/api/mods/available")
@mod_server_required
def get_available_mods(server):
    search = request.args.get("search", "")
    category = request.args.get("category", "all")

    query = Mod.query
    if search:
        query = query.filter(db.or_(
            Mod.name.ilike(f"%{search}%"),
            Mod.display_name.ilike(f"%{search}%"),
            Mod.description.ilike(f"%{search}%")
        ))
    if category != "all":
        query = query.filter_by(category=category)

    return jsonify([{
        "id": mod.id,
        "name": mod.name,
        "display_name": mod.display_name or mod.name,
        "version": mod.version,
        "author": mod.author,
        "description": mod.description,
        "category": mod.category,
        "loader": mod.loader,
        "minecraft_version": mod.minecraft_version,
        "supported_loaders": json.loads(mod.supported_loaders),
        "minecraft_versions": json.loads(mod.minecraft_versions),
        "project_type": mod.project_type or "mod",
        "can_be_plugin": bool(mod.can_be_plugin),
    } for mod in query.all() if mod_is_compatible(mod, server)])


@mods_api.route("/api/mods/install", methods=["POST"])
@mod_server_required
def install_mod(server):
    mod = Mod.query.get_or_404(get_json_body().get("mod_id"))
    if not mod_is_compatible(mod, server):
        return jsonify({"error": "Mod není určený pro loader nebo verzi Minecraftu tohoto serveru"}), 400
    return install_mod_to_server(mod, server)


@mods_api.route("/api/mods/uninstall", methods=["POST"])
@mod_server_required
def uninstall_mod(server):
    mod = Mod.query.get_or_404(get_json_body().get("mod_id"))
    if mod not in server.mods:
        return jsonify({"error": "Mod not installed"}), 400

    mod_path = os.path.join(server_mods_dir(server), os.path.basename(mod.file_path))
    if os.path.exists(mod_path):
        os.remove(mod_path)

    server.mods.remove(mod)
    log_mod_action(mod, "uninstall", server, version_from=mod.version)
    db.session.commit()
    return jsonify({"success": True, "message": "Mod uninstalled successfully"})


@mods_api.route("/api/mods/check-updates")
@mod_server_required
def check_mod_updates(server):
    updates = []
    for mod in server.mods:
        if mod.source != "modrinth":
            continue
        try:
            download_url, version = latest_file(mod.name, server)
        except requests.RequestException as e:
            print(f"Kontrola aktualizace modu {mod.name} selhala: {e}")
            continue
        if download_url not in (None, mod.download_url):
            updates.append({
                "mod_id": mod.id,
                "name": mod.display_name or mod.name,
                "current_version": mod.version,
                "new_version": version["version_number"],
                "changelog": version["changelog"]
            })
    return jsonify(updates)


@mods_api.route("/api/mods/update", methods=["POST"])
@mod_server_required
def update_mod(server):
    """Vymění mod na serveru za nejnovější kompatibilní verzi z Modrinthu."""
    mod = Mod.query.get_or_404(get_json_body().get("mod_id"))
    if mod not in server.mods:
        return jsonify({"success": False, "error": "Mod not installed"}), 400
    if find_server_process(server.id):
        return jsonify({"success": False, "error": "Před aktualizací server vypněte"}), 400

    download_url, _ = latest_file(mod.name, server)
    if download_url in (None, mod.download_url):
        return jsonify({"success": False, "error": "Mod je aktuální"}), 400

    new_mod = get_or_download_mod(mod.name, download_url)
    replace_server_file(server_mods_dir(server), mod.file_path, new_mod.file_path)
    server.mods.remove(mod)
    server.mods.append(new_mod)
    log_mod_action(new_mod, "update", server, version_from=mod.version, version_to=new_mod.version)
    db.session.commit()
    return jsonify({"success": True, "message": f"Mod aktualizován na verzi {new_mod.version}"})


@mods_api.route("/api/mods/install-from-url", methods=["POST"])
@mod_server_required
def install_mod_from_url(server):
    data = get_json_body()
    if not data.get("url") or not data.get("download_url"):
        return jsonify({"success": False, "error": "Chybí parametry"}), 400

    mod = get_or_download_mod(extract_modrinth_slug(data["url"]), data["download_url"])
    return install_mod_to_server(mod, server)


@mods_api.route("/api/mods/get-download-info", methods=["POST"])
@mod_server_required
def get_mod_download_info(server):
    info = get_modrinth_info(extract_modrinth_slug(get_json_body().get("url")))
    loader, mc_version = get_server_loader_and_version(server)
    version = pick_best_version(info["versions"], loader, mc_version)
    if not version:
        return jsonify({"success": False, "error": "Projekt nemá žádnou verzi ke stažení"}), 404

    reason = ""
    if loader not in version["loaders"]:
        reason = f"Mod nepodporuje loader '{loader}'. Dostupné: {', '.join(version['loaders'])}"
    elif mc_version not in version["game_versions"]:
        reason = f"Mod nepodporuje Minecraft verzi '{mc_version}'. Dostupné: {', '.join(version['game_versions'])}"

    return jsonify({
        "success": True,
        "mod_name": info["project"]["title"],
        "download_url": pick_file(version, loader),
        "info": {"latest_version": {key: version[key] for key in ("version_number", "changelog", "loaders", "game_versions")}},
        "compatible": not reason,
        "reason": reason,
        "project_type": info["project_type"],
        "can_be_plugin": info["can_be_plugin"]
    })


def write_mods_zip(target, mods):
    """Zapíše jary módů do ZIPu; každé jméno souboru jen jednou."""
    files = {os.path.basename(mod.file_path): mod.file_path for mod in mods}
    with zipfile.ZipFile(target, "w") as archive:  # jar už komprimovaný je
        for filename, path in files.items():
            archive.write(path, filename)


@mods_api.route("/api/mods/client-pack/download")
@login_required
def download_client_pack():
    server = Server.query.get_or_404(request.args.get("server_id", type=int))
    if not user_can_view_player_server(server):
        abort(403)

    client_mods = [mod for mod in server.mods if mod.client_side != 'unsupported']
    if not client_mods:
        return jsonify({"error": "No client mod files were found for this server"}), 404

    archive = tempfile.TemporaryFile()
    write_mods_zip(archive, client_mods)
    archive.seek(0)
    return send_file(
        archive,
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"{server.name}_client_mods.zip"
    )


#============ modpacks managment =========#
def create_modpack_zip(server_id, name, mods):
    """Vytvoří ZIP modpacku a vrátí jeho cestu."""
    folder = os.path.join(BASE_MODPACKS_PATH, str(server_id))
    os.makedirs(folder, exist_ok=True)
    safe_name = "".join(c for c in name if c.isalnum() or c in ' -_').strip().replace(' ', '_')
    zip_path = os.path.join(folder, f"{safe_name}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.zip")
    write_mods_zip(zip_path, mods)
    return zip_path


@mods_api.route('/api/modpacks/create', methods=['POST'])
@mod_server_required
def create_modpack(server):
    """Vytvoří nový modpack z vybraných módů"""
    data = get_json_body()
    mods = Mod.query.filter(Mod.id.in_(data.get('mod_ids') or [])).all()
    if not data.get('name') or not mods:
        return jsonify({'success': False, 'error': 'Chybí povinné údaje'}), 400

    zip_path = create_modpack_zip(server.id, data['name'], mods)
    modpack = ModPack(
        name=data['name'],
        description=data.get('description', ''),
        server_id=server.id,
        author_id=current_user.id,
        file_path=zip_path,
        file_size=os.path.getsize(zip_path),
        mods=mods
    )
    db.session.add(modpack)
    db.session.commit()

    return jsonify({
        'success': True,
        'message': f'Modpack "{modpack.name}" byl úspěšně vytvořen',
        'modpack_id': modpack.id,
        'file_size': modpack.file_size,
        'mod_count': len(mods)
    })


@mods_api.route('/api/modpacks/list')
@login_required
def list_modpacks():
    """Vrátí seznam modpacků pro daný server"""
    server_id = request.args.get('server_id', type=int)
    if not server_id:
        return jsonify({'error': 'Chybí server_id'}), 400

    server = Server.query.get_or_404(server_id)

    # Ověření přístupu
    if not user_can_view_player_server(server):
        abort(403)

    modpacks = ModPack.query.filter_by(server_id=server_id).order_by(ModPack.created_at.desc()).all()

    result = []
    for pack in modpacks:
        result.append({
            'id': pack.id,
            'name': pack.name,
            'description': pack.description,
            'author': pack.author.username,
            'created_at': pack.created_at.strftime('%d.%m.%Y %H:%M'),
            'file_size': pack.file_size,
            'download_count': pack.download_count,
            'mod_count': len(pack.mods),
            'mods': [{
                'id': mod.id,
                'name': mod.display_name or mod.name,
                'version': mod.version
            } for mod in pack.mods]
        })

    return jsonify(result)

@mods_api.route('/api/modpacks/download/<int:pack_id>')
@login_required
def download_modpack(pack_id):
    """Stáhne modpack jako ZIP soubor"""
    modpack = ModPack.query.get_or_404(pack_id)

    # Ověření přístupu k serveru
    server = modpack.server
    if not user_can_view_player_server(server):
        abort(403)

    if not os.path.exists(modpack.file_path):
        return jsonify({'error': 'Soubor modpacku nebyl nalezen'}), 404

    # Inkrementovat počítadlo stažení
    modpack.download_count += 1
    db.session.commit()

    # Odeslat soubor
    safe_filename = f"{modpack.name.replace(' ', '_')}.zip"
    return send_file(
        modpack.file_path,
        as_attachment=True,
        download_name=safe_filename,
        conditional=True
    )


@mods_api.route('/api/modpacks/delete/<int:pack_id>', methods=['DELETE'])
@login_required
def delete_modpack(pack_id):
    """Smaže modpack"""
    modpack = ModPack.query.get_or_404(pack_id)
    if not user_can_manage_server(modpack.server):
        abort(403)

    zip_path = modpack.file_path
    db.session.delete(modpack)
    db.session.commit()
    if os.path.exists(zip_path):
        os.remove(zip_path)

    return jsonify({'success': True, 'message': 'Modpack byl smazán'})


@mods_api.route('/api/modpacks/update/<int:pack_id>', methods=['PUT'])
@login_required
def update_modpack(pack_id):
    """Aktualizuje existující modpack"""
    modpack = ModPack.query.get_or_404(pack_id)
    if not user_can_manage_server(modpack.server):
        abort(403)

    data = get_json_body()
    mods = Mod.query.filter(Mod.id.in_(data.get('mod_ids') or [])).all()
    if not data.get('name') or not mods:
        return jsonify({'success': False, 'error': 'Chybí povinné údaje'}), 400

    old_zip_path = modpack.file_path
    modpack.name = data['name']
    modpack.description = data.get('description', '')
    modpack.mods = mods
    modpack.file_path = create_modpack_zip(modpack.server_id, modpack.name, mods)
    modpack.file_size = os.path.getsize(modpack.file_path)
    db.session.commit()

    if os.path.exists(old_zip_path):
        os.remove(old_zip_path)

    return jsonify({
        'success': True,
        'message': f'Modpack "{modpack.name}" byl úspěšně aktualizován',
        'file_size': modpack.file_size,
        'mod_count': len(mods)
    })
