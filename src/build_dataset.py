"""Combina precios, cuentas y datos macro en el dataset final.

Lee de data/raw/ y escribe data/processed/dataset.parquet.
Ver secciones "Dataset final" y "Comprobaciones automáticas" del README.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
PROCESSED_DIR = Path(__file__).resolve().parent.parent / "data" / "processed"

TICKERS = [
    "AAPL", "MSFT", "NVDA", "ADBE", "GOOGL",
    "AMZN", "TSLA", "HD", "PG", "KO", "WMT", "COST",
    "JNJ", "PFE", "MRK",
    "XOM", "CVX",
    "CAT", "UNP", "LMT",
]

SECTOR_ETF = {
    "AAPL": "XLK", "MSFT": "XLK", "NVDA": "XLK", "ADBE": "XLK",
    "GOOGL": "XLC",
    "AMZN": "XLY", "TSLA": "XLY", "HD": "XLY",
    "PG": "XLP", "KO": "XLP", "WMT": "XLP", "COST": "XLP",
    "JNJ": "XLV", "PFE": "XLV", "MRK": "XLV",
    "XOM": "XLE", "CVX": "XLE",
    "CAT": "XLI", "UNP": "XLI", "LMT": "XLI",
}

MARKET_TICKER = "SPY"
CONTEXT_TICKERS = [MARKET_TICKER] + sorted(set(SECTOR_ETF.values()))

# Etiquetas XBRL por orden de prioridad. Ver "Datos de empresa (SEC EDGAR)" del README.
REVENUE_TAGS = [
    ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"),
    ("us-gaap", "Revenues"),
    ("us-gaap", "SalesRevenueNet"),
]
NET_INCOME_TAGS = [("us-gaap", "NetIncomeLoss")]
EQUITY_TAGS = [
    ("us-gaap", "StockholdersEquity"),
    ("us-gaap", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"),
]
ASSETS_TAGS = [("us-gaap", "Assets")]
LIABILITIES_TAGS = [("us-gaap", "Liabilities")]
SHARES_TAGS = [
    ("dei", "EntityCommonStockSharesOutstanding"),
    ("us-gaap", "CommonStockSharesOutstanding"),
]

TARGET_HORIZON = 5
TTM_QUARTERS = 4
QUARTER_MIN_DAYS = 80
QUARTER_MAX_DAYS = 100


# ---------------------------------------------------------------------------
# Mercado
# ---------------------------------------------------------------------------

def load_price_tables() -> tuple[pd.DataFrame, pd.DataFrame]:
    bars_all = pd.read_parquet(RAW_DIR / "prices" / "bars_all.parquet")
    bars_raw = pd.read_parquet(RAW_DIR / "prices" / "bars_raw.parquet")
    for df in (bars_all, bars_raw):
        df["date"] = pd.to_datetime(df["date"])
    return bars_all, bars_raw


def build_market_table(bars_all: pd.DataFrame, bars_raw: pd.DataFrame) -> pd.DataFrame:
    raw_close = bars_raw[["ticker", "date", "close"]].rename(columns={"close": "close_raw"})
    df = bars_all.merge(raw_close, on=["ticker", "date"], how="left")
    df = df.sort_values(["ticker", "date"]).reset_index(drop=True)

    g_close = df.groupby("ticker")["close"]
    df["ret_1"] = g_close.transform(lambda s: np.log(s / s.shift(1)))
    df["ret_5"] = g_close.transform(lambda s: np.log(s / s.shift(5)))
    df["ret_20"] = g_close.transform(lambda s: np.log(s / s.shift(20)))
    df["vol_20"] = df.groupby("ticker")["ret_1"].transform(lambda s: s.rolling(20).std())
    df["vol_rel"] = df["volume"] / df.groupby("ticker")["volume"].transform(
        lambda s: s.rolling(20).mean()
    )
    df["range_hl"] = (df["high"] - df["low"]) / df["close"]

    cols = ["ticker", "date", "close", "close_raw", "ret_1", "ret_5", "ret_20", "vol_20", "vol_rel", "range_hl"]
    return df[cols]


def compute_target(market: pd.DataFrame) -> pd.DataFrame:
    spy = market.loc[market["ticker"] == MARKET_TICKER].set_index("date")["close"].sort_index()
    spy_fwd_ret = np.log(spy.shift(-TARGET_HORIZON) / spy)

    rows = []
    for ticker in TICKERS:
        s = market.loc[market["ticker"] == ticker].set_index("date")["close"].sort_index()
        stock_fwd_ret = np.log(s.shift(-TARGET_HORIZON) / s)
        y = stock_fwd_ret - spy_fwd_ret.reindex(s.index)
        rows.append(pd.DataFrame({"ticker": ticker, "date": s.index, "y": y.values}))
    return pd.concat(rows, ignore_index=True)


def build_context_table(market: pd.DataFrame) -> pd.DataFrame:
    pivot = market.pivot(index="date", columns="ticker", values=["ret_1", "ret_5", "ret_20"])
    pivot.columns = [f"{ticker}_{metric}" for metric, ticker in pivot.columns]
    return pivot.reset_index()


# ---------------------------------------------------------------------------
# Macro
# ---------------------------------------------------------------------------

def build_macro_table() -> pd.DataFrame:
    macro = pd.read_parquet(RAW_DIR / "macro" / "fred.parquet")
    macro["date"] = pd.to_datetime(macro["date"])
    macro = macro.sort_values("date").reset_index(drop=True)

    # Se usan con un día de retraso porque pueden publicarse después del cierre.
    # FRED no publica en fines de semana/festivos: se arrastra el último valor conocido
    # (ffill) para que un merge_asof posterior no se tope con un NaN de esos días.
    lagged = macro.set_index("date").shift(1).ffill()
    lagged["term_spread"] = lagged["DGS10"] - lagged["DGS2"]
    lagged = lagged.rename(columns={"VIXCLS": "vix", "DGS10": "rate_10y"})
    return lagged[["vix", "rate_10y", "term_spread"]].reset_index()


# ---------------------------------------------------------------------------
# Empresa (SEC EDGAR)
# ---------------------------------------------------------------------------

def load_company_facts(ticker: str) -> dict:
    path = RAW_DIR / "fundamentals" / f"{ticker}.json"
    return json.loads(path.read_text())


def extract_facts(company_facts: dict, taxonomy: str, concept: str) -> list[dict]:
    node = company_facts["facts"].get(taxonomy, {}).get(concept)
    if node is None:
        return []
    unit_key = next(iter(node["units"]))
    return node["units"][unit_key]


def pick_concept(company_facts: dict, candidates: list[tuple[str, str]]) -> list[dict]:
    """Combina las etiquetas candidatas por periodo, en orden de prioridad.

    Las empresas cambian de etiqueta XBRL con el tiempo (p. ej. al adoptar ASC 606
    en 2018), así que una etiqueta puede cubrir bien un tramo de años y no otro.
    Para cada periodo (start, end) se usa la etiqueta de mayor prioridad que lo
    reporte, y se completan los huecos con las siguientes etiquetas candidatas.
    """
    combined = []
    seen_periods = set()
    for taxonomy, concept in candidates:
        facts = extract_facts(company_facts, taxonomy, concept)
        new_periods = set()
        for fact in facts:
            period = (fact.get("start"), fact["end"])
            new_periods.add(period)
            if period in seen_periods:
                continue
            combined.append(fact)
        seen_periods |= new_periods
    return combined


def resolve_point_in_time(facts: list[dict]) -> pd.DataFrame:
    """Para conceptos de balance (foto en un instante): assets, equity, liabilities, acciones."""
    df = pd.DataFrame(facts)
    if df.empty:
        return pd.DataFrame(columns=["end", "filed", "val"])
    df["end"] = pd.to_datetime(df["end"])
    df["filed"] = pd.to_datetime(df["filed"])
    return df[["end", "filed", "val"]].sort_values(["end", "filed"]).reset_index(drop=True)


def derive_liabilities(assets: pd.DataFrame, equity: pd.DataFrame) -> pd.DataFrame:
    """Pasivos = activos - patrimonio, cuando la etiqueta de pasivos no existe."""
    if assets.empty or equity.empty:
        return pd.DataFrame(columns=["end", "filed", "val"])
    merged = assets.merge(equity, on="end", suffixes=("_assets", "_equity"))
    merged["val"] = merged["val_assets"] - merged["val_equity"]
    merged["filed"] = merged[["filed_assets", "filed_equity"]].max(axis=1)
    return merged[["end", "filed", "val"]]


def resolve_quarterly_flow(facts: list[dict]) -> pd.DataFrame:
    """Para conceptos de flujo (ventas, beneficio neto): convierte cifras acumuladas en
    trimestrales restando el acumulado inmediatamente anterior dentro del mismo año fiscal
    (mismo `start`). Cubre tanto el cuarto trimestre (anual - 9 meses) como cualquier otro
    trimestre que solo venga en forma acumulada. Ver "Problemas conocidos" del README.
    """
    df = pd.DataFrame(facts)
    if df.empty:
        return pd.DataFrame(columns=["end", "filed", "val"])
    df["start"] = pd.to_datetime(df["start"])
    df["end"] = pd.to_datetime(df["end"])
    df["filed"] = pd.to_datetime(df["filed"])

    rows = []
    for _, group in df.groupby("start"):
        group = group.sort_values(["end", "filed"])
        for _, fact in group.iterrows():
            prior = group[(group["end"] < fact["end"]) & (group["filed"] <= fact["filed"])]
            if prior.empty:
                # Sin un periodo anterior que restar, solo vale si ya es un trimestre suelto
                # (p. ej. el primer trimestre del año fiscal). Si es acumulado de 6/9/12 meses
                # sin desglose disponible, se descarta en vez de contarlo como un trimestre.
                duration_days = (fact["end"] - fact["start"]).days
                if not (QUARTER_MIN_DAYS <= duration_days <= QUARTER_MAX_DAYS):
                    continue
                val = fact["val"]
            else:
                prior_end = prior["end"].max()
                prior_val = prior.loc[prior["end"] == prior_end].sort_values("filed").iloc[-1]["val"]
                gap_days = (fact["end"] - prior_end).days
                if not (QUARTER_MIN_DAYS <= gap_days <= QUARTER_MAX_DAYS):
                    continue
                val = fact["val"] - prior_val
            rows.append({"end": fact["end"], "filed": fact["filed"], "val": val})

    return pd.DataFrame(rows).sort_values(["end", "filed"]).reset_index(drop=True)


def latest_value_asof(df: pd.DataFrame, as_of: pd.Timestamp) -> float:
    """Valor del periodo más reciente conocido a fecha `as_of` (sin mirar al futuro)."""
    subset = df[df["filed"] <= as_of]
    if subset.empty:
        return np.nan
    max_end = subset["end"].max()
    candidates = subset.loc[subset["end"] == max_end]
    return candidates.sort_values("filed").iloc[-1]["val"]


def safe_div(a: float, b: float) -> float:
    if pd.isna(a) or pd.isna(b) or b == 0:
        return np.nan
    return a / b


def ttm_and_prior_ttm(known: dict) -> tuple[float, float]:
    """Suma los últimos 4 trimestres conocidos (TTM) y los 4 anteriores a esos."""
    ends = sorted(known.keys())
    if len(ends) < TTM_QUARTERS:
        return np.nan, np.nan
    ttm = sum(known[e] for e in ends[-TTM_QUARTERS:])
    if len(ends) < 2 * TTM_QUARTERS:
        return ttm, np.nan
    prior_ttm = sum(known[e] for e in ends[-2 * TTM_QUARTERS:-TTM_QUARTERS])
    return ttm, prior_ttm


def build_fundamentals_timeline(ticker: str) -> pd.DataFrame:
    """Una fila por fecha de presentación (`filed`), con las métricas de empresa calculadas
    solo con lo que se conocía hasta ese momento.
    """
    facts = load_company_facts(ticker)

    revenue = resolve_quarterly_flow(pick_concept(facts, REVENUE_TAGS))
    net_income = resolve_quarterly_flow(pick_concept(facts, NET_INCOME_TAGS))
    equity = resolve_point_in_time(pick_concept(facts, EQUITY_TAGS))
    assets = resolve_point_in_time(pick_concept(facts, ASSETS_TAGS))
    liabilities = resolve_point_in_time(pick_concept(facts, LIABILITIES_TAGS))
    if liabilities.empty:
        liabilities = derive_liabilities(assets, equity)
    shares = resolve_point_in_time(pick_concept(facts, SHARES_TAGS))

    events = sorted(
        set(revenue["filed"]) | set(net_income["filed"]) | set(equity["filed"])
        | set(assets["filed"]) | set(liabilities["filed"]) | set(shares["filed"])
    )

    revenue_known: dict = {}
    net_income_known: dict = {}
    rows = []
    for filed in events:
        for end, val in revenue.loc[revenue["filed"] == filed, ["end", "val"]].itertuples(index=False):
            revenue_known[end] = val
        for end, val in net_income.loc[net_income["filed"] == filed, ["end", "val"]].itertuples(index=False):
            net_income_known[end] = val

        eq = latest_value_asof(equity, filed)
        at = latest_value_asof(assets, filed)
        li = latest_value_asof(liabilities, filed)
        sh = latest_value_asof(shares, filed)

        revenue_ttm, revenue_ttm_prior = ttm_and_prior_ttm(revenue_known)
        net_income_ttm, _ = ttm_and_prior_ttm(net_income_known)

        rows.append(
            {
                "ticker": ticker,
                "filed": filed,
                "revenue_ttm": revenue_ttm,
                "net_income_ttm": net_income_ttm,
                "revenue_growth_yoy": safe_div(revenue_ttm, revenue_ttm_prior) - 1
                if not pd.isna(safe_div(revenue_ttm, revenue_ttm_prior))
                else np.nan,
                "net_margin": safe_div(net_income_ttm, revenue_ttm),
                "roe": safe_div(net_income_ttm, eq),
                "liabilities_assets": safe_div(li, at),
                "shares_outstanding": sh,
            }
        )

    return pd.DataFrame(rows)


def next_session(filed_dates: pd.Series, calendar: np.ndarray) -> np.ndarray:
    """Primera sesión de mercado estrictamente posterior a cada fecha de presentación.

    Para presentaciones anteriores al propio calendario de precios (p. ej. anteriores a
    2016) no hay una sesión real que buscar: se usa el día siguiente como aproximación,
    que basta para mantener el orden cronológico real entre presentaciones antiguas y
    evitar que todas colapsen en la misma fecha.
    """
    calendar = np.sort(calendar)
    values = filed_dates.values
    idx = np.searchsorted(calendar, values, side="right")

    result = np.empty_like(values)
    outside_range = (idx == 0) | (idx == len(calendar))
    result[outside_range] = values[outside_range] + np.timedelta64(1, "D")
    result[~outside_range] = calendar[idx[~outside_range]]
    return result


# ---------------------------------------------------------------------------
# Comprobaciones automáticas
# ---------------------------------------------------------------------------

def run_checks(dataset: pd.DataFrame, calendar: np.ndarray) -> None:
    print("\n--- Comprobaciones automáticas ---")

    dupes = dataset.duplicated(["ticker", "date"]).sum()
    print(f"Duplicados empresa+día: {dupes}")

    has_filed = dataset["filed"].notna()
    bad_dates = (dataset.loc[has_filed, "filed"] >= dataset.loc[has_filed, "date"]).sum()
    print(f"Filas con filed >= date: {bad_dates}")

    calendar = np.sort(calendar)
    missing_total = 0
    for ticker in TICKERS:
        dates = set(dataset.loc[dataset["ticker"] == ticker, "date"])
        first, last = min(dates), max(dates)
        expected = calendar[(calendar >= first) & (calendar <= last)]
        missing = len(expected) - len(dates)
        if missing:
            print(f"  {ticker}: {missing} sesiones faltantes")
        missing_total += missing
    print(f"Sesiones faltantes (total): {missing_total}")

    big_moves = dataset[dataset["ret_1"].abs() > 0.25]
    print(f"Retornos diarios > 25% (revisar a mano): {len(big_moves)}")

    print("Porcentaje de nulos por variable:")
    print(dataset.isna().mean().sort_values(ascending=False).to_string())


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    bars_all, bars_raw = load_price_tables()
    market = build_market_table(bars_all, bars_raw)
    target = compute_target(market)
    context = build_context_table(market)
    macro = build_macro_table()
    calendar = market.loc[market["ticker"] == MARKET_TICKER, "date"].unique()

    frames = []
    for ticker in TICKERS:
        print(f"Procesando {ticker}...")

        comp = market.loc[market["ticker"] == ticker].merge(
            target.loc[target["ticker"] == ticker, ["date", "y"]], on="date"
        )
        comp = comp.merge(context, on="date", how="left")

        sector_etf = SECTOR_ETF[ticker]
        comp["ctx_mkt_ret_5"] = comp[f"{MARKET_TICKER}_ret_5"]
        comp["ctx_sector_ret_5"] = comp[f"{sector_etf}_ret_5"]

        fundamentals = build_fundamentals_timeline(ticker).drop(columns=["ticker"], errors="ignore")
        if not fundamentals.empty:
            fundamentals["filed_next"] = next_session(fundamentals["filed"], calendar)
            comp = pd.merge_asof(
                comp.sort_values("date"),
                fundamentals.sort_values("filed_next"),
                left_on="date",
                right_on="filed_next",
                direction="backward",
            )
        else:
            comp["filed"] = pd.NaT
            comp["revenue_ttm"] = np.nan
            comp["net_income_ttm"] = np.nan
            comp["revenue_growth_yoy"] = np.nan
            comp["net_margin"] = np.nan
            comp["roe"] = np.nan
            comp["liabilities_assets"] = np.nan
            comp["shares_outstanding"] = np.nan

        comp = pd.merge_asof(comp.sort_values("date"), macro, on="date", direction="backward")

        comp["market_cap"] = comp["shares_outstanding"] * comp["close_raw"]
        comp["earnings_yield"] = comp["net_income_ttm"] / comp["market_cap"]
        comp["days_since_filing"] = (comp["date"] - comp["filed"]).dt.days

        frames.append(comp)

    dataset = pd.concat(frames, ignore_index=True)

    columns = [
        "ticker", "date", "y",
        "ret_1", "ret_5", "ret_20", "vol_20", "vol_rel", "range_hl",
        "revenue_growth_yoy", "net_margin", "roe", "liabilities_assets", "earnings_yield",
        "ctx_mkt_ret_5", "ctx_sector_ret_5", "vix", "rate_10y", "term_spread",
        "days_since_filing", "filed",
    ]
    dataset = dataset[columns].sort_values(["ticker", "date"]).reset_index(drop=True)

    run_checks(dataset, calendar)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    out_path = PROCESSED_DIR / "dataset.parquet"
    dataset.to_parquet(out_path, index=False)
    print(f"\n{len(dataset)} filas -> {out_path}")


if __name__ == "__main__":
    main()
