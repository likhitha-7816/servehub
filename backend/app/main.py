"""ServeHub: volunteer scheduling and operations dashboard for a multi-campus church.

This file only builds the app. The pieces live next to it:
  config.py    folders and settings
  database.py  opening and setting up the database
  models/      the tables
  routes/      the endpoints, one file per area
  services/    the logic behind them: quiz scoring, weather alerts, demo data
  helpers.py   small shared tools (errors, dates, reading the request)
"""
import os

from flask import Flask, jsonify

from . import config, database
from .helpers import ApiError, today
from .routes import register_routes


def create_app(test_config=None):
    app = Flask(__name__, static_folder=config.STATIC_DIR, template_folder=config.TEMPLATES_DIR)
    app.config["DATABASE"] = config.DATABASE
    if test_config:
        app.config.update(test_config)
    os.makedirs(os.path.dirname(os.path.abspath(app.config["DATABASE"])), exist_ok=True)

    # One database connection per request, closed when the request ends.
    app.teardown_appcontext(database.close_db)
    with app.app_context():
        database.init_db(today=today())

    # The app can stay running for weeks, so on the first request of each day
    # make sure the next Sundays have shifts.
    refreshed_on = None

    @app.before_request
    def keep_schedule_fresh():
        nonlocal refreshed_on
        if refreshed_on != today():
            database.refresh_schedule(today())
            refreshed_on = today()

    @app.errorhandler(ApiError)
    def handle_api_error(err):
        return jsonify(error=err.message), err.status

    register_routes(app)
    return app
