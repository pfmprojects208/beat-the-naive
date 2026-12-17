"""Descarga velas diarias de acciones y ETF desde Alpaca.

Guarda los datos en data/raw/prices/. Ver sección "Precios (Alpaca)" del README.
"""

TICKERS = [
    "AAPL", "MSFT", "NVDA", "ADBE", "GOOGL",
    "AMZN", "TSLA", "HD", "PG", "KO", "WMT", "COST",
    "JNJ", "PFE", "MRK",
    "XOM", "CVX",
    "CAT", "UNP", "LMT",
]

CONTEXT_TICKERS = ["SPY", "XLK", "XLC", "XLY", "XLP", "XLV", "XLE", "XLI"]


def main() -> None:
    raise NotImplementedError


if __name__ == "__main__":
    main()
