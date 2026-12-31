import math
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
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"Frankfurter API error: {e}")

    async def get_rate(self, base: str, quote: str) -> float:
        if base == quote:
            return 1.0
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                r = await client.get(f"{self._base_url}/latest", params={"from": base, "to": quote})
                r.raise_for_status()
                val = float(r.json()["rates"][quote])
                if not math.isfinite(val):
                    raise HTTPException(status_code=502, detail="Invalid rate returned by Frankfurter")
                return val
        except httpx.TimeoutException:
            raise HTTPException(status_code=504, detail="Frankfurter API timeout")
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as e:
            raise HTTPException(status_code=502, detail=f"Frankfurter rate unavailable for {base}/{quote}: {e}")

    async def get_history(self, base: str, quote: str, start: str, end: str, interval: str = "1d") -> list[dict]:
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                r = await client.get(f"{self._base_url}/{start}..{end}",
                                     params={"from": base, "to": quote})
                r.raise_for_status()
                rates = r.json().get("rates", {})
                out = []
                for d, v in sorted(rates.items()):
                    if quote in v and math.isfinite(float(v[quote])):
                        out.append({"date": d, "rate": float(v[quote])})
                return out
        except httpx.TimeoutException:
            raise HTTPException(status_code=504, detail="Frankfurter API timeout")
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as e:
            raise HTTPException(status_code=502, detail=f"Frankfurter history unavailable for {base}/{quote}: {e}")
