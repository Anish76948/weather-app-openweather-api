"""Automated unit tests for the OpenWeather App (no real API key required)."""

import os
import tempfile
import unittest
from unittest.mock import Mock

import requests

import weather_app


def make_response(status_code: int, payload: dict | None = None) -> Mock:
    resp = Mock()
    resp.status_code = status_code
    resp.json.return_value = payload or {}
    return resp


def sample_current_payload(city: str, country: str, temp: float, humidity: int, desc: str, wind: float) -> dict:
    return {
        "name": city,
        "sys": {"country": country},
        "main": {"temp": temp, "feels_like": temp - 0.5, "humidity": humidity},
        "weather": [{"description": desc}],
        "wind": {"speed": wind},
    }


def sample_forecast_payload(base_temp: float) -> dict:
    return {
        "list": [
            {"dt_txt": "2026-12-09 09:00:00", "main": {"temp": base_temp - 1}, "weather": [{"description": "cloudy"}]},
            {"dt_txt": "2026-12-09 12:00:00", "main": {"temp": base_temp}, "weather": [{"description": "clear sky"}]},
            {"dt_txt": "2026-12-10 12:00:00", "main": {"temp": base_temp + 1.2}, "weather": [{"description": "light rain"}]},
            {"dt_txt": "2026-12-11 12:00:00", "main": {"temp": base_temp + 0.5}, "weather": [{"description": "few clouds"}]},
        ]
    }


class TestWeatherApp(unittest.TestCase):
    def test_five_cities_cli_and_forecast_formatting(self) -> None:
        cities = {
            "London": ("GB", 9.4, 81, "light rain", 4.6),
            "Tokyo": ("JP", 14.2, 58, "clear sky", 3.1),
            "Mumbai": ("IN", 29.5, 68, "haze", 4.0),
            "New York": ("US", 6.8, 62, "scattered clouds", 5.2),
            "Paris": ("FR", 10.1, 76, "overcast clouds", 3.4),
        }

        def fake_get(url: str, params: dict, timeout: int) -> Mock:
            self.assertEqual(params["units"], "metric")
            self.assertEqual(params["appid"], "dummy-key")
            self.assertEqual(timeout, 10)
            city = params["q"]
            country, temp, hum, desc, wind = cities[city]
            if url == weather_app.CURRENT_WEATHER_URL:
                return make_response(200, sample_current_payload(city, country, temp, hum, desc, wind))
            return make_response(200, sample_forecast_payload(temp))

        fake_session = Mock()
        fake_session.get.side_effect = fake_get

        inputs = iter(["London", "Tokyo", "Mumbai", "New York", "Paris", ""])
        outputs: list[str] = []
        weather_app.run_cli(
            api_key="dummy-key",
            input_fn=lambda _: next(inputs),
            output_fn=outputs.append,
            session=fake_session,
        )
        joined = "\n".join(outputs)
        for city in cities:
            self.assertIn(f"=== Weather for {city},", joined)
        self.assertIn("5-Day Forecast:", joined)
        self.assertIn("2026-12-09", joined)
        self.assertIn("Goodbye!", joined)

    def test_error_handling_404_401_and_network_exception(self) -> None:
        session_404 = Mock()
        session_404.get.return_value = make_response(404)
        report, err, _ = weather_app.get_weather_report("Atlantis", "k", session=session_404)
        self.assertIsNone(report)
        self.assertIn("City not found", err or "")

        session_401 = Mock()
        session_401.get.return_value = make_response(401)
        report, err, _ = weather_app.get_weather_report("London", "bad-key", session=session_401)
        self.assertIsNone(report)
        self.assertIn("401", err or "")

        session_net = Mock()
        session_net.get.side_effect = requests.exceptions.ConnectionError("offline")
        report, err, _ = weather_app.get_weather_report("London", "k", session=session_net)
        self.assertIsNone(report)
        self.assertIn("Network problem", err or "")

    def test_cache_avoids_duplicate_requests(self) -> None:
        fake_session = Mock()
        fake_session.get.side_effect = [
            make_response(200, sample_current_payload("Delhi", "IN", 22.0, 50, "clear sky", 2.0)),
            make_response(200, sample_forecast_payload(22.0)),
        ]
        now = [100.0]
        cache = weather_app.WeatherCache(ttl_seconds=300, clock=lambda: now[0])

        report1, err1, cached1 = weather_app.get_weather_report("Delhi", "k", cache=cache, session=fake_session)
        report2, err2, cached2 = weather_app.get_weather_report("delhi", "k", cache=cache, session=fake_session)

        self.assertIsNone(err1)
        self.assertIsNone(err2)
        self.assertFalse(cached1)
        self.assertTrue(cached2)
        self.assertEqual(fake_session.get.call_count, 2)
        assert report1 is not None and report2 is not None
        self.assertEqual(report1.city, report2.city)

    def test_missing_nested_fields_do_not_crash(self) -> None:
        fake_session = Mock()
        fake_session.get.side_effect = [
            make_response(200, {"name": "MinimalCity"}),
            make_response(404),
        ]
        report, err, _ = weather_app.get_weather_report("MinimalCity", "k", session=fake_session)
        self.assertIsNone(err)
        assert report is not None
        rendered = weather_app.format_weather_report(report)
        self.assertIn("MinimalCity", rendered)
        self.assertIn("n/a", rendered)

    def test_get_api_key_rejects_placeholder_and_reads_env_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            env_file = os.path.join(tmp_dir, ".env")
            with open(env_file, "w", encoding="utf-8") as handle:
                handle.write("OPENWEATHER_KEY=your_openweather_api_key_here\n")
            os.environ.pop("OPENWEATHER_KEY", None)
            self.assertIsNone(weather_app.get_api_key(env_file))

            with open(env_file, "w", encoding="utf-8") as handle:
                handle.write("OPENWEATHER_KEY=real_test_key_123\n")
            os.environ.pop("OPENWEATHER_KEY", None)
            self.assertEqual(weather_app.get_api_key(env_file), "real_test_key_123")
            os.environ.pop("OPENWEATHER_KEY", None)


if __name__ == "__main__":
    unittest.main()
