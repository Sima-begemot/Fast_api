from __future__ import annotations
from typing import Any, Optional, List
from datetime import date
import hashlib
from fastapi import HTTPException
import httpx
from pydantic import BaseModel, Field

from src.app.core.http import create_http_client

SPACEFLIGHT_URL = "https://api.spaceflightnewsapi.net/v4/articles/"


class ArticleModel(BaseModel):
    id: Optional[int]
    title: str
    url: str
    published_at: str


class ArticlesResponseModel(BaseModel):
    results: List[ArticleModel]


class NewsImporter:
    """Импортер новостей из Spaceflight News API."""
    def __init__(self, http_client: httpx.AsyncClient):
        self.client = http_client

    async def fetch_raw(self, **kwargs) -> ArticlesResponseModel:
        q: str = kwargs.get("q")
        from_date: Optional[date] = kwargs.get("from_")
        limit: int = kwargs.get("limit", 20)
        params = {"search": q, "limit": limit}
        if from_date:
            params["published_at_gte"] = from_date.isoformat()

        try:
            response = await self.client.get(SPACEFLIGHT_URL, params=params)
            response.raise_for_status()
            data =  response.json()
            return ArticlesResponseModel.parse_obj(data)

        except httpx.TimeoutException:
            raise HTTPException(
                status_code=502,
                detail="Timeout while fetching news from Spaceflight API"
            )
        except httpx.HTTPStatusError as e:
            if 500 <= e.response.status_code < 600:
                raise HTTPException(
                    status_code=502,
                    detail=f"Spaceflight API server error ({e.response.status_code})"
                )
            elif 400 <= e.response.status_code < 500:
                raise HTTPException(
                    status_code=400,
                    detail=f"Bad request to Spaceflight API ({e.response.status_code})"
                )
            else:
                raise
        except ValueError as e:
            raise HTTPException(status_code=500, detail=f"Invalid data format from Spaceflight API: {e}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Unexpected error while fetching news: {e}")

    def normalize(self, raw: ArticlesResponseModel, **kwargs) -> list[dict[str, Any]]:
        tasks = []
        for article in raw.results:
            article_id = article.id
            url = article.url or ""

            if article_id:
                source_id = f"spaceflight_{article_id}"
            else:
                url_hash = hashlib.sha256(url.encode()).hexdigest()[:8]
                source_id = f"spaceflight_{url_hash}"

            tasks.append({
                "title": article.title or "Untitled",
                "date": article.published_at[:10] if article.published_at else "",
                "type": "news",
                "status": "todo",
                "source": "spaceflight",
                "meta": {
                    "source_id": source_id,
                    "source_url": url
                }
            })

        return tasks
