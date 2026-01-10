from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .config import CONFIG


@dataclass(frozen=True)
class HttpResponse:
    url: str
    status_code: int
    text: str

    def json(self) -> Any:
        return json.loads(self.text)


class HttpClient:
    """
    Minimal HTTP client with retries and a consistent User-Agent.
    """

    def __init__(self) -> None:
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": CONFIG.user_agent})

        retry = Retry(
            total=5,
            connect=5,
            read=5,
            backoff_factor=0.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset(["GET", "POST"]),
            raise_on_status=True,
            respect_retry_after_header=True,
        )
        adapter = HTTPAdapter(max_retries=retry)
        self._session.mount("https://", adapter)
        self._session.mount("http://", adapter)

    def get_text(self, url: str, *, params: Optional[dict[str, Any]] = None) -> HttpResponse:
        resp = self._session.get(url, params=params, timeout=CONFIG.http_timeout_seconds)
        resp.raise_for_status()
        return HttpResponse(url=str(resp.url), status_code=resp.status_code, text=resp.text)

    def get_json(self, url: str, *, params: Optional[dict[str, Any]] = None) -> Any:
        return self.get_text(url, params=params).json()

    def post_text(self, url: str, *, json_body: Optional[dict[str, Any]] = None) -> HttpResponse:
        resp = self._session.post(url, json=json_body, timeout=CONFIG.http_timeout_seconds)
        resp.raise_for_status()
        return HttpResponse(url=str(resp.url), status_code=resp.status_code, text=resp.text)

    def post_json(self, url: str, *, json_body: Optional[dict[str, Any]] = None) -> Any:
        return self.post_text(url, json_body=json_body).json()


HTTP = HttpClient()





