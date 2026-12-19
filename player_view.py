from flask import Blueprint, render_template, abort, request, jsonify
from flask_login import login_required, current_user
from models import Server, PlayerServerAccess, PlayerNotice

player_api = Blueprint("player_view", __name__)

def can_view_server_as_player(server):
    return (
        server.owner_id == current_user.id
        or current_user in server.admins
        or getattr(current_user, "is_superadmin", False)
        or PlayerServerAccess.query.filter_by(
            user_id=current_user.id,
            server_id=server.id
        ).first() is not None
    )

@player_api.route("/server/<int:server_id>/player")
@login_required
def player_view(server_id):
    """Zobrazení hráčského pohledu na server"""
    server = Server.query.get_or_404(server_id)

    # Ověření přístupu
    if not can_view_server_as_player(server):
        abort(403)

    can_manage = (
        server.owner_id == current_user.id
        or current_user in server.admins
        or getattr(current_user, "is_superadmin", False)
    )
    return render_template("server_panel_player.html", server=server, can_manage=can_manage)


# -----------------------------
# API: Player Notices
# -----------------------------
@player_api.route("/api/server/player-notices")
@login_required
def get_player_notices():
    server_id = request.args.get("server_id", type=int)
    server = Server.query.get_or_404(server_id)

    if not can_view_server_as_player(server):
        abort(403)

    notices = PlayerNotice.query.filter_by(
        server_id=server_id, is_active=True
    ).order_by(PlayerNotice.created_at.desc())

    return jsonify([
        {
            "id": n.id,
            "title": n.title,
            "content": n.content,
            "notice_type": n.notice_type,
            "created_at": n.created_at.strftime("%d.%m.%Y %H:%M"),
            "author": n.author.username
        }
        for n in notices
    ])


# -----------------------------
# API: Installed Mods (jen pro čtení)
# -----------------------------
@player_api.route("/api/server/mods/list")
@login_required
def get_installed_mods():
    server_id = request.args.get("server_id", type=int)
    server = Server.query.get_or_404(server_id)

    if not can_view_server_as_player(server):
        abort(403)

    mods = server.mods.filter_by(is_active=True).all()
    return jsonify([
        {
            "name": m.display_name or m.name,
            "version": m.version,
            "author": m.author,
            "category": m.category,
        }
        for m in mods
    ])


