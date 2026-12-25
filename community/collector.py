"""Čte statistiky hráčů ze složky světa a ukládá jejich měsíční otisky."""
import glob
import json
import os
import threading
import time
import uuid as uuid_lib
from datetime import datetime

from sqlalchemy.exc import IntegrityError

from mc_server import get_server_paths, get_server_properties_path, parse_server_properties_file
from models import MinecraftPlayerIdentity, Server, db
from .models import PlayerStatSnapshot

COLLECT_EVERY = 30 * 60  # sekundy mezi pravidelnými sběry
FRESH_FOR = 60  # při otevření stránky se nesbírá častěji

_lock = threading.Lock()
_seen_files = {}  # (server_id, cesta) -> čas změny naposledy uloženého souboru
_collected_at = {}  # server_id -> čas posledního sběru


def _short(name):
    return name.removeprefix('minecraft:')


def reduce_stats(raw):
    """Z celého souboru statistik nechá jen to, z čeho čerpá wrap a síň slávy."""
    stats = raw.get('stats', {})

    def section(name):
        return {_short(key): value for key, value in stats.get(f'minecraft:{name}', {}).items()}

    custom = section('custom')
    if 'play_time' not in custom:  # Minecraft 1.13–1.16
        custom['play_time'] = custom.pop('play_one_minute', 0)
    return {
        'custom': custom,
        'mined': section('mined'),
        'killed': section('killed'),
        'killed_by': section('killed_by'),
        'crafted': {'total': sum(section('crafted').values())},
    }


def _world_path(server_id):
    server_path = os.path.realpath(get_server_paths(server_id)['server_path'])
    level = parse_server_properties_file(get_server_properties_path(server_id)).get('level-name') or 'world'
    world = os.path.realpath(os.path.join(server_path, level))
    if os.path.commonpath([server_path, world]) != server_path:
        raise ValueError('Složka světa leží mimo složku serveru')
    return server_path, world


def _known_names(server_id, server_path):
    """Jména podle UUID: propojené účty mají přednost před mezipamětí serveru."""
    names = {}
    try:
        with open(os.path.join(server_path, 'usercache.json'), encoding='utf-8') as cache:
            names = {entry['uuid'].lower(): entry['name'] for entry in json.load(cache)}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    for identity in MinecraftPlayerIdentity.query.filter_by(server_id=server_id):
        names[identity.minecraft_uuid] = identity.minecraft_name
    return names


def _save_player(server_id, player_uuid, name, data):
    now = datetime.now()
    row = PlayerStatSnapshot.query.filter_by(
        server_id=server_id, minecraft_uuid=player_uuid, month=now.strftime('%Y-%m')).first()
    if not row:
        row = PlayerStatSnapshot(
            server_id=server_id, minecraft_uuid=player_uuid, month=now.strftime('%Y-%m'))
        db.session.add(row)
    row.minecraft_name = name[:32]
    row.taken_at = datetime.utcnow()
    row.data = json.dumps(data, ensure_ascii=False)


def collect_server(server_id):
    """Uloží změněné statistiky jednoho serveru."""
    server_path, world = _world_path(server_id)
    # Od Minecraftu 26.1 leží statistiky v players/stats
    files = glob.glob(os.path.join(glob.escape(world), 'stats', '*.json'))
    files += glob.glob(os.path.join(glob.escape(world), 'players', 'stats', '*.json'))

    changed = {}
    for path in files:
        try:
            modified = os.path.getmtime(path)
            if _seen_files.get((server_id, path)) != modified:
                changed[path] = modified
        except OSError:
            continue
    if not changed:
        return

    names = _known_names(server_id, server_path)
    saved = {}
    for path, modified in changed.items():
        try:
            player_uuid = str(uuid_lib.UUID(os.path.splitext(os.path.basename(path))[0]))
            with open(path, encoding='utf-8') as stats_file:
                data = reduce_stats(json.load(stats_file))
        except (OSError, ValueError, AttributeError):
            continue  # soubor server právě přepisuje, zkusí se příště
        _save_player(server_id, player_uuid, names.get(player_uuid) or f'Hráč {player_uuid[:4]}', data)
        saved[(server_id, path)] = modified

    try:
        db.session.commit()
    except IntegrityError:  # stejný řádek mezitím uložil jiný proces
        db.session.rollback()
        return
    _seen_files.update(saved)


def refresh(server_id, max_age=FRESH_FOR):
    """Sběr při otevření stránky, aby byla čísla čerstvá. Chyba stránku neshodí."""
    with _lock:
        if time.time() - _collected_at.get(server_id, 0) < max_age:
            return
        _collected_at[server_id] = time.time()
        try:
            collect_server(server_id)
        except Exception as error:
            db.session.rollback()
            print(f"[KOMUNITA] Sběr statistik serveru {server_id} selhal: {error}")


def _run(app):
    from .records import update_records
    while True:
        with app.app_context():
            try:
                server_ids = [server.id for server in Server.query.all()]
            except Exception as error:
                print(f"[KOMUNITA] Nelze načíst servery: {error}")
                server_ids = []
            for server_id in server_ids:
                refresh(server_id, max_age=0)
                try:
                    update_records(server_id)
                except Exception as error:
                    db.session.rollback()
                    print(f"[KOMUNITA] Rekordy serveru {server_id} selhaly: {error}")
        time.sleep(COLLECT_EVERY)


def start(app):
    threading.Thread(target=_run, args=(app,), daemon=True).start()
