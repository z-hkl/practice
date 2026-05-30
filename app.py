from flask import Flask, jsonify, redirect, render_template, request, session, url_for

from config import ROOT, AppError, AuthError, Config
from core import check_user, list_urls, query_logs


def create_app(cfg: Config) -> Flask:
    app = Flask(__name__, template_folder=str(ROOT), static_folder=str(ROOT))
    app.secret_key = cfg.secret

    def guard():
        if not session.get("uid"):
            raise AuthError()

    @app.errorhandler(AppError)
    def on_error(err: AppError):
        if request.path.startswith("/api/"):
            code = 401 if err.code == "AUTH" else 400
            return jsonify({"ok": False, "error": {"code": err.code, "message": err.text}}), code
        if err.code == "AUTH":
            return redirect(url_for("login"))
        return f'<p>{err.text}</p><p><a href="{url_for("login")}">Вход</a></p>', 400

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            if session.get("uid"):
                return redirect(url_for("home"))
            return render_template("login.html")
        user = check_user(cfg, request.form.get("name", ""), request.form.get("password", ""))
        if not user:
            return render_template("login.html", bad="Неверный логин или пароль")
        session["uid"] = user["id"]
        session["name"] = user["name"]
        return redirect(url_for("home"))

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/")
    def home():
        if not session.get("uid"):
            return redirect(url_for("login"))
        return render_template("index.html", name=session.get("name", ""))

    @app.route("/api/urls")
    def api_urls():
        guard()
        return jsonify({"ok": True, "data": list_urls(cfg, request.args.get("key") or None, request.args.get("url") or None)})

    @app.route("/api/logs")
    def api_logs():
        guard()
        return jsonify(
            {
                "ok": True,
                "data": query_logs(
                    cfg,
                    request.args.get("start") or None,
                    request.args.get("stop") or None,
                    request.args.get("ip") or None,
                    request.args.get("grp") or None,
                    request.args.get("key") or None,
                    request.args.get("url") or None,
                ),
            }
        )

    return app
