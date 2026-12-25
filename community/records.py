"""Síň slávy: žebříčky od začátku světa a hlídání, kdy rekord změní držitele."""
import threading

from models import db
from .insights import ON_FOOT, load_players, longest_session, longest_streak
from .models import HallRecord
from .names import distance, duration, number, plural

_lock = threading.Lock()


def _count(one, few, many):
    return lambda value: f'{number(value)}\u00a0{plural(value, one, few, many)}'


# klíč, název, z čeho se počítá, jak se hodnota vypíše
RECORDS = [
    ('hours', 'Nejvíc času ve hře', lambda p: round(p.hours * 3600), lambda v: _count('hodina', 'hodiny', 'hodin')(v // 3600)),
    ('longest', 'Nejdelší sezení', lambda p: getattr(longest_session(p.sessions), 'seconds', 0), duration),
    ('streak', 'Nejvíc dní po sobě', lambda p: longest_streak(p.sessions), _count('den', 'dny', 'dní')),
    ('mined', 'Nejvíc vykopaných bloků', lambda p: p.total('mined'), _count('blok', 'bloky', 'bloků')),
    ('foot', 'Nejdál po svých', lambda p: p.custom(*ON_FOOT), distance),
    ('elytra', 'Nejdál na elytrách', lambda p: p.custom('aviate_one_cm'), distance),
    ('kills', 'Nejvíc zabitých mobů', lambda p: p.custom('mob_kills'), _count('mob', 'mobové', 'mobů')),
    ('deaths', 'Nejvíc smrtí', lambda p: p.custom('deaths'), _count('smrt', 'smrti', 'smrtí')),
    ('creeper', 'Nejoblíbenější oběť creeperů', lambda p: p.stats['killed_by'].get('creeper', 0) if p.stats else 0,
     _count('výbuch', 'výbuchy', 'výbuchů')),
    ('jumps', 'Nejvíc skoků', lambda p: p.custom('jump'), _count('skok', 'skoky', 'skoků')),
    ('fish', 'Nejvíc úlovků na prut', lambda p: p.custom('fish_caught'), _count('úlovek', 'úlovky', 'úlovků')),
    ('trades', 'Nejvíc obchodů s vesničany', lambda p: p.custom('traded_with_villager'),
     _count('obchod', 'obchody', 'obchodů')),
]
TITLES = {key: title for key, title, _, _ in RECORDS}
FORMATS = {key: text for key, _, _, text in RECORDS}


def hall(server_id):
    """Pro každý rekord první tři hráči. Rekordy, které ještě nikdo nemá, vynechá."""
    players = load_players(server_id)
    boards = []
    for key, title, value_of, text in RECORDS:
        scores = sorted(((value_of(p), p) for p in players), key=lambda row: -row[0])
        places = [{'player': p, 'value': value, 'text': text(value)} for value, p in scores[:3] if value > 0]
        if places:
            boards.append({'key': key, 'title': title, 'places': places})
    return boards


def update_records(server_id):
    """Zapíše nové držitele. Při shodě zůstává rekord tomu, kdo ho měl dřív."""
    with _lock:  # dva současní návštěvníci by jinak zapsali stejnou změnu dvakrát
        return _update_records(server_id)


def _update_records(server_id):
    boards = hall(server_id)
    for board in boards:
        last = (HallRecord.query.filter_by(server_id=server_id, key=board['key'])
                .order_by(HallRecord.id.desc()).first())
        top = board['places'][0]
        if last and last.minecraft_uuid == top['player'].uuid:
            last.value, last.minecraft_name = top['value'], top['player'].name
        elif not last or top['value'] > last.value:
            db.session.add(HallRecord(
                server_id=server_id, key=board['key'], value=top['value'],
                minecraft_uuid=top['player'].uuid, minecraft_name=top['player'].name,
                previous_name=last.minecraft_name if last else None,
            ))
    db.session.commit()
    return boards


def recent_changes(server_ids, limit=3):
    """Poslední sesazení z trůnu napříč servery, pro dashboard."""
    rows = (HallRecord.query
            .filter(HallRecord.server_id.in_(server_ids), HallRecord.previous_name.isnot(None))
            .order_by(HallRecord.id.desc()).limit(limit))
    return [{
        'server_id': row.server_id,
        'title': TITLES[row.key],
        'name': row.minecraft_name,
        'previous': row.previous_name,
        'text': FORMATS[row.key](row.value),
    } for row in rows if row.key in TITLES]
