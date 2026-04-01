import os
import httpx
from typing import Any
from fastapi import HTTPException
from src.app.core.config import settings
from src.app.core.http import create_http_client

OPENMETEO_URL = "https://api.open-meteo.com/v1/forecast"
RAIN_CODES = {51, 52, 53, 54, 55, 56, 57, 61, 62, 63, 64, 65, 66, 67, 80, 81, 82}


class WeatherImporter:
    """Импортер погодных задач из Open-Meteo API."""
    def __init__(self, http_client: httpx.AsyncClient):
        self.client = http_client

    async def fetch_raw(self, **kwargs) -> dict:
        lat = kwargs["lat"]
        lon = kwargs["lon"]
        days = kwargs.get("days")
        request_id = kwargs.get("request_id")
        params = {
            "latitude": lat,
            "longitude": lon,
            "daily": "weathercode,temperature_2m_max,temperature_2m_min",
            "forecast_days": days,
            "timezone": "auto"
        }

        try:
            response = await self.client.get(OPENMETEO_URL, params=params)
            response.raise_for_status()
            return response.json()

        except httpx.TimeoutException:
            raise HTTPException(status_code=502, detail="Timeout while fetching weather data")
        except httpx.HTTPStatusError as e:
            if 500 <= e.response.status_code < 600:
                raise HTTPException(
                    status_code=502,
                    detail=f"Open-Meteo API server error ({e.response.status_code})"
                )
            elif 400 <= e.response.status_code < 500:
                raise HTTPException(
                    status_code=400,
                    detail=f"Bad request to Open-Meteo API ({e.response.status_code})"
                )
            else:
                raise

    def normalize(
        self,
        raw: dict,
        lat: float,
        lon: float,
        hot_from: float = 25.0,
        cold_to: float = 0.0,
        **kwargs
    ) -> list[dict[str, Any]]:
        tasks = []
        daily = raw.get("daily", {})
        dates = daily.get("time", [])
        codes = daily.get("weathercode", [])
        temps_max = daily.get("temperature_2m_max", [])
        temps_min = daily.get("temperature_2m_min", [])

        lat_fmt = f"{lat:.2f}"
        lon_fmt = f"{lon:.2f}"

        for i, date_str in enumerate(dates):
            code = codes[i] if i < len(codes) else None
            temp_max = temps_max[i] if i < len(temps_max) else None
            temp_min = temps_min[i] if i < len(temps_min) else None

            if code in RAIN_CODES:
                tasks.append({
                    "title": "Взять зонт",
                    "date": date_str,
                    "type": "task",
                    "status": "todo",
                    "source": "open-meteo",
                    "meta": {"source_id": f"openmeteo_{lat_fmt}_{lon_fmt}_{date_str}_rain"}
                })

            if temp_max is not None and temp_max >= hot_from:
                tasks.append({
                    "title": "Пить больше воды",
                    "date": date_str,
                    "type": "task",
                    "status": "todo",
                    "source": "open-meteo",
                    "meta": {"source_id": f"openmeteo_{lat_fmt}_{lon_fmt}_{date_str}_hot"}
                })

            if temp_min is not None and temp_min <= cold_to:
                tasks.append({
                    "title": "Тёплая одежда",
                    "date": date_str,
                    "type": "task",
                    "status": "todo",
                    "source": "open-meteo",
                    "meta": {"source_id": f"openmeteo_{lat_fmt}_{lon_fmt}_{date_str}_cold"}
                })

        return tasks
