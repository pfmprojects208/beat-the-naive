"""Descarga cuentas trimestrales y anuales desde SEC EDGAR.

Guarda los datos en data/raw/fundamentals/, sin modificar. La extracción de
conceptos XBRL (ventas, beneficio, etc.) se hace en build_dataset.py, ya que
requiere resolver las etiquetas por prioridad y las cifras acumuladas.
Ver sección "Datos de empresa (SEC EDGAR)" del README.
"""

import json
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

TICKERS = [
    "AAPL", "MSFT", "NVDA", "ADBE", "GOOGL",
    "AMZN", "TSLA", "HD", "PG", "KO", "WMT", "COST",
    "JNJ", "PFE", "MRK",
    "XOM", "CVX",
    "CAT", "UNP", "LMT",
]

# La SEC reasignó el ticker XOM a una nueva sociedad holding (CIK 2115436) sin apenas
# histórico; se fuerza el CIK de Exxon Mobil Corporation, que sí tiene el histórico completo.
CIK_OVERRIDES = {"XOM": 34088}

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"

# La SEC limita el acceso a 10 peticiones por segundo.
REQUEST_DELAY_SECONDS = 0.15

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "fundamentals"


def get_cik_map(headers: dict) -> dict[str, int]:
    response = requests.get(TICKERS_URL, headers=headers, timeout=30)
    response.raise_for_status()
    payload = response.json()
    return {entry["ticker"].upper(): entry["cik_str"] for entry in payload.values()}


def main() -> None:
    load_dotenv()
    headers = {"User-Agent": os.environ["SEC_USER_AGENT"]}

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    print("Descargando company_tickers.json...")
    cik_map = get_cik_map(headers)
    (RAW_DIR / "company_tickers.json").write_text(json.dumps(cik_map))
    time.sleep(REQUEST_DELAY_SECONDS)

    for ticker in TICKERS:
        cik = CIK_OVERRIDES.get(ticker, cik_map.get(ticker))
        if cik is None:
            print(f"  {ticker}: CIK no encontrado, se omite")
            continue

        print(f"Descargando companyfacts de {ticker} (CIK {cik})...")
        response = requests.get(
            COMPANYFACTS_URL.format(cik=cik), headers=headers, timeout=30
        )
        response.raise_for_status()

        out_path = RAW_DIR / f"{ticker}.json"
        out_path.write_text(response.text)
        print(f"  -> {out_path}")

        time.sleep(REQUEST_DELAY_SECONDS)


if __name__ == "__main__":
    main()
