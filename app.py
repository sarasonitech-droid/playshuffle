"""PlayShuffle — MITS Gwalior Gamified Campus Portal (Flask Entry Point)."""

import os
from flask import Flask, jsonify, render_template

from auth import auth_bp
from database import init_db
from matchmaking import match_bp
from routes_api import api_bp


def create_app() -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["JSON_SORT_KEYS"] = False

    init_db()

    app.register_blueprint(auth_bp)
    app.register_blueprint(match_bp)
    app.register_blueprint(api_bp)

    @app.route("/api/health")
    def health():
        return jsonify({"status": "ok", "app": "PlayShuffle MITS Gwalior"})

    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def serve_spa(path: str):
        if path.startswith("api/"):
            return jsonify({"error": "Endpoint not found."}), 404
        return render_template("index.html")

    return app


app = create_app()

if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "5000"))
    app.run(host=host, port=port, debug=False)
