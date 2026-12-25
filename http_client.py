"""Společné volání cizích API a stahování souborů: vždy s časovým limitem."""
import os
from urllib.parse import unquote, urlparse

import requests

HEADERS = {"User-Agent": "mc_web/1.0"}
TIMEOUT = 30


def get_json(url, **params):
    response = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()


def url_filename(url):
    return os.path.basename(unquote(urlparse(url).path))


def download_file(url, path):
    """Stáhne soubor; na cílové cestě se objeví až celý."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    part_path = path + ".part"
    with requests.get(url, headers=HEADERS, timeout=TIMEOUT, stream=True) as response:
        response.raise_for_status()
        with open(part_path, "wb") as part_file:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                part_file.write(chunk)
    os.replace(part_path, path)
    return path
