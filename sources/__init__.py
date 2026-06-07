import importlib
import pkgutil
import sources
from sources.base import RateSource

# currency code -> country code (for emoji flag)
_CURRENCY_COUNTRY = {
    "USD": "US", "EUR": "EU", "JPY": "JP", "GBP": "GB", "AUD": "AU",
    "CAD": "CA", "CHF": "CH", "CNY": "CN", "HKD": "HK", "NZD": "NZ",
    "SEK": "SE", "NOK": "NO", "DKK": "DK", "SGD": "SG", "MXN": "MX",
    "BRL": "BR", "ZAR": "ZA", "INR": "IN", "KRW": "KR", "TRY": "TR",
    "RUB": "RU", "PLN": "PL", "THB": "TH", "IDR": "ID", "MYR": "MY",
    "PHP": "PH", "CZK": "CZ", "HUF": "HU", "ILS": "IL", "CLP": "CL",
    "AED": "AE", "SAR": "SA",
}

def currency_flag(code: str) -> str:
    country = _CURRENCY_COUNTRY.get(code.upper(), "")
    if not country or country == "EU":
        return "🇪🇺" if country == "EU" else "💱"
    return "".join(chr(0x1F1E6 + ord(c) - ord("A")) for c in country)

_registry: dict[str, RateSource] = {}

def _load():
    for mod_info in pkgutil.iter_modules(sources.__path__):
        if mod_info.name == "base":
            continue
        mod = importlib.import_module(f"sources.{mod_info.name}")
        for attr in vars(mod).values():
            if isinstance(attr, type) and issubclass(attr, RateSource) and attr is not RateSource:
                instance = attr()
                _registry[instance.name] = instance

_load()

def get_source(name: str) -> RateSource:
    return _registry[name]

def list_sources() -> list[str]:
    return list(_registry.keys())
