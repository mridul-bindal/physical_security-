import sqlite3
from pathlib import Path
from threading import Event, Thread

from flask import Flask, jsonify
from flask_cors import CORS
from sqlalchemy import event, text
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException

from .config import DevelopmentConfig, TestingConfig
from .live import publish_update, socketio
from .models import db
from .routes import api
from . import compliance_routes, incident_routes, report_routes, surveillance_routes
from .seed import seed_command
from .services.access_service import now_utc
from .services.alarm_service import evaluate_open_doors
from .services.surveillance_service import Camera


def sqlite_options(connection, _):
    if isinstance(connection, sqlite3.Connection):
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")


def alarm_loop(app, stop):
    while not stop.wait(app.config["ALARM_POLL_SECONDS"]):
        try:
            with app.app_context():
                db.session.execute(text("BEGIN IMMEDIATE"))
                changed = evaluate_open_doors(now_utc())
                db.session.commit()
                if changed:
                    publish_update()
        except Exception:
            app.logger.exception("Door alarm evaluation failed")


def create_app(config=None):
    app = Flask(__package__)
    app.config.from_object(DevelopmentConfig)
    if config and config.get("TESTING"):
        app.config.from_object(TestingConfig)
    if config:
        app.config.update(config)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    app.extensions["camera"] = Camera(app)
    CORS(app, resources={r"/api/.*": {"origins": [app.config["FRONTEND_ORIGIN"]]}},
         supports_credentials=True, allow_headers=["Content-Type", "X-CSRF-Token"])
    app.register_blueprint(api)
    app.cli.add_command(seed_command)
    socketio.init_app(app, cors_allowed_origins=[app.config["FRONTEND_ORIGIN"]])

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error=error.description), error.code

    @app.errorhandler(IntegrityError)
    def integrity_error(_):
        db.session.rollback()
        return jsonify(error="The change conflicts with an existing record or constraint"), 409

    with app.app_context():
        event.listen(db.engine, "connect", sqlite_options)
        db.create_all()

    return app


def main():
    app = create_app()
    stop = Event()
    worker = Thread(target=alarm_loop, args=(app, stop), daemon=True)
    if app.config["ALARM_POLL_SECONDS"] > 0:
        worker.start()
    try:
        socketio.run(app, host="127.0.0.1", port=5000, use_reloader=False,
                     allow_unsafe_werkzeug=True)
    finally:
        app.extensions["camera"].stop()
        stop.set()
        if worker.is_alive():
            worker.join()


if __name__ == "__main__":
    main()
