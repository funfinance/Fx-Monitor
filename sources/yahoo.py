import asyncio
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
            raise ValueError(f"No data for {base}/{quote}")
        return float(df["Close"].iloc[-1])

    def _fetch_history(self, base: str, quote: str, start: str, end: str, interval: str) -> list[dict]:
        df = yf.Ticker(f"{base}{quote}=X").history(start=start, end=end, interval=interval)
        if df.empty:
            return []
        df.index = df.index.tz_localize(None) if df.index.tzinfo is None else df.index.tz_convert(None)
        return [{"date": str(idx), "rate": float(row["Close"])} for idx, row in df.iterrows()]

    async def get_rate(self, base: str, quote: str) -> float:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._fetch_rate, base, quote)

    async def get_history(self, base: str, quote: str, start: str, end: str, interval: str = "1d") -> list[dict]:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._fetch_history, base, quote, start, end, interval)
