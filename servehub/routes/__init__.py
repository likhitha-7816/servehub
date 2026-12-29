"""Every endpoint, one file per area. Each file has a Blueprint called `bp`."""
from . import attendance, checklist, dashboard, lookups, matcher, pages, shifts, status, volunteers

BLUEPRINTS = [pages.bp, lookups.bp, dashboard.bp, volunteers.bp, shifts.bp, attendance.bp,
              matcher.bp, checklist.bp, status.bp]


def register_routes(app):
    for bp in BLUEPRINTS:
        app.register_blueprint(bp)
