import time
from functools import lru_cache

import requests
from flask import Flask, abort, render_template
from flask_login import LoginManager, current_user, login_required
from flask_migrate import Migrate, stamp
from waitress import serve

import community
from admin import admin_bp
from app_config import DATABASE_URI, SECRET_KEY, WEB_DEBUG, WEB_HOST, WEB_PORT
from auth import auth_blueprint
from mc_server import server_api, user_can_manage_server
from models import db, Server, User
from player_view import player_api
from routes_mods import mods_api
from routes_notices import notices_api

app = Flask(__name__)
app.config['SECRET_KEY'] = SECRET_KEY
app.config['SQLALCHEMY_DATABASE_URI'] = DATABASE_URI
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
# Prohlížeč nepošle přihlášení s požadavkem z cizí stránky (ochrana proti CSRF)
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'


# Databáze a přihlášení
login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.init_app(app)
db.init_app(app)

# Inicializace migrací
migrate = Migrate(app, db)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# Blueprinty
app.register_blueprint(auth_blueprint)
app.register_blueprint(server_api)
app.register_blueprint(mods_api)
app.register_blueprint(notices_api)
app.register_blueprint(player_api)
app.register_blueprint(admin_bp)
community.init_app(app)  # hráčské prvky, zapínají se přes COMMUNITY_FEATURES


@app.route('/')
def index():
    return render_template("index.html")


@lru_cache(maxsize=1)
def get_public_ip(hour):
    """Veřejná IP; parametr s číslem hodiny ji nechá jednou za hodinu zjistit znovu."""
    return requests.get("https://api.ipify.org", timeout=3).text


@app.route('/dashboard')
@login_required
def dashboard():
    user = current_user
    is_superadmin = getattr(user, "is_superadmin", False)

    # Servery, které vlastní
    owned = Server.query.all() if is_superadmin else user.owned_servers

    # Servery, kde je admin, ale není vlastník
    admin_only = user.admin_of_servers.filter(Server.owner_id != user.id).all()

    # Servery, ke kterým má přístup jako hráč
    player_access = user.accessible_servers_as_player

    # Sloučení bez duplicit podle ID serveru
    servers_dict = {}
    for server in owned:
        role = 'superadmin' if is_superadmin and server.owner_id != user.id else 'owner'
        servers_dict[server.id] = {'server': server, 'role': role}
    for server in admin_only:
        if server.id not in servers_dict:
            servers_dict[server.id] = {'server': server, 'role': 'admin'}
    for server in player_access:
        if server.id not in servers_dict:
            servers_dict[server.id] = {'server': server, 'role': 'player'}

    # Získání IP adresy
    try:
        ip_address = get_public_ip(int(time.time() // 3600))
    except requests.RequestException:
        ip_address = "localhost"

    servers_data = []
    for item in servers_dict.values():
        server = item['server']
        servers_data.append({
            "id": server.id,
            "name": server.name,
            "loader": server.build_version.build_type.name if server.build_version else None,
            "mc_version": server.build_version.mc_version if server.build_version else None,
            "ip": ip_address,
            "port": server.server_port,
            "role": item['role'],
            "can_manage": item['role'] in ['owner', 'admin', 'superadmin'],
            "can_player_view": True,
        })

    return render_template(
        "dashboard.html",
        username=user.username,
        servers=servers_data,
    )


@app.route('/server/<int:server_id>')
@login_required
def server_panel(server_id):
    server = Server.query.get_or_404(server_id)

    if not user_can_manage_server(server):
        abort(403)

    return render_template("includes/_server_panel.html", server=server)


@app.route('/server/<int:server_id>/plugins')
@login_required
def server_plugins(server_id):
    server = Server.query.get_or_404(server_id)

    # Ověření přístupu
    if not user_can_manage_server(server):
        abort(403)

    return render_template("plugins_manager.html", server=server)


@app.route('/server/<int:server_id>/mods')
@login_required
def server_mods(server_id):
    server = Server.query.get_or_404(server_id)
    if not user_can_manage_server(server):
        abort(403)
    return render_template("mods_manager.html", server=server)


def prepare_database():
    """Prázdnou databázi vytvoří podle modelů a označí ji jako aktuální pro migrace."""
    with app.app_context():
        if not db.inspect(db.engine).get_table_names():
            db.create_all()
            stamp()


if __name__ == '__main__':
    prepare_database()
    community.start(app)
    if WEB_DEBUG:
        app.run(host=WEB_HOST, port=WEB_PORT, debug=True)
    else:
        print(f"Web běží na http://{WEB_HOST}:{WEB_PORT}")
        serve(app, host=WEB_HOST, port=WEB_PORT, threads=8)
