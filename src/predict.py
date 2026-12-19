"""Genera las predicciones y métricas que consume el dashboard.

Entrena los modelos (ver train.py), evalúa en el tramo de test y vuelca a JSON:
comparativa de modelos, mejora acumulada en el tiempo, y una simulación simple
de cartera (largo equiponderado en las empresas con predicción positiva de la
GRU, rebalanceo diario) frente a comprar y mantener SPY.

Ver secciones "Dashboard" y "Reentrenamiento automático" del README.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

import build_dataset as bd
import evaluate as ev
import train as tr

OUTPUT_PATH = (
    Path(__file__).resolve().parent.parent / "dashboard" / "backend" / "data" / "dashboard_data.json"
)
RAW_PRICES_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "prices"

PORTFOLIO_INITIAL_VALUE = 100_000.0


def rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def model_metrics(name: str, estado: str, y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    accuracy, ci = ev.directional_accuracy(y_true, y_pred)
    return {
        "model": name,
        "estado": estado,
        "mejora": round(float(ev.mae_improvement(y_true, y_pred)), 5),
        "direccion": None if np.isnan(accuracy) else round(float(accuracy), 5),
        "direccion_ci": None if np.isnan(ci[0]) else [round(float(ci[0]), 5), round(float(ci[1]), 5)],
        "mae": round(float(np.mean(np.abs(y_true - y_pred))), 6),
        "rmse": round(rmse(y_true, y_pred), 6),
    }


def expanding_improvement(dates: pd.Series, y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    """Mejora de MAE acumulada (ventana expansiva) a lo largo del tramo de test."""
    frame = pd.DataFrame({"date": dates, "err": np.abs(y_true - y_pred), "err_naive": np.abs(y_true)})
    daily = frame.groupby("date")[["err", "err_naive"]].mean().sort_index()
    cum_err = daily["err"].expanding().mean()
    cum_naive = daily["err_naive"].expanding().mean()
    improvement = 1 - cum_err / cum_naive
    return {
        "dates": [d.strftime("%Y-%m-%d") for d in daily.index],
        "values": improvement.round(5).tolist(),
    }


def simulate_portfolio(test_rows: pd.DataFrame, spy_next_ret1: pd.Series) -> dict:
    """Largo equiponderado en empresas con predicción positiva, resto en liquidez.

    La predicción del día t usa el `ret_1` de ese mismo día como feature (información
    ya conocida tras el cierre), así que la posición no puede "ganar" ese mismo retorno:
    se ejecuta en la sesión siguiente y se mide con `realized_ret_1` (el `ret_1` real
    de t+1 por empresa, calculado sobre la serie completa antes de filtrar a test).
    """
    test_rows = test_rows.dropna(subset=["realized_ret_1"])
    dates = sorted(test_rows["date"].unique())
    portfolio_value = PORTFOLIO_INITIAL_VALUE
    spy_value = PORTFOLIO_INITIAL_VALUE
    peak = PORTFOLIO_INITIAL_VALUE
    max_drawdown = 0.0
    curve_dates, curve_portfolio, curve_spy = [], [], []
    prev_longs: set[str] = set()
    trades: list[dict] = []

    for date in dates:
        day = test_rows[test_rows["date"] == date]
        longs = day[day["pred"] > 0]
        port_ret = float(longs["realized_ret_1"].mean()) if len(longs) else 0.0
        spy_ret = float(spy_next_ret1.get(date, 0.0))

        portfolio_value *= 1 + port_ret
        spy_value *= 1 + spy_ret
        peak = max(peak, portfolio_value)
        max_drawdown = min(max_drawdown, portfolio_value / peak - 1)

        curve_dates.append(date.strftime("%Y-%m-%d"))
        curve_portfolio.append(round(portfolio_value, 2))
        curve_spy.append(round(spy_value, 2))

        current_longs = set(longs["ticker"])
        allocation = portfolio_value / max(len(current_longs), 1)
        for ticker in current_longs - prev_longs:
            price_row = longs.loc[longs["ticker"] == ticker, "close_raw"]
            price = float(price_row.iloc[0]) if len(price_row) and not pd.isna(price_row.iloc[0]) else None
            trades.append(
                {
                    "ticker": ticker,
                    "side": "compra",
                    "qty": int(allocation / price) if price else None,
                    "price": round(price, 2) if price else None,
                    "date": date.strftime("%Y-%m-%d"),
                }
            )
        for ticker in prev_longs - current_longs:
            trades.append({"ticker": ticker, "side": "venta", "qty": None, "price": None, "date": date.strftime("%Y-%m-%d")})
        prev_longs = current_longs

    return {
        "initial_value": PORTFOLIO_INITIAL_VALUE,
        "final_value": round(portfolio_value, 2),
        "return_pct": round(portfolio_value / PORTFOLIO_INITIAL_VALUE - 1, 5),
        "spy_return_pct": round(spy_value / PORTFOLIO_INITIAL_VALUE - 1, 5),
        "max_drawdown_pct": round(max_drawdown, 5),
        "curve": {"dates": curve_dates, "portfolio": curve_portfolio, "spy": curve_spy},
        "recent_trades": trades[-3:],
    }


def main() -> None:
    print("Cargando dataset y entrenando modelos (puede tardar unos minutos)...")
    df = tr.load_dataset()
    train_split, val_split, test_split = tr.make_splits(df)

    naive_metrics = model_metrics("Naive", "Base", test_split["y"].values, tr.predict_naive(test_split))

    best_alpha = tr.select_ridge_alpha(train_split, val_split)
    ridge_model, scaler = tr.fit_ridge(train_split, best_alpha)
    ridge_metrics = model_metrics(
        "Ridge", "Referencia", test_split["y"].values, tr.predict_ridge(ridge_model, scaler, test_split)
    )

    lgb_model = tr.fit_lightgbm(train_split, val_split)
    lgb_metrics = model_metrics(
        "LightGBM", "Referencia", test_split["y"].values, tr.predict_lightgbm(lgb_model, test_split)
    )

    print("Entrenando GRU...")
    df_full = pd.read_parquet(tr.DATA_PATH).sort_values(["ticker", "date"]).reset_index(drop=True)
    X_seq, X_static, y_seq, meta = tr.build_sequences(df_full)
    seq_train_mask, seq_val_mask, seq_test_mask = tr.split_sequences(meta)
    gru_model, gru_stats = tr.fit_gru(
        X_seq[seq_train_mask], X_static[seq_train_mask], y_seq[seq_train_mask],
        X_seq[seq_val_mask], X_static[seq_val_mask], y_seq[seq_val_mask],
    )
    gru_pred = tr.predict_gru(gru_model, gru_stats, X_seq[seq_test_mask], X_static[seq_test_mask])
    gru_meta = meta.loc[seq_test_mask].reset_index(drop=True)
    gru_y_true = y_seq[seq_test_mask]
    gru_metrics = model_metrics("GRU", "", gru_y_true, gru_pred)

    # El "Estado" se asigna según quién gana realmente esta ejecución, no se asume
    # que la GRU siempre es la mejor (ver README: se sustituye el modelo solo si gana).
    candidates = {"Ridge": ridge_metrics, "LightGBM": lgb_metrics, "GRU": gru_metrics}
    best_name = max(candidates, key=lambda name: candidates[name]["mejora"])
    for name, metrics in candidates.items():
        metrics["estado"] = "Actual" if name == best_name else "Referencia"

    results = [naive_metrics, ridge_metrics, lgb_metrics, gru_metrics]

    others = [r for r in results if r["model"] not in ("Naive", "GRU")]
    best_other = max(others, key=lambda r: r["mejora"])

    print("Calculando mejora acumulada y simulación de cartera...")
    cumulative = expanding_improvement(gru_meta["date"], gru_y_true, gru_pred)

    per_ticker_cumulative = {}
    for ticker in sorted(gru_meta["ticker"].unique()):
        mask = (gru_meta["ticker"] == ticker).values
        per_ticker_cumulative[ticker] = expanding_improvement(
            gru_meta.loc[mask, "date"], gru_y_true[mask], gru_pred[mask]
        )

    df_full["realized_ret_1"] = df_full.groupby("ticker")["ret_1"].shift(-1)
    test_rows = df_full.merge(gru_meta.assign(pred=gru_pred), on=["ticker", "date"], how="inner")

    bars_raw = pd.read_parquet(RAW_PRICES_DIR / "bars_raw.parquet")
    bars_raw["date"] = pd.to_datetime(bars_raw["date"])
    test_rows = test_rows.merge(
        bars_raw[["ticker", "date", "close"]].rename(columns={"close": "close_raw"}), on=["ticker", "date"], how="left"
    )

    bars_all = pd.read_parquet(RAW_PRICES_DIR / "bars_all.parquet")
    bars_all["date"] = pd.to_datetime(bars_all["date"])
    spy_close = bars_all.loc[bars_all["ticker"] == bd.MARKET_TICKER].sort_values("date").set_index("date")["close"]
    spy_ret1 = np.log(spy_close / spy_close.shift(1))
    spy_next_ret1 = spy_ret1.shift(-1)

    portfolio = simulate_portfolio(test_rows, spy_next_ret1)

    payload = {
        "test_period": {"start": cumulative["dates"][0], "end": cumulative["dates"][-1]},
        "universe": {"n_tickers": len(bd.TICKERS), "horizon_sessions": bd.TARGET_HORIZON},
        "kpis": {
            "mejora_vs_naive": {
                "value": gru_metrics["mejora"],
                "delta": round(gru_metrics["mejora"] - best_other["mejora"], 5),
                "delta_label": f"vs. {best_other['model']}",
            },
            "acierto_direccion": {
                "value": gru_metrics["direccion"],
                "ci": gru_metrics["direccion_ci"],
            },
            "retorno_cartera": {
                "value": portfolio["return_pct"],
                "delta_vs_spy": round(portfolio["return_pct"] - portfolio["spy_return_pct"], 5),
            },
            "caida_maxima": {"value": portfolio["max_drawdown_pct"]},
        },
        "model_comparison": results,
        "cumulative_improvement": {"all": cumulative, "by_ticker": per_ticker_cumulative},
        "portfolio": portfolio,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    print(f"Datos del dashboard escritos en {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
