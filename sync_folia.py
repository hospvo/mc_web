from build_sync import sync_papermc_project


def run_sync():
    return sync_papermc_project("FOLIA")


if __name__ == "__main__":
    from app import app
    with app.app_context():
        run_sync()
