"""The weather in the morning brief: today where the person is, from Open-Meteo."""
from __future__ import annotations

import logging
import os
from datetime import datetime

import httpx

log = logging.getLogger("rouh.morning_brief")

#: Overridable, as every source's address is, so a test world can stand in for it.
WEATHER_URL = os.environ.get("ROUH_BRIEF_WEATHER_URL", "https://api.open-meteo.com/v1/forecast")

#: What the weather says when the last place Rouh knew is too old to go by.
OLD_PLACE = ("Rouh last knew where you were on {day}, so there is no weather. Allow location when you "
             "open Rouh, or type where you are in Settings, under Location.")

#: What the weather says when nobody has said where they are.
NO_PLACE = ("No location is set, so there is no weather. Share your location in Settings, "
            "under Location, and the next brief has it.")

#: WMO weather codes, as a word and a picture.
WEATHER_WORDS = {
    0: ("Clear", "☀️"), 1: ("Mostly clear", "🌤️"), 2: ("Partly cloudy", "⛅"),
    3: ("Overcast", "☁️"), 45: ("Fog", "🌫️"), 48: ("Freezing fog", "🌫️"),
    51: ("Light drizzle", "🌦️"), 53: ("Drizzle", "🌦️"), 55: ("Heavy drizzle", "🌧️"),
    56: ("Freezing drizzle", "🌧️"), 57: ("Freezing drizzle", "🌧️"),
    61: ("Light rain", "🌦️"), 63: ("Rain", "🌧️"), 65: ("Heavy rain", "🌧️"),
    66: ("Freezing rain", "🌧️"), 67: ("Freezing rain", "🌧️"),
    71: ("Light snow", "🌨️"), 73: ("Snow", "🌨️"), 75: ("Heavy snow", "❄️"),
    77: ("Snow grains", "🌨️"), 80: ("Light showers", "🌦️"), 81: ("Showers", "🌧️"),
    82: ("Violent showers", "⛈️"), 85: ("Snow showers", "🌨️"), 86: ("Heavy snow showers", "❄️"),
    95: ("Thunderstorms", "⛈️"), 96: ("Thunderstorms with hail", "⛈️"),
    99: ("Thunderstorms with hail", "⛈️"),
}


async def _weather(http, settings: dict, zone) -> dict:
    """Today where the person is: now, the high and low, rain, and the light."""
    if settings.get("lat") is None or settings.get("lon") is None:
        old = settings.get("old") or ""
        return {"ok": False, "no_place": True, "old": old,
                "note": OLD_PLACE.format(day=old) if old else NO_PLACE}
    try:
        got = await http.get(WEATHER_URL, params={
            "latitude": settings["lat"], "longitude": settings["lon"],
            "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
            "hourly": "precipitation_probability,weather_code",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                     "precipitation_probability_max,sunrise,sunset",
            "timezone": zone.key, "forecast_days": 1})
        got.raise_for_status()
        body = got.json()
        daily = body["daily"]
        current = body.get("current") or {}
        code = int(daily["weather_code"][0])
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
        log.warning("the morning brief could not read the weather: %s", exc)
        return {"ok": False, "note": "The weather could not be read just now."}
    words, picture = WEATHER_WORDS.get(code, ("", "🌡️"))
    now_code = current.get("weather_code")
    now_words = WEATHER_WORDS.get(int(now_code), ("", ""))[0] if now_code is not None else ""
    # When rain is first likely from here on, which is what an umbrella hangs on.
    rain_from = ""
    hours = (body.get("hourly") or {}).get("time") or []
    chances = (body.get("hourly") or {}).get("precipitation_probability") or []
    this_hour = datetime.now(zone).strftime("%Y-%m-%dT%H:00")
    for at, chance in zip(hours, chances):
        if at >= this_hour and chance is not None and chance >= 50:
            rain_from = at[11:16]
            break

    def whole(value):
        return round(value) if isinstance(value, (int, float)) else None

    return {"ok": True, "place": settings["place"], "as_of": settings.get("as_of") or "",
            "at": [settings["lat"], settings["lon"]], "words": words, "picture": picture,
            "high": whole(daily["temperature_2m_max"][0]),
            "low": whole(daily["temperature_2m_min"][0]),
            "rain": whole((daily.get("precipitation_probability_max") or [None])[0]),
            "rain_from": rain_from,
            "now": whole(current.get("temperature_2m")),
            "feels": whole(current.get("apparent_temperature")),
            "now_words": now_words,
            "wind": whole(current.get("wind_speed_10m")),
            "sunrise": str((daily.get("sunrise") or [""])[0])[11:16],
            "sunset": str((daily.get("sunset") or [""])[0])[11:16]}


def weather_moved(brief: dict, settings: dict) -> bool:
    """Whether a kept brief's weather is for somewhere the person no longer is.

    Its point against the location's, so a brief made before the location
    changed (or before the brief read it at all) is not drawn for the old
    place for the rest of the day.
    """
    weather = brief.get("weather") or {}
    now = [settings.get("lat"), settings.get("lon")]
    if weather.get("ok"):
        return weather.get("at") != now or (weather.get("as_of") or "") != (settings.get("as_of") or "")
    # One that said there was no place, now that there is one, and the other way.
    return (bool(weather.get("no_place")) != (now[0] is None)
            or bool(weather.get("no_place")) and (weather.get("old") or "") != (settings.get("old") or ""))
