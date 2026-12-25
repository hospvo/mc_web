from flask import Blueprint, abort, jsonify, render_template, request, send_file
from flask_login import current_user, login_required

from mc_server import (
    _mark_stale_minecraft_players_offline, get_online_player_info, get_server_status,
    user_can_manage_server, user_can_view_player_server,
)
from models import MinecraftPlayerIdentity, Server
from .collector import refresh
from .insights import (
    available_years, counts_from_world_start, load_players, player_type, player_wrap, server_wrap,
)
from .models import PlayerStatSnapshot
from .names import decimal, distance, duration, number, plural
from .records import recent_changes, update_records
from .skins import skin_file

community_bp = Blueprint(
    'community', __name__, template_folder='templates', static_folder='static', static_url_path='/community/static')

MONTHS = ['ledna', 'února', 'března', 'dubna', 'května', 'června', 'července',
          'srpna', 'září', 'října', 'listopadu', 'prosince']


@community_bp.app_template_filter('czdate')
def czdate(value):
    return f'{value.day}.\u00a0{MONTHS[value.month - 1]}'


for _filter in (decimal, distance, duration, number, plural):
    community_bp.add_app_template_filter(_filter, f'cz_{_filter.__name__}')


def get_server(server_id):
    server = Server.query.get_or_404(server_id)
    if not user_can_view_player_server(server):
        abort(403)
    return server


def my_servers():
    """Všechny servery, které uživatel vidí na dashboardu."""
    if current_user.is_superadmin:
        return Server.query.all()
    servers = [*current_user.owned_servers, *current_user.admin_of_servers, *current_user.accessible_servers_as_player]
    return list({server.id: server for server in servers}.values())


def my_uuid(server):
    identity = MinecraftPlayerIdentity.query.filter_by(server_id=server.id, user_id=current_user.id).first()
    return identity.minecraft_uuid if identity else None


def prepare(server_id):
    """Ověří přístup a doplní čerstvá data. Vrací server a UUID přihlášeného hráče."""
    server = get_server(server_id)
    _mark_stale_minecraft_players_offline(server.id)
    refresh(server.id)
    return server, my_uuid(server)


def find_player(players, player_uuid):
    return next((player for player in players if player.uuid == str(player_uuid)), None)


@community_bp.app_context_processor
def dashboard_news():
    return {'community_news': lambda: recent_changes([server.id for server in my_servers()])}


# ---- Stránky ----

@community_bp.route('/server/<int:server_id>/hraci')
@login_required
def players(server_id):
    server, me = prepare(server_id)
    everyone = load_players(server.id)
    return render_template(
        'community/players.html', server=server, me=me, active='players',
        players=[(player, player_type(player)[0]) for player in everyone])


@community_bp.route('/server/<int:server_id>/hraci/<uuid:player_uuid>')
@login_required
def profile(server_id, player_uuid):
    server, me = prepare(server_id)
    everyone = load_players(server.id)
    player = find_player(everyone, player_uuid)
    if not player:
        abort(404)
    boards = update_records(server.id)
    return render_template(
        'community/profile.html', server=server, me=me, active='profile' if player.uuid == me else 'players',
        player=player, wrap=player_wrap(player, everyone),
        trophies=[board for board in boards if board['places'][0]['player'].uuid == player.uuid])


@community_bp.route('/server/<int:server_id>/sin-slavy')
@login_required
def hall_of_fame(server_id):
    server, me = prepare(server_id)
    return render_template(
        'community/hall.html', server=server, me=me, active='hall',
        boards=update_records(server.id), changes=recent_changes([server.id]))


@community_bp.route('/server/<int:server_id>/wrap')
@community_bp.route('/server/<int:server_id>/wrap/<uuid:player_uuid>')
@login_required
def wrap(server_id, player_uuid=None):
    server, me = prepare(server_id)
    years = available_years(server.id)
    period = request.args.get('rok', '')
    if period == 'vse':
        year = None
    elif period.isdigit() and int(period) in years:
        year = int(period)
    else:
        year = years[0] if years else None

    everyone = load_players(server.id, year)
    player = find_player(everyone, player_uuid) if player_uuid else None
    return render_template(
        'community/wrap.html', server=server, me=me,
        active='my_wrap' if player_uuid and str(player_uuid) == me else 'wrap',
        year=year, years=years, players=everyone, player=player, player_uuid=player_uuid,
        from_start=bool(year) and counts_from_world_start(server.id, year),
        data=player_wrap(player, everyone) if player else server_wrap(everyone) if everyone else None)


# ---- Podklady pro skripty ----

@community_bp.route('/community/skin/<uuid:player_uuid>.png')
@login_required
def skin(player_uuid):
    known = any(model.query.filter_by(minecraft_uuid=str(player_uuid)).first()
                for model in (PlayerStatSnapshot, MinecraftPlayerIdentity))
    if not known:  # jinak by šlo přes web stahovat skiny kohokoliv
        abort(404)
    return send_file(skin_file(str(player_uuid)), mimetype='image/png', max_age=3600)


@community_bp.route('/api/community/online')
@login_required
def online():
    """Kdo právě hraje na serverech z dashboardu."""
    result = {}
    for server in my_servers():
        running = get_server_status(server.id)['status'] == 'running'
        info = get_online_player_info(server.id) if running else {'count': 0, 'names': []}
        result[server.id] = {'running': running, 'count': info['count'], 'names': info['names'][:5]}
    return jsonify(result)
