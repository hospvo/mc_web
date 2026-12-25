"""Hráčské prvky webu: wrap, síň slávy, profily, živé karty serverů a creeper.

Modul se zapíná v .env hodnotou COMMUNITY_FEATURES=true. Bez ní se web chová,
jako by tu nebyl: nevzniknou žádné adresy, odkazy ani sběr statistik.
"""
from app_config import get_config_bool
from models import db
from .models import HallRecord, PlayerStatSnapshot  # tabulky znají obě verze webu kvůli migracím


def is_enabled():
    return get_config_bool("COMMUNITY_FEATURES")


def init_app(app):
    """Zaregistruje modul, pokud je zapnutý. Šablony se ptají na community_enabled."""
    enabled = is_enabled()
    app.context_processor(lambda: {"community_enabled": enabled})
    if enabled:
        from .routes import community_bp
        app.register_blueprint(community_bp)


def start(app):
    """Založí chybějící tabulky a spustí pravidelný sběr herních statistik na pozadí."""
    with app.app_context():
        for model in (PlayerStatSnapshot, HallRecord):
            model.__table__.create(db.engine, checkfirst=True)
    if is_enabled():
        from . import collector
        collector.start(app)
