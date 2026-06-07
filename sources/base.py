from abc import ABC, abstractmethod


class RateSource(ABC):
    name: str = ""

    @abstractmethod
    async def get_currencies(self) -> list[dict]:
        """Return list of {code, name, flag} dicts."""

    @abstractmethod
    async def get_rate(self, base: str, quote: str) -> float:
        """Return current exchange rate base -> quote."""

    @abstractmethod
    async def get_history(self, base: str, quote: str, start: str, end: str, interval: str = "1d") -> list[dict]:
        """Return list of {datetime, rate} dicts sorted ascending."""
