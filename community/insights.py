"""Skládá z otisků statistik a z herních sezení čísla pro wrap, profily a síň slávy."""
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import func

from models import MinecraftPlaySession, MinecraftPlayerIdentity
from .models import PlayerStatSnapshot
from .names import BLOCKS, MOBS, decimal, distance, number, plural, pretty

TICKS_PER_HOUR = 20 * 3600
MIN_HOURS = 0.1  # kdo se jen mihl, do žebříčků nepatří
ON_FOOT = ('walk_one_cm', 'sprint_one_cm', 'crouch_one_cm', 'swim_one_cm',
           'walk_on_water_one_cm', 'walk_under_water_one_cm')
TRAVEL = [
    ('Pěšky a plaváním', ON_FOOT),
    ('Na elytrách', ('aviate_one_cm',)),
    ('Na lodi', ('boat_one_cm',)),
    ('Na koni', ('horse_one_cm',)),
    ('Ve vozíku', ('minecart_one_cm',)),
    ('Na praseti', ('pig_one_cm',)),
    ('Na striderovi', ('strider_one_cm',)),
]


@dataclass
class Session:
    start: datetime  # místní čas
    seconds: int

    @property
    def end(self):
        return self.start + timedelta(seconds=self.seconds)


@dataclass
class Player:
    uuid: str
    name: str
    stats: dict = None  # None = Minecraft o hráči v tomhle období nic nezapsal
    sessions: list = field(default_factory=list)

    def custom(self, *keys):
        return sum(self.stats['custom'].get(key, 0) for key in keys) if self.stats else 0

    def total(self, section):
        return sum(self.stats[section].values()) if self.stats else 0

    def top(self, section, limit=5):
        return Counter(self.stats[section]).most_common(limit) if self.stats else []

    @property
    def session_seconds(self):
        return sum(session.seconds for session in self.sessions)

    @property
    def hours(self):
        """Hodiny od Minecraftu, protože počítá i dobu před propojením účtu."""
        if self.stats and self.stats['custom'].get('play_time'):
            return self.stats['custom']['play_time'] / TICKS_PER_HOUR
        return self.session_seconds / 3600


def _to_local(moment):
    """Čas z databáze (UTC) na místní čas serveru."""
    return moment.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)


def _subtract(current, base):
    """Co přibylo od minulého otisku. Po založení nového světa začínají součty znovu od nuly."""
    if not base or current['custom'].get('play_time', 0) < base['custom'].get('play_time', 0):
        return current
    return {
        section: {
            key: value - base[section].get(key, 0)
            for key, value in values.items() if value > base[section].get(key, 0)
        }
        for section, values in current.items()
    }


def _snapshot_players(server_id, year):
    rows = PlayerStatSnapshot.query.filter_by(server_id=server_id).order_by(PlayerStatSnapshot.month).all()
    by_player = defaultdict(list)
    for row in rows:
        by_player[row.minecraft_uuid].append(row)

    players = {}
    for uuid, history in by_player.items():
        if year:
            inside = [row for row in history if row.month.startswith(f'{year}-')]
            before = [row for row in history if row.month < f'{year}-01']
            if not inside:
                continue
            stats = _subtract(json.loads(inside[-1].data), json.loads(before[-1].data) if before else None)
        else:
            stats = json.loads(history[-1].data)
        players[uuid] = Player(uuid, history[-1].minecraft_name, stats)
    return players


def _sessions_by_player(server_id, year):
    """Sezení propojených hráčů, u ročního pohledu oříznutá na daný rok."""
    pairs = (
        MinecraftPlaySession.query
        .join(MinecraftPlayerIdentity)
        .filter(MinecraftPlayerIdentity.server_id == server_id)
        .add_entity(MinecraftPlayerIdentity)
        .order_by(MinecraftPlaySession.started_at)
    )
    names, result = {}, defaultdict(list)
    for session, identity in pairs:
        start, seconds = _to_local(session.started_at), session.duration_seconds or 0
        if year:
            end = min(start + timedelta(seconds=seconds), datetime(year + 1, 1, 1))
            start = max(start, datetime(year, 1, 1))
            seconds = int((end - start).total_seconds())
        if seconds > 0:
            names[identity.minecraft_uuid] = identity.minecraft_name
            result[identity.minecraft_uuid].append(Session(start, seconds))
    return names, result


def load_players(server_id, year=None):
    """Všichni hráči serveru za rok (nebo od začátku), seřazení podle hodin."""
    players = _snapshot_players(server_id, year)
    names, sessions = _sessions_by_player(server_id, year)
    for uuid, played in sessions.items():
        player = players.setdefault(uuid, Player(uuid, names[uuid]))
        player.name, player.sessions = names[uuid], played
    return sorted((p for p in players.values() if p.hours >= MIN_HOURS), key=lambda p: -p.hours)


def available_years(server_id):
    """Roky, za které existují nějaká data, od nejnovějšího."""
    months = PlayerStatSnapshot.query.with_entities(PlayerStatSnapshot.month).filter_by(server_id=server_id)
    years = {int(month[:4]) for (month,) in months.distinct()}
    first, last = (
        MinecraftPlaySession.query.join(MinecraftPlayerIdentity)
        .filter(MinecraftPlayerIdentity.server_id == server_id)
        .with_entities(func.min(MinecraftPlaySession.started_at), func.max(MinecraftPlaySession.started_at))
        .one()
    )
    if first:
        years.update(range(_to_local(first).year, _to_local(last).year + 1))
    return sorted(years, reverse=True)


def counts_from_world_start(server_id, year):
    """Před tímhle rokem se statistiky nesbíraly, takže obsahují i starší hraní."""
    has_any = PlayerStatSnapshot.query.filter_by(server_id=server_id).first()
    has_older = PlayerStatSnapshot.query.filter(
        PlayerStatSnapshot.server_id == server_id, PlayerStatSnapshot.month < f'{year}-01').first()
    return bool(has_any) and not has_older


# ---- Čísla z herních sezení ----

def hours_of_day(sessions):
    """Kolik sekund se hrálo v které hodině dne."""
    buckets = [0] * 24
    for session in sessions:
        moment = session.start
        while moment < session.end:
            next_hour = moment.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
            until = min(next_hour, session.end)
            buckets[moment.hour] += (until - moment).total_seconds()
            moment = until
    return buckets


def seconds_by_day(sessions):
    days = Counter()
    for session in sessions:
        moment = session.start
        while moment < session.end:
            next_day = datetime.combine(moment.date() + timedelta(days=1), datetime.min.time())
            until = min(next_day, session.end)
            days[moment.date()] += (until - moment).total_seconds()
            moment = until
    return days


def longest_streak(sessions):
    """Nejvíc dní po sobě, kdy se hráč aspoň na chvíli objevil."""
    best = run = 0
    previous = None
    for day in sorted(seconds_by_day(sessions)):
        run = run + 1 if previous and day - previous == timedelta(days=1) else 1
        best, previous = max(best, run), day
    return best


def longest_session(sessions):
    return max(sessions, key=lambda session: session.seconds, default=None)


def shared_seconds(first, second):
    """Jak dlouho byli dva hráči online zároveň. Oba seznamy jsou seřazené podle začátku."""
    total = i = j = 0
    while i < len(first) and j < len(second):
        overlap = min(first[i].end, second[j].end) - max(first[i].start, second[j].start)
        total += max(overlap.total_seconds(), 0)
        if first[i].end <= second[j].end:
            i += 1
        else:
            j += 1
    return total


def best_buddy(player, players):
    """S kým byl hráč online nejdéle: (spoluhráč, sekundy)."""
    pairs = [(other, shared_seconds(player.sessions, other.sessions)) for other in players if other is not player]
    buddy = max(pairs, key=lambda pair: pair[1], default=None)
    return buddy if buddy and buddy[1] >= 600 else None


def busiest_moment(players):
    """Nejvíc hráčů online naráz: (počet, kdy)."""
    events = sorted(
        event for player in players for session in player.sessions
        for event in ((session.start, 1), (session.end, -1))
    )
    best, when, online = 0, None, 0
    for moment, change in events:  # odchod (-1) se ve stejný okamžik řadí před příchod
        online += change
        if online > best:
            best, when = online, moment
    return best, when


# ---- Typ hráče ----

def player_type(player):
    """Čím se hráč liší nejvíc. Vrací název a vysvětlení s konkrétním číslem."""
    hours = max(player.hours, 1)
    candidates = []

    def rate(value, usual, title, text):
        candidates.append((value / hours / usual, title, text))

    if player.stats:
        mined = player.total('mined')
        rate(mined, 250, 'Krtek', f'{number(mined / hours)} vykopaných bloků za každou hodinu hraní.')
        foot = player.custom(*ON_FOOT)
        rate(foot, 300_000, 'Toulavá duše', f'{distance(foot)} po svých. Doma je tam, kde je zrovna noc.')
        air = player.custom('aviate_one_cm')
        rate(air, 300_000, 'Pán oblak', f'{distance(air)} na elytrách. Země je pro ostatní.')
        kills = player.custom('mob_kills')
        rate(kills, 25, 'Postrach příšer', f'{number(kills)} {plural(kills, "zabitý mob", "zabití mobové", "zabitých mobů")}. V noci se bojí ony.')
        deaths = player.custom('deaths')
        rate(deaths, 0.6, 'Dobrovolný pokusný králík', f'{number(deaths)} {plural(deaths, "smrt", "smrti", "smrtí")}. Někdo to vyzkoušet musel.')
        jumps = player.custom('jump')
        rate(jumps, 900, 'Klokan', f'{number(jumps)} {plural(jumps, "skok", "skoky", "skoků")}. Chůze je zjevně pomalá.')
        fish = player.custom('fish_caught')
        rate(fish, 4, 'Šéf rybníka', f'{number(fish)} {plural(fish, "úlovek", "úlovky", "úlovků")} na prut.')
        crafted = player.total('crafted')
        rate(crafted, 250, 'Živá dílna', f'{number(crafted)} vyrobených věcí.')
        trades = player.custom('traded_with_villager')
        rate(trades, 6, 'Vesnická burza', f'{number(trades)} {plural(trades, "obchod", "obchody", "obchodů")} s vesničany.')
        bred = player.custom('animals_bred')
        rate(bred, 5, 'Velkochov', f'{number(bred)} {plural(bred, "odchované zvíře", "odchovaná zvířata", "odchovaných zvířat")}.')

    if player.session_seconds >= 5 * 3600:
        by_hour = hours_of_day(player.sessions)
        night = sum(by_hour[21:] + by_hour[:5]) / sum(by_hour)
        morning = sum(by_hour[5:10]) / sum(by_hour)
        candidates.append((night / 0.5, 'Noční sova', f'{round(night * 100)} % času ve hře po deváté večer.'))
        candidates.append((morning / 0.25, 'Ranní ptáče', f'{round(morning * 100)} % času ve hře před desátou dopoledne.'))

    score, title, text = max(candidates, default=(0, '', ''))
    if score < 0.5:
        return 'Pohodář', 'Od všeho trochu a nikam se nespěchá.'
    return title, text


# ---- Wrap ----

def _bars(items):
    """Řádky do sloupcového grafu: název, text, šířka v procentech."""
    highest = max((value for _, value, _ in items), default=0) or 1
    return [{'label': label, 'text': text, 'width': round(value / highest * 100, 1)} for label, value, text in items]


def _hours_bars(players):
    return _bars([(p.name, p.hours, decimal(round(p.hours, 1))) for p in players[:8]])


def _travel(players):
    rows = [(label, sum(p.custom(*keys) for p in players)) for label, keys in TRAVEL]
    rows = sorted((row for row in rows if row[1] >= 10_000), key=lambda row: -row[1])
    return {'total': sum(value for _, value in rows),
            'bars': _bars([(label, value, distance(value)) for label, value in rows[:5]])}


def _merged(players, section):
    merged = Counter()
    for player in players:
        if player.stats:
            merged.update(player.stats[section])
    return merged


def _mined(players):
    merged = _merged(players, 'mined')
    return {'total': sum(merged.values()),
            'bars': _bars([(pretty(name, BLOCKS), count, number(count)) for name, count in merged.most_common(5)])}


def _day_chart(sessions):
    if sum(session.seconds for session in sessions) < 3600:
        return None
    by_hour = hours_of_day(sessions)
    peak = max(range(24), key=by_hour.__getitem__)
    return {'peak': peak, 'hours': [round(value / by_hour[peak] * 100, 1) for value in by_hour]}


def player_wrap(player, players):
    """Podklady pro wrap jednoho hráče. Chybějící část znamená vynechanou obrazovku."""
    deaths = player.custom('deaths')
    killers = [(pretty(name, MOBS), count, number(count)) for name, count in player.top('killed_by', 4)]
    others = deaths - sum(count for _, count, _ in killers)
    if deaths and others > 0:
        killers.append(('Pád, láva a jiné', others, number(others)))
    buddy = best_buddy(player, players)
    title, text = player_type(player)
    return {
        'player': player,
        'hours': round(player.hours, 1),
        'visits': len(player.sessions) or player.custom('leave_game'),
        'day': _day_chart(player.sessions),
        'longest': longest_session(player.sessions),
        'streak': longest_streak(player.sessions),
        'buddy': buddy and {'player': buddy[0], 'hours': round(buddy[1] / 3600, 1)},
        'deaths': deaths,
        'killers': _bars(sorted(killers, key=lambda row: -row[1])),
        'mined': _mined([player]),
        'travel': _travel([player]),
        'type': {'title': title, 'text': text},
        'rank': players.index(player) + 1,
        'group': _hours_bars(players),
        'group_hours': round(sum(p.hours for p in players), 1),
        'group_size': len(players),
    }


def server_wrap(players):
    """Podklady pro společný wrap celého serveru."""
    sessions = sorted((s for p in players for s in p.sessions), key=lambda s: s.start)
    days = seconds_by_day(sessions)
    busiest = max(days.items(), key=lambda item: item[1], default=None)
    crowd, crowd_at = busiest_moment(players)
    dying = sorted((p for p in players if p.custom('deaths')), key=lambda p: -p.custom('deaths'))
    killers = _merged(players, 'killed_by').most_common(1)
    return {
        'hours': round(sum(p.hours for p in players), 1),
        'size': len(players),
        'group': _hours_bars(players),
        'day': _day_chart(sessions),
        'busiest': busiest and {'date': busiest[0], 'hours': round(busiest[1] / 3600, 1)},
        'crowd': {'count': crowd, 'at': crowd_at} if crowd > 1 else None,
        'deaths': sum(p.custom('deaths') for p in players),
        'dying': _bars([(p.name, p.custom('deaths'), number(p.custom('deaths'))) for p in dying[:5]]),
        'killer': killers and {'name': pretty(killers[0][0], MOBS), 'count': killers[0][1]},
        'mined': _mined(players),
        'travel': _travel(players),
        'types': [{'player': p, 'title': player_type(p)[0]} for p in players[:6]],
    }
