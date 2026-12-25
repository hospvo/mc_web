from datetime import datetime

from models import db


class PlayerStatSnapshot(db.Model):
    """Stav statistik hráče ke konci měsíce.

    Minecraft drží jen součty od založení světa. Rozdíl dvou řádků řekne,
    co hráč stihl mezi nimi; řádek běžícího měsíce se průběžně přepisuje.
    """
    __tablename__ = 'player_stat_snapshot'

    id = db.Column(db.Integer, primary_key=True)
    server_id = db.Column(db.Integer, db.ForeignKey('server.id'), nullable=False)
    minecraft_uuid = db.Column(db.String(36), nullable=False)
    minecraft_name = db.Column(db.String(32), nullable=False)
    month = db.Column(db.String(7), nullable=False)  # '2026-12'
    taken_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    data = db.Column(db.Text, nullable=False)  # JSON, viz collector.reduce_stats

    __table_args__ = (
        db.UniqueConstraint('server_id', 'minecraft_uuid', 'month', name='unique_server_player_month'),
    )

    server = db.relationship(
        'Server', backref=db.backref('stat_snapshots', lazy=True, cascade='all, delete-orphan'))


class HallRecord(db.Model):
    """Držitel rekordu v síni slávy. Nový řádek vzniká, jen když se držitel změní."""
    __tablename__ = 'hall_record'

    id = db.Column(db.Integer, primary_key=True)
    server_id = db.Column(db.Integer, db.ForeignKey('server.id'), nullable=False)
    key = db.Column(db.String(30), nullable=False)
    minecraft_uuid = db.Column(db.String(36), nullable=False)
    minecraft_name = db.Column(db.String(32), nullable=False)
    value = db.Column(db.BigInteger, nullable=False)
    previous_name = db.Column(db.String(32))  # prázdné u úplně prvního držitele
    achieved_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    server = db.relationship(
        'Server', backref=db.backref('hall_records', lazy=True, cascade='all, delete-orphan'))
