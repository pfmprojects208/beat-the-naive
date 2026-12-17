"""Descarga series macroeconómicas desde FRED (VIX y tipos de interés).

Guarda los datos en data/raw/macro/. Ver sección
"Contexto económico (FRED)" del README.
"""

import os
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

SERIES = ["VIXCLS", "DGS2", "DGS10"]

FRED_URL = "https://api.stlouisfed.org/fred/series/observations"
START_DATE = "2016-01-01"

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "macro"


def fetch_series(series_id: str, api_key: str) -> pd.DataFrame:
    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "observation_start": START_DATE,
    }
    response = requests.get(FRED_URL, params=params, timeout=30)
    response.raise_for_status()
    observations = response.json()["observations"]

    df = pd.DataFrame(observations)[["date", "value"]]
    df["value"] = pd.to_numeric(df["value"], errors="coerce")  # "." = dato ausente
    return df.rename(columns={"value": series_id})


def main() -> None:
    load_dotenv()
    api_key = os.environ["FRED_API_KEY"]

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    df = None
    for series_id in SERIES:
        print(f"Descargando {series_id}...")
        series_df = fetch_series(series_id, api_key)
        df = series_df if df is None else df.merge(series_df, on="date", how="outer")

    df = df.sort_values("date").reset_index(drop=True)
    out_path = RAW_DIR / "fred.parquet"
    df.to_parquet(out_path, index=False)
    print(f"{len(df)} filas -> {out_path}")


if __name__ == "__main__":
    main()
