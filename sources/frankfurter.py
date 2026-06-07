import httpx
from fastapi import HTTPException
from sources.base import RateSource
from sources import currency_flag

_TIMEOUT = httpx.Timeout(10.0)


class FrankfurterSource(RateSource):
    name = "Frankfurter"
    _base_url = "https://api.frankfurter.dev/v1"

    async def get_currencies(self) -> list[dict]:
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                r = await client.get(f"{self._base_url}/currencies")
                r.raise_for_status()
                data = r.json()
                return [{"code": code, "name": name, "flag": currency_flag(code)}
                        for code, name in sorted(data.items())]
        except httpx.TimeoutException:
            raise HTTPException(status_code=504, detail="Frankfurter API timeout")

    async def get_rate(self, base: str, quote: str) -> float:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            r = await client.get(f"{self._base_url}/latest", params={"from": base, "to": quote})
            r.raise_for_status()
            return r.json()["rates"][quote]

    async def get_history(self, base: str, quote: str, start: str, end: str, interval: str = "1d") -> list[dict]:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            r = await client.get(f"{self._base_url}/{start}..{end}",
                                 params={"from": base, "to": quote})
            r.raise_for_status()
            rates = r.json()["rates"]
            return [{"date": d, "rate": v[quote]} for d, v in sorted(rates.items())]
