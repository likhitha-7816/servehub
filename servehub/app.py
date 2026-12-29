"""ServeHub: volunteer scheduling and operations dashboard for a multi-campus church.

This file only builds the app. The pieces live in their own folders:
  db/       the database: connection, tables (schema.py) and demo data (seed.py)
  routes/   the endpoints, one file per area
  helpers.py  small shared tools (errors, dates, reading the request)
"""
import os

from flask import Flask, jsonify

from . import db
from .helpers import ApiError, today
from .routes import register_routes


def create_app(test_config=None):
    app = Flask(__name__)
    app.config["DATABASE"] = os.path.join(app.instance_path, "servehub.sqlite3")
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.instance_path, exist_ok=True)

    # One database connection per request, closed when the request ends.
    app.teardown_appcontext(db.close_db)
    with app.app_context():
        db.init_db(today=today())

    # The app can stay running for weeks, so on the first request of each day
    # make sure the next Sundays have shifts.
    refreshed_on = None

    @app.before_request
    def keep_schedule_fresh():
        nonlocal refreshed_on
        if refreshed_on != today():
            db.refresh_schedule(today())
            refreshed_on = today()

    @app.errorhandler(ApiError)
    def handle_api_error(err):
        return jsonify(error=err.message), err.status

    register_routes(app)
    return app


if __name__ == "__main__":
    create_app().run(debug=True)
