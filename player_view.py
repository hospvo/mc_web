from flask import Blueprint, abort, render_template
from flask_login import login_required

from mc_server import user_can_manage_server, user_can_view_player_server
from models import Server

player_api = Blueprint("player_view", __name__)


@player_api.route("/server/<int:server_id>/player")
@login_required
def player_view(server_id):
    """Zobrazení hráčského pohledu na server"""
    server = Server.query.get_or_404(server_id)
    if not user_can_view_player_server(server):
        abort(403)

    return render_template(
        "server_panel_player.html", server=server, can_manage=user_can_manage_server(server)
    )
