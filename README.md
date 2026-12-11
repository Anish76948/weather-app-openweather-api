# Weather App with Live OpenWeather API

A Python CLI (with an optional Tkinter GUI) that fetches current weather and a 5-day forecast in metric units (`°C`) from the OpenWeatherMap REST API while keeping API credentials safely outside source control.

## Features

- **Current Weather & 5-Day Forecast**: Queries `/data/2.5/weather` and `/data/2.5/forecast` with `units=metric` and `timeout=10`, displaying temperature, feels-like temperature, humidity, weather description, wind speed, and a multi-day forecast table.
- **API Key Protection**: Loads `OPENWEATHER_KEY` from a local `.env` file via `python-dotenv`. `.env` is listed in `.gitignore` so secrets are never committed to GitHub.
- **Resilient Error Handling**: Gracefully handles unknown cities (`404`), invalid/unactivated keys (`401`), network errors (`requests.exceptions.RequestException`), and missing JSON fields via `.get()`.
- **Short In-Memory Caching**: Caches lookups for 5 minutes (`300` seconds) to avoid redundant API calls during a session.
- **CLI + Optional Tkinter GUI**: Interactive terminal loop (exits on blank input), single-city `--city` flag, and optional `--gui` desktop window.

## Setup & API Key Instructions

1. Sign up for a free account at [openweathermap.org](https://openweathermap.org/) and generate an API key (new keys can take up to a couple of hours to activate).
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Create your local `.env` file from the template:
   ```bash
   cp .env.example .env
   ```
   Then edit `.env` and set your key:
   ```env
   OPENWEATHER_KEY=your_actual_key_here
   ```
4. Verify `.env` is untracked before committing anything:
   ```bash
   git status
   ```

## How to Run

Interactive CLI mode:
```bash
python weather_app.py
```

Single city lookup:
```bash
python weather_app.py --city London
```

Optional Tkinter GUI mode:
```bash
python weather_app.py --gui
```

## Running Tests

Runs full automated unit tests using mocked API responses (covers 5 cities, 404/401/network errors, caching, missing JSON keys, and `.env` loading):

```bash
python -m unittest test_weather_app.py -v
```

## Sample Run

See [sample_run.txt](sample_run.txt) and [screenshots/sample_run.png](screenshots/sample_run.png) for a live API session querying five cities (`London`, `Tokyo`, `Mumbai`, `New York`, `Paris`), handling an unknown city (`404`), and returning a cached lookup.
