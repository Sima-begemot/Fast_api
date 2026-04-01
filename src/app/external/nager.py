from __future__ import annotations
from typing import Any, Dict, List
import re
import httpx
from fastapi import HTTPException, status

from src.app.core.http import create_http_client

NAGER_BASE_URL = "https://date.nager.at/api/v3/PublicHolidays"


class NagerImporter:
    """Импортер праздников из Nager.Date API."""

    _slug_non_alnum = re.compile(r"[^a-z0-9]+")
    _slug_multi_underscore = re.compile(r"_+")

    def __init__(self, http_client: httpx.AsyncClient):
        self.client = http_client

    @staticmethod
    def slugify(text: str, *, max_len: int = 40) -> str:
        t = text.lower()
        t = NagerImporter._slug_non_alnum.sub("_", t)
        t = NagerImporter._slug_multi_underscore.sub("_", t).strip("_")
        if len(t) > max_len:
            t = t[:max_len].rstrip("_")
        return t or "item"

    @staticmethod
    def validate_country(country: str) -> str:
        if not country or not re.fullmatch(r"^[A-Za-z]{2}$", country):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid country code: {country}"
            )
        return country.upper()

    @staticmethod
    def validate_year(year: int) -> int:
        if year < 1900 or year > 2100:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid year: {year}. Must be between 1900 and 2100."
            )
        return year

    async def fetch_raw(self, **kwargs) -> List[Dict[str, Any]]:
        country = self.validate_country(kwargs.get("country"))
        year = self.validate_year(kwargs.get("year"))
        url = f"{NAGER_BASE_URL}/{year}/{country}"

        try:
            response = await self.client.get(url)
            response.raise_for_status()
            return response.json()
        except (httpx.RequestError, httpx.TimeoutException) as e:
            raise HTTPException(status_code=502, detail=f"Ошибка запроса к внешнему API: {e}")
        except httpx.HTTPStatusError as e:
            raise HTTPException(
                status_code=502,
                detail=f"Внешний API вернул ошибку {e.response.status_code}"
            )
        except ValueError as e:
            raise HTTPException(status_code=500, detail=f"Ошибка обработки данных Nager API: {e}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Неизвестная ошибка при обращении к API: {e}")

    def normalize(self, raw: List[Dict[str, Any]], **kwargs) -> List[Dict[str, Any]]:
        country = kwargs.get("country")
        if not country:
            raise ValueError("country is required for normalization")

        tasks = []
        seen_ids = set()

        for holiday in raw or []:
            date_str = holiday.get("date")
            name = holiday.get("localName") or holiday.get("name")
            if not date_str or not name:
                continue

            slug = self.slugify(name)
            source_id = f"nager_{country.lower()}_{date_str}_{slug}"

            if source_id in seen_ids:
                continue
            seen_ids.add(source_id)

            tasks.append({
                "title": name,
                "date": date_str,
                "type": "holiday",
                "status": "todo",
                "source": "nager",
                "meta": {"source_id": source_id, "country": country.upper()}
            })

        return tasks
