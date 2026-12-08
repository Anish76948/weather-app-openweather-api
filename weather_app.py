"""Weather App using the OpenWeatherMap Current Weather and 5-Day Forecast APIs."""

import argparse
import os
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

import requests
from dotenv import load_dotenv

CURRENT_WEATHER_URL = "https://api.openweathermap.org/data/2.5/weather"
FORECAST_URL = "https://api.openweathermap.org/data/2.5/forecast"
REQUEST_TIMEOUT_SECONDS = 10
CACHE_TTL_SECONDS = 300


@dataclass
class WeatherReport:
    city: str
    country: str
    temp_c: Optional[float]
    feels_like_c: Optional[float]
    humidity: Optional[int]
    description: str
    wind_speed_mps: Optional[float]
    forecast: list[dict[str, Any]]


# Simple in-memory TTL cache so repeated lookups avoid exceeding free API limits.
class WeatherCache:
    def __init__(self, ttl_seconds: int = CACHE_TTL_SECONDS, clock: Callable[[], float] = time.monotonic) -> None:
        self._ttl_seconds = ttl_seconds
        self._clock = clock
        self._store: dict[str, tuple[float, WeatherReport]] = {}

    def get(self, city: str) -> Optional[WeatherReport]:
        key = city.strip().lower()
        entry = self._store.get(key)
        if entry is None:
            return None
        cached_at, report = entry
        if self._clock() - cached_at > self._ttl_seconds:
            del self._store[key]
            return None
        return report

    def set(self, city: str, report: WeatherReport) -> None:
        key = city.strip().lower()
        self._store[key] = (self._clock(), report)


# Read OPENWEATHER_KEY from .env / environment and verify it is configured.
def get_api_key(env_path: Optional[str] = None) -> Optional[str]:
    if env_path:
        load_dotenv(dotenv_path=env_path)
    else:
        load_dotenv()
    key = os.getenv("OPENWEATHER_KEY", "").strip()
    if not key or key == "your_openweather_api_key_here":
        return None
    return key


# Call an OpenWeather endpoint safely and return parsed JSON or (None, error_message).
def fetch_json(
    url: str,
    city: str,
    api_key: str,
    session: Optional[requests.Session] = None,
    timeout: int = REQUEST_TIMEOUT_SECONDS,
) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    client = session if session is not None else requests
    params = {"q": city, "appid": api_key, "units": "metric"}
    try:
        response = client.get(url, params=params, timeout=timeout)
    except requests.exceptions.RequestException as exc:
        return None, f"Network problem. Check your connection ({exc})."

    if response.status_code == 404:
        return None, f"City not found: '{city}'."
    if response.status_code == 401:
        return None, "API authentication failed (401). Check OPENWEATHER_KEY or wait if newly created."
    if response.status_code != 200:
        return None, f"API error: HTTP {response.status_code}."

    try:
        return response.json(), None
    except ValueError:
        return None, "Received invalid JSON response from OpenWeather."


# Pick one representative forecast entry per day (preferring 12:00:00 snapshots).
def extract_daily_forecast(forecast_payload: dict[str, Any], limit_days: int = 5) -> list[dict[str, Any]]:
    entries = forecast_payload.get("list") or []
    by_date: dict[str, dict[str, Any]] = {}

    for item in entries:
        dt_txt = item.get("dt_txt", "")
        if " " not in dt_txt:
            continue
        date_str, time_str = dt_txt.split(" ", 1)
        is_noon = time_str.startswith("12:00")
        if date_str not in by_date or is_noon:
            main = item.get("main") or {}
            weather_list = item.get("weather") or [{}]
            weather0 = weather_list[0] if isinstance(weather_list, list) and weather_list else {}
            by_date[date_str] = {
                "date": date_str,
                "temp_c": main.get("temp"),
                "description": weather0.get("description", "n/a"),
            }

    dates = sorted(by_date.keys())[:limit_days]
    return [by_date[d] for d in dates]


# Fetch current weather and 5-day forecast for a city, using cache when available.
def get_weather_report(
    city: str,
    api_key: str,
    cache: Optional[WeatherCache] = None,
    session: Optional[requests.Session] = None,
) -> tuple[Optional[WeatherReport], Optional[str], bool]:
    cleaned_city = city.strip()
    if not cleaned_city:
        return None, "City name cannot be empty.", False

    if cache is not None:
        cached = cache.get(cleaned_city)
        if cached is not None:
            return cached, None, True

    current_data, err = fetch_json(CURRENT_WEATHER_URL, cleaned_city, api_key, session=session)
    if err or current_data is None:
        return None, err or "Unable to fetch current weather.", False

    forecast_data, forecast_err = fetch_json(FORECAST_URL, cleaned_city, api_key, session=session)
    daily_forecast = extract_daily_forecast(forecast_data) if (forecast_data and not forecast_err) else []

    main_section = current_data.get("main") or {}
    sys_section = current_data.get("sys") or {}
    wind_section = current_data.get("wind") or {}
    weather_list = current_data.get("weather") or [{}]
    weather0 = weather_list[0] if isinstance(weather_list, list) and weather_list else {}

    report = WeatherReport(
        city=current_data.get("name") or cleaned_city,
        country=sys_section.get("country", ""),
        temp_c=main_section.get("temp"),
        feels_like_c=main_section.get("feels_like"),
        humidity=main_section.get("humidity"),
        description=weather0.get("description", "n/a"),
        wind_speed_mps=wind_section.get("speed"),
        forecast=daily_forecast,
    )

    if cache is not None:
        cache.set(cleaned_city, report)
        cache.set(report.city, report)

    return report, None, False


# Format a WeatherReport as clean, human-readable text with a 5-day forecast table.
def format_weather_report(report: WeatherReport, from_cache: bool = False) -> str:
    location = f"{report.city}, {report.country}" if report.country else report.city
    temp_str = f"{report.temp_c:.1f} °C" if isinstance(report.temp_c, (int, float)) else "n/a"
    feels_str = f"{report.feels_like_c:.1f} °C" if isinstance(report.feels_like_c, (int, float)) else "n/a"
    humidity_str = f"{report.humidity}%" if report.humidity is not None else "n/a"
    wind_str = f"{report.wind_speed_mps} m/s" if report.wind_speed_mps is not None else "n/a"
    cache_tag = " [cached]" if from_cache else ""

    lines = [
        f"\n=== Weather for {location}{cache_tag} ===",
        f"Condition:   {report.description.capitalize()}",
        f"Temperature: {temp_str} (feels like {feels_str})",
        f"Humidity:    {humidity_str}",
        f"Wind Speed:  {wind_str}",
    ]

    if report.forecast:
        lines.append("\n5-Day Forecast:")
        lines.append(f"{'Date':<12}{'Temp (°C)':>10}  {'Description'}")
        lines.append("-" * 42)
        for day in report.forecast:
            t_val = day.get("temp_c")
            t_fmt = f"{t_val:.1f}" if isinstance(t_val, (int, float)) else "n/a"
            desc = str(day.get("description", "n/a")).capitalize()
            lines.append(f"{day['date']:<12}{t_fmt:>10}  {desc}")

    return "\n".join(lines)


# Run the interactive CLI loop exiting on blank input.
def run_cli(
    api_key: str,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
    cache: Optional[WeatherCache] = None,
    session: Optional[requests.Session] = None,
) -> None:
    active_cache = cache if cache is not None else WeatherCache()
    output_fn("=== Live OpenWeather App (Metric Units) ===")

    while True:
        city = input_fn("\nCity (blank to quit): ").strip()
        if not city:
            output_fn("Goodbye!")
            break
        report, error, from_cache = get_weather_report(
            city,
            api_key=api_key,
            cache=active_cache,
            session=session,
        )
        if error or report is None:
            output_fn(error or "Failed to retrieve weather.")
            continue
        output_fn(format_weather_report(report, from_cache=from_cache))


# Launch an optional lightweight Tkinter desktop interface.
def run_gui(api_key: str) -> None:
    import tkinter as tk
    from tkinter import scrolledtext

    cache = WeatherCache()
    root = tk.Tk()
    root.title("OpenWeather App")
    root.geometry("540x420")

    top_frame = tk.Frame(root, padx=12, pady=10)
    top_frame.pack(fill=tk.X)

    tk.Label(top_frame, text="City:").pack(side=tk.LEFT)
    city_var = tk.StringVar()
    entry = tk.Entry(top_frame, textvariable=city_var, width=28)
    entry.pack(side=tk.LEFT, padx=8)

    output_box = scrolledtext.ScrolledText(root, wrap=tk.WORD, font=("Consolas", 10), padx=10, pady=10)
    output_box.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 12))
    output_box.configure(state=tk.DISABLED)

    def lookup() -> None:
        city = city_var.get().strip()
        report, err, from_cache = get_weather_report(city, api_key=api_key, cache=cache)
        text = err if (err or report is None) else format_weather_report(report, from_cache=from_cache)
        output_box.configure(state=tk.NORMAL)
        output_box.delete("1.0", tk.END)
        output_box.insert(tk.END, text.strip())
        output_box.configure(state=tk.DISABLED)

    tk.Button(top_frame, text="Get Weather", command=lookup).pack(side=tk.LEFT)
    entry.bind("<Return>", lambda _event: lookup())
    entry.focus_set()
    root.mainloop()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="OpenWeather CLI & optional Tkinter app")
    parser.add_argument("--city", help="Fetch weather once for a specific city and exit")
    parser.add_argument("--gui", action="store_true", help="Launch optional Tkinter GUI")
    args = parser.parse_args(argv)

    api_key = get_api_key()
    if not api_key:
        print("Missing OPENWEATHER_KEY. Copy .env.example to .env and add your OpenWeatherMap API key.")
        return 1

    if args.gui:
        run_gui(api_key)
        return 0

    if args.city:
        report, err, from_cache = get_weather_report(args.city, api_key=api_key)
        if err or report is None:
            print(err)
            return 1
        print(format_weather_report(report, from_cache=from_cache))
        return 0

    run_cli(api_key)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye!")
