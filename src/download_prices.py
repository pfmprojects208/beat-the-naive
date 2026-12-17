"""Descarga velas diarias de acciones y ETF desde Alpaca.

Guarda los datos en data/raw/prices/. Ver sección "Precios (Alpaca)" del README.
"""

import os
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

TICKERS = [
    "AAPL", "MSFT", "NVDA", "ADBE", "GOOGL",
    "AMZN", "TSLA", "HD", "PG", "KO", "WMT", "COST",
    "JNJ", "PFE", "MRK",
    "XOM", "CVX",
    "CAT", "UNP", "LMT",
]

CONTEXT_TICKERS = ["SPY", "XLK", "XLC", "XLY", "XLP", "XLV", "XLE", "XLI"]

ALL_TICKERS = TICKERS + CONTEXT_TICKERS

ADJUSTMENTS = ["all", "raw"]

BARS_URL = "https://data.alpaca.markets/v2/stocks/bars"
START_DATE = "2016-01-01"
TIMEFRAME = "1Day"
FEED = "sip"

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "prices"


def fetch_bars(symbols: list[str], adjustment: str, headers: dict) -> pd.DataFrame:
    rows = []
    page_token = None
    while True:
        params = {
            "symbols": ",".join(symbols),
            "timeframe": TIMEFRAME,
            "start": START_DATE,
            "feed": FEED,
            "adjustment": adjustment,
            "limit": 10000,
        }
        if page_token:
            params["page_token"] = page_token

        response = requests.get(BARS_URL, headers=headers, params=params, timeout=30)
        response.raise_for_status()
        payload = response.json()

        for symbol, bars in payload.get("bars", {}).items():
            for bar in bars:
                rows.append(
                    {
                        "ticker": symbol,
                        "date": bar["t"][:10],
                        "open": bar["o"],
                        "high": bar["h"],
                        "low": bar["l"],
                        "close": bar["c"],
                        "volume": bar["v"],
                    }
                )

        page_token = payload.get("next_page_token")
        if not page_token:
            break

    return pd.DataFrame(rows)


def main() -> None:
    load_dotenv()
    headers = {
        "APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"],
        "APCA-API-SECRET-KEY": os.environ["ALPACA_SECRET_KEY"],
    }

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    for adjustment in ADJUSTMENTS:
        print(f"Descargando precios (adjustment={adjustment})...")
        df = fetch_bars(ALL_TICKERS, adjustment, headers)
        out_path = RAW_DIR / f"bars_{adjustment}.parquet"
        df.to_parquet(out_path, index=False)
        print(f"  {len(df)} filas -> {out_path}")


if __name__ == "__main__":
    main()
