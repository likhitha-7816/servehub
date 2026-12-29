"""Live severe-weather alerts from the free US National Weather Service."""
import json
import time
import urllib.request

from flask import current_app

# Map location for each demo campus city, used to ask for weather alerts.
CITY_POINTS = {
    "Edmond, OK": (35.6528, -97.4781),
    "Oklahoma City, OK": (35.4676, -97.5164),
    "Tulsa, OK": (36.1540, -95.9928),
}

ALERTS_URL = "https://api.weather.gov/alerts/active?point={lat},{lon}"
CACHE_SECONDS = 300
_alert_cache = {}  # city -> (fetched_at, alerts)


def fetch_alerts(lat, lon):
    """Ask the National Weather Service for active alerts at a point."""
    req = urllib.request.Request(
        ALERTS_URL.format(lat=lat, lon=lon),
        headers={"User-Agent": "ServeHub church-ops demo app", "Accept": "application/geo+json"},
    )
    with urllib.request.urlopen(req, timeout=5) as res:
        data = json.load(res)
    return [
        {"event": f["properties"].get("event"),
         "headline": f["properties"].get("headline"),
         "severity": f["properties"].get("severity"),
         "ends": f["properties"].get("ends") or f["properties"].get("expires")}
        for f in data.get("features", [])
    ]


def alerts_for_city(city):
    """Alerts for a campus city, cached for 5 minutes. Returns (alerts, ok)."""
    if city not in CITY_POINTS:
        return [], True
    hit = _alert_cache.get(city)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1], True
    fetch = current_app.config.get("WEATHER_FETCH", fetch_alerts)
    try:
        alerts = fetch(*CITY_POINTS[city])
    except Exception:
        return [], False  # weather is a bonus; the status page still works without it
    _alert_cache[city] = (time.time(), alerts)
    return alerts, True
