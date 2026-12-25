from build_sync import sync_builds
from http_client import get_json

FABRIC_META_API = "https://meta.fabricmc.net/v2/versions"


def run_sync():
    installer = get_json(f"{FABRIC_META_API}/installer")[0]["version"]

    candidates = []
    for game in get_json(f"{FABRIC_META_API}/game"):
        if not game["stable"]:
            continue
        loaders = get_json(f"{FABRIC_META_API}/loader/{game['version']}")
        if loaders:
            candidates.append((game["version"], loaders[0]["loader"]["version"]))

    return sync_builds(
        "FABRIC", candidates,
        lambda mc_version, loader: f"{FABRIC_META_API}/loader/{mc_version}/{loader}/{installer}/server/jar",
    )


if __name__ == "__main__":
    from app import app
    with app.app_context():
        run_sync()
