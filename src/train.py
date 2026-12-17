"""Entrena los modelos (naive, Ridge, LightGBM, GRU + red densa).

Ver secciones "Modelos" y "Evaluación" del README.
"""

import warnings
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from pandas.tseries.offsets import BDay
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

import evaluate as ev

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "processed" / "dataset.parquet"

FEATURE_COLUMNS = [
    "ret_1", "ret_5", "ret_20", "vol_20", "vol_rel", "range_hl",
    "revenue_growth_yoy", "net_margin", "roe", "liabilities_assets", "earnings_yield",
    "ctx_mkt_ret_5", "ctx_sector_ret_5", "vix", "rate_10y", "term_spread",
    "days_since_filing",
]

TRAIN_END = "2022-12-31"
VAL_START = "2023-01-01"
VAL_END = "2024-12-31"
TEST_START = "2025-01-01"

# Sesiones de separación entre particiones para que los objetivos (a 5 días) no se solapen.
GAP_SESSIONS = 5

RIDGE_ALPHAS = [0.1, 1.0, 10.0, 100.0, 1000.0]

LGB_PARAMS = {
    "objective": "regression_l1",
    "num_leaves": 15,
    "learning_rate": 0.02,
    "min_data_in_leaf": 200,
    "feature_fraction": 0.8,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "verbose": -1,
}
LGB_NUM_ROUNDS = 2000
LGB_EARLY_STOPPING_ROUNDS = 100

# Falso positivo conocido de BLAS/Accelerate en macOS con ciertas formas de matriz;
# las predicciones de Ridge no contienen NaN/Inf (comprobado), así que se silencia.
warnings.filterwarnings("ignore", message="(divide by zero|overflow|invalid value).*matmul")
# El naive predice siempre 0: la correlación con una serie constante no está definida.
warnings.filterwarnings("ignore", message="An input array is constant")


def load_dataset() -> pd.DataFrame:
    df = pd.read_parquet(DATA_PATH)
    df = df.dropna(subset=FEATURE_COLUMNS + ["y"])
    return df.sort_values(["ticker", "date"]).reset_index(drop=True)


def make_splits(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    train_end = pd.Timestamp(TRAIN_END) - BDay(GAP_SESSIONS)
    val_start = pd.Timestamp(VAL_START)
    val_end = pd.Timestamp(VAL_END) - BDay(GAP_SESSIONS)
    test_start = pd.Timestamp(TEST_START)

    train = df[df["date"] <= train_end]
    val = df[(df["date"] >= val_start) & (df["date"] <= val_end)]
    test = df[df["date"] >= test_start]
    return train, val, test


def predict_naive(df: pd.DataFrame) -> np.ndarray:
    return np.zeros(len(df))


def fit_ridge(train: pd.DataFrame, alpha: float) -> tuple[Ridge, StandardScaler]:
    scaler = StandardScaler().fit(train[FEATURE_COLUMNS])
    model = Ridge(alpha=alpha)
    model.fit(scaler.transform(train[FEATURE_COLUMNS]), train["y"])
    return model, scaler


def predict_ridge(model: Ridge, scaler: StandardScaler, df: pd.DataFrame) -> np.ndarray:
    return model.predict(scaler.transform(df[FEATURE_COLUMNS]))


def select_ridge_alpha(train: pd.DataFrame, val: pd.DataFrame) -> float:
    best_alpha, best_score = RIDGE_ALPHAS[0], -np.inf
    for alpha in RIDGE_ALPHAS:
        model, scaler = fit_ridge(train, alpha)
        preds = predict_ridge(model, scaler, val)
        score = ev.mae_improvement(val["y"].values, preds)
        if score > best_score:
            best_alpha, best_score = alpha, score
    return best_alpha


def fit_lightgbm(train: pd.DataFrame, val: pd.DataFrame) -> lgb.Booster:
    train_set = lgb.Dataset(train[FEATURE_COLUMNS], label=train["y"])
    val_set = lgb.Dataset(val[FEATURE_COLUMNS], label=val["y"], reference=train_set)
    return lgb.train(
        LGB_PARAMS,
        train_set,
        num_boost_round=LGB_NUM_ROUNDS,
        valid_sets=[val_set],
        callbacks=[lgb.early_stopping(LGB_EARLY_STOPPING_ROUNDS, verbose=False)],
    )


def predict_lightgbm(model: lgb.Booster, df: pd.DataFrame) -> np.ndarray:
    return model.predict(df[FEATURE_COLUMNS], num_iteration=model.best_iteration)


def print_results(results: dict) -> None:
    print(f"\n{'modelo':<10}{'partición':<12}{'n':>8}{'mejora vs naive':>18}{'IC':>10}{'dirección':>12}{'IC 95%':>22}")
    for (model_name, split_name), metrics in results.items():
        ci_low, ci_high = metrics["directional_accuracy_ci"]
        print(
            f"{model_name:<10}{split_name:<12}{metrics['n']:>8}"
            f"{metrics['mae_improvement']:>18.3%}{metrics['information_coefficient']:>10.3f}"
            f"{metrics['directional_accuracy']:>12.3%}"
            f"   [{ci_low:.3%}, {ci_high:.3%}]"
        )


def main() -> None:
    df = load_dataset()
    train, val, test = make_splits(df)
    print(f"train={len(train)}  val={len(val)}  test={len(test)}")

    results = {}

    for split_name, split in [("train", train), ("val", val), ("test", test)]:
        preds = predict_naive(split)
        results[("naive", split_name)] = ev.evaluate_predictions(split["date"], split["y"].values, preds)

    best_alpha = select_ridge_alpha(train, val)
    print(f"Ridge: mejor alpha en validación = {best_alpha}")
    model, scaler = fit_ridge(train, best_alpha)

    for split_name, split in [("train", train), ("val", val), ("test", test)]:
        preds = predict_ridge(model, scaler, split)
        results[("ridge", split_name)] = ev.evaluate_predictions(split["date"], split["y"].values, preds)

    print("Entrenando LightGBM...")
    lgb_model = fit_lightgbm(train, val)
    print(f"LightGBM: mejor iteración = {lgb_model.best_iteration}")

    for split_name, split in [("train", train), ("val", val), ("test", test)]:
        preds = predict_lightgbm(lgb_model, split)
        results[("lightgbm", split_name)] = ev.evaluate_predictions(split["date"], split["y"].values, preds)

    print_results(results)


if __name__ == "__main__":
    main()
