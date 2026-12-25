"""Skiny hráčů z Mojangu, uložené u nás, aby je prohlížeče nestahovaly z cizího serveru."""
import base64
import json
import os
import time
import uuid as uuid_lib
from urllib.parse import urlparse

import requests
from flask import current_app

DEFAULT_SKIN = os.path.join(os.path.dirname(__file__), 'static', 'default-skin.png')
PROFILE_URL = 'https://sessionserver.mojang.com/session/minecraft/profile/'
KEEP_FOR = 24 * 3600
RETRY_AFTER = 3600
MAX_SIZE = 512 * 1024
_failed_at = {}  # uuid -> čas posledního neúspěšného pokusu


def _download(player_uuid):
    profile = requests.get(PROFILE_URL + player_uuid.replace('-', ''), timeout=5)
    profile.raise_for_status()
    encoded = next(item['value'] for item in profile.json()['properties'] if item['name'] == 'textures')
    url = urlparse(json.loads(base64.b64decode(encoded))['textures']['SKIN']['url'])
    if url.hostname != 'textures.minecraft.net':
        raise ValueError('Neočekávaná adresa skinu')

    texture = requests.get(f'https://{url.hostname}{url.path}', timeout=5)
    texture.raise_for_status()
    if not texture.content.startswith(b'\x89PNG') or len(texture.content) > MAX_SIZE:
        raise ValueError('Skin není obrázek PNG')
    return texture.content


def skin_file(player_uuid):
    """Cesta ke skinu hráče. Bez skinu (nebo bez oficiálního účtu) vrátí výchozí postavu."""
    if uuid_lib.UUID(player_uuid).version != 4:  # server v offline režimu, Mojang hráče nezná
        return DEFAULT_SKIN

    folder = os.path.join(current_app.instance_path, 'skins')
    path = os.path.join(folder, f'{player_uuid}.png')
    cached = os.path.exists(path)
    if cached and time.time() - os.path.getmtime(path) < KEEP_FOR:
        return path

    if time.time() - _failed_at.get(player_uuid, 0) > RETRY_AFTER:
        try:
            content = _download(player_uuid)
            os.makedirs(folder, exist_ok=True)
            part = f'{path}.{uuid_lib.uuid4().hex}.part'
            with open(part, 'wb') as skin:
                skin.write(content)
            os.replace(part, path)
            return path
        except (requests.RequestException, ValueError, KeyError, StopIteration, OSError) as error:
            _failed_at[player_uuid] = time.time()
            print(f'[KOMUNITA] Skin hráče {player_uuid} se nepodařilo stáhnout: {error}')
    return path if cached else DEFAULT_SKIN
