"""Minimal async client for the EOS REST API."""

from __future__ import annotations

import json

from typing import Any

import aiohttp

from .const import RUN_TIMEOUT


class EosError(Exception):
    """Raised when EOS cannot be reached or returns an error."""


class EosApi:
    """Talk to one EOS server."""

    def __init__(self, session: aiohttp.ClientSession, base_url: str) -> None:
        self._session = session
        self._base = base_url.rstrip("/")

    async def _request(
        self, method: str, path: str, *, timeout: float = 20, json_body: Any = None
    ) -> Any:
        url = f"{self._base}{path}"
        try:
            async with self._session.request(
                method,
                url,
                json=json_body,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as response:
                if response.status == 404:
                    return None
                if response.status >= 400:
                    try:
                        problem = await response.json()
                        detail = problem.get("detail") or problem.get("title")
                    except (aiohttp.ContentTypeError, ValueError):
                        detail = await response.text()
                    raise EosError(f"HTTP {response.status}: {detail}")
                body = await response.read()
                if not body:
                    return None  # e.g. empty body from PUT imports
                return json.loads(body)
        except (aiohttp.ClientError, OSError, TimeoutError) as err:
            raise EosError(str(err)) from err

    async def health(self) -> dict[str, Any]:
        """Return the health document, raises EosError if EOS is not reachable."""
        return await self._request("GET", "/v1/health")

    async def plan(self) -> dict[str, Any] | None:
        """Latest energy management plan, None if no plan exists yet."""
        return await self._request("GET", "/v1/energy-management/plan")

    async def solution(self) -> dict[str, Any] | None:
        """Latest optimization solution, None if none exists yet."""
        return await self._request("GET", "/v1/energy-management/optimization/solution")

    async def put_config(self, path: str, value: Any) -> None:
        """Write one configuration value, e.g. path 'devices/inverters'."""
        await self._request("PUT", f"/v1/config/{path}", json_body=value)

    async def put_import(self, provider: str, body: dict[str, Any]) -> None:
        """Import a forecast or price series, e.g. provider 'PVForecastImport'."""
        await self._request("PUT", f"/v1/prediction/import/{provider}", json_body=body)

    async def put_measurement(self, key: str, value: float, when_iso: str) -> None:
        """Write one measured value, e.g. key 'ev1-soc-factor' with value 0.42."""
        from urllib.parse import urlencode

        query = urlencode({"datetime": when_iso, "key": key, "value": value})
        await self._request("PUT", f"/v1/measurement/value?{query}")

    async def run(self) -> dict[str, Any] | None:
        """Start an optimization run and return the resulting plan."""
        return await self._request(
            "POST", "/v1/energy-management/run", timeout=RUN_TIMEOUT, json_body={}
        )
