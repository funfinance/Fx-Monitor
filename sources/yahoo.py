import asyncio
import math
from fastapi import HTTPException
import yfinance as yf
from sources.base import RateSource
from sources import currency_flag

_YAHOO_CURRENCIES = {
    "USD": "US Dollar", "EUR": "Euro", "JPY": "Japanese Yen",
    "GBP": "British Pound", "AUD": "Australian Dollar", "CAD": "Canadian Dollar",
    "CHF": "Swiss Franc", "CNY": "Chinese Yuan", "HKD": "Hong Kong Dollar",
    "NZD": "New Zealand Dollar", "SEK": "Swedish Krona", "NOK": "Norwegian Krone",
    "DKK": "Danish Krone", "SGD": "Singapore Dollar", "MXN": "Mexican Peso",
    "BRL": "Brazilian Real", "ZAR": "South African Rand", "INR": "Indian Rupee",
    "KRW": "South Korean Won", "TRY": "Turkish Lira", "PLN": "Polish Zloty",
    "THB": "Thai Baht", "IDR": "Indonesian Rupiah", "MYR": "Malaysian Ringgit",
    "PHP": "Philippine Peso", "AED": "UAE Dirham", "SAR": "Saudi Riyal",
}


class YahooSource(RateSource):
    name = "Yahoo Finance"

    async def get_currencies(self) -> list[dict]:
        return [{"code": code, "name": name, "flag": currency_flag(code)}
                for code, name in sorted(_YAHOO_CURRENCIES.items())]

    def _fetch_rate(self, base: str, quote: str) -> float:
        df = yf.Ticker(f"{base}{quote}=X").history(period="1d", interval="1m")
        if df.empty:
            raise LookupError(f"No data for {base}/{quote}")
        closes = df["Close"].dropna()
        if closes.empty:
            raise LookupError(f"No valid close price for {base}/{quote}")
        val = float(closes.iloc[-1])
        if not math.isfinite(val):
            raise LookupError(f"Invalid rate for {base}/{quote}")
        return val

    def _fetch_history(self, base: str, quote: str, start: str, end: str, interval: str) -> list[dict]:
        df = yf.Ticker(f"{base}{quote}=X").history(start=start, end=end, interval=interval)
        if df.empty:
            return []
        df.index = df.index.tz_localize(None) if df.index.tzinfo is None else df.index.tz_convert(None)
        out = []
        for idx, row in df.iterrows():
            val = float(row["Close"])
            if math.isfinite(val):
                out.append({"date": str(idx), "rate": val})
        return out

    async def get_rate(self, base: str, quote: str) -> float:
        if base == quote:
            return 1.0
        try:
            return await asyncio.to_thread(self._fetch_rate, base, quote)
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Yahoo Finance error for {base}/{quote}: {e}")

    async def get_history(self, base: str, quote: str, start: str, end: str, interval: str = "1d") -> list[dict]:
        try:
            return await asyncio.to_thread(self._fetch_history, base, quote, start, end, interval)
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Yahoo Finance history error for {base}/{quote}: {e}")
