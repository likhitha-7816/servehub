"""Small tools every route file shares: errors, dates and reading the request."""
from datetime import date, timedelta

from flask import current_app, request


class ApiError(Exception):
    """Raise this in a route to send {"error": message} with an HTTP status."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.message, self.status = message, status


def today():
    """Today's date. Tests set TODAY in the config so results never change."""
    return current_app.config.get("TODAY") or date.today()


def last_sunday(day: date) -> date:
    """Today if it's Sunday, otherwise the Sunday before."""
    return day - timedelta(days=(day.weekday() + 1) % 7)


def upcoming_sunday(day: date) -> date:
    """Today if it's Sunday, otherwise the next Sunday."""
    return day + timedelta(days=(6 - day.weekday()) % 7)


def int_arg(name):
    """Read a whole number from the URL, like ?campus_id=2. Missing means None."""
    raw = request.args.get(name)
    if raw in (None, ""):
        return None
    try:
        return int(raw)
    except ValueError:
        raise ApiError(f"'{name}' must be a number")


def json_body():
    """The JSON object the browser sent, or a clear error."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Request body must be a JSON object")
    return data


def sunday_arg(what="Checklists are for Sundays"):
    """The Sunday asked for with ?date=YYYY-MM-DD, or the upcoming Sunday."""
    raw = request.args.get("date")
    if not raw:
        return upcoming_sunday(today())
    try:
        d = date.fromisoformat(raw)
    except ValueError:
        raise ApiError("Date must look like YYYY-MM-DD")
    if d.weekday() != 6:
        raise ApiError(what)
    return d
