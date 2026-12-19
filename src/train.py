"""Entrena los modelos (naive, Ridge, LightGBM, GRU + red densa).

Ver secciones "Modelos" y "Evaluación" del README.
"""

import warnings
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
import torch
from pandas.tseries.offsets import BDay
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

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

# La GRU lee mercado+contexto en secuencia; una red densa pequeña lee los datos de empresa.
SEQ_COLUMNS = [
    "ret_1", "ret_5", "ret_20", "vol_20", "vol_rel", "range_hl",
    "ctx_mkt_ret_5", "ctx_sector_ret_5", "vix", "rate_10y", "term_spread",
]
STATIC_COLUMNS = ["revenue_growth_yoy", "net_margin", "roe", "liabilities_assets", "earnings_yield", "days_since_filing"]

GRU_WINDOW = 60
GRU_HIDDEN_SIZE = 32
GRU_STATIC_HIDDEN = 16
GRU_EPOCHS = 50
GRU_BATCH_SIZE = 512
GRU_LR = 1e-3
GRU_PATIENCE = 5

DEVICE = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
SEED = 0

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


def build_sequences(
    df: pd.DataFrame, window: int = GRU_WINDOW
) -> tuple[np.ndarray, np.ndarray, np.ndarray, pd.DataFrame]:
    """Construye, para cada empresa y día, una ventana de `window` sesiones de
    mercado/contexto (secuencia) más las features de empresa de ese día (estático).
    Se descartan las ventanas con algún día incompleto (NaN) dentro de la ventana.
    Usa el dataset sin filtrar NaN para que las `window` sesiones sean siempre
    calendario real contiguo (sin huecos introducidos por un dropna previo).
    """
    seq_list, static_list, y_list, meta = [], [], [], []
    for ticker, group in df.groupby("ticker"):
        group = group.sort_values("date").reset_index(drop=True)
        seq_vals = group[SEQ_COLUMNS].to_numpy(dtype=np.float64)
        static_vals = group[STATIC_COLUMNS].to_numpy(dtype=np.float64)
        y_vals = group["y"].to_numpy(dtype=np.float64)
        dates = group["date"].to_numpy()

        row_has_nan = np.isnan(seq_vals).any(axis=1)
        invalid_in_window = pd.Series(row_has_nan.astype(int)).rolling(window).sum().to_numpy()

        for i in range(window - 1, len(group)):
            if invalid_in_window[i] > 0:
                continue
            if np.isnan(static_vals[i]).any() or np.isnan(y_vals[i]):
                continue
            seq_list.append(seq_vals[i - window + 1 : i + 1])
            static_list.append(static_vals[i])
            y_list.append(y_vals[i])
            meta.append((ticker, dates[i]))

    X_seq = np.stack(seq_list).astype(np.float32)
    X_static = np.stack(static_list).astype(np.float32)
    y = np.array(y_list, dtype=np.float32)
    meta_df = pd.DataFrame(meta, columns=["ticker", "date"])
    return X_seq, X_static, y, meta_df


def split_sequences(meta: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    train_end = pd.Timestamp(TRAIN_END) - BDay(GAP_SESSIONS)
    val_start = pd.Timestamp(VAL_START)
    val_end = pd.Timestamp(VAL_END) - BDay(GAP_SESSIONS)
    test_start = pd.Timestamp(TEST_START)

    dates = meta["date"]
    train_mask = (dates <= train_end).to_numpy()
    val_mask = ((dates >= val_start) & (dates <= val_end)).to_numpy()
    test_mask = (dates >= test_start).to_numpy()
    return train_mask, val_mask, test_mask


class GRUModel(nn.Module):
    def __init__(self, n_seq_features: int, n_static_features: int):
        super().__init__()
        self.gru = nn.GRU(n_seq_features, GRU_HIDDEN_SIZE, batch_first=True)
        self.static_net = nn.Sequential(nn.Linear(n_static_features, GRU_STATIC_HIDDEN), nn.ReLU())
        self.head = nn.Linear(GRU_HIDDEN_SIZE + GRU_STATIC_HIDDEN, 1)

    def forward(self, seq: torch.Tensor, static: torch.Tensor) -> torch.Tensor:
        _, h_n = self.gru(seq)
        seq_out = h_n[-1]
        static_out = self.static_net(static)
        return self.head(torch.cat([seq_out, static_out], dim=1)).squeeze(-1)


def fit_gru(
    X_seq_train: np.ndarray, X_static_train: np.ndarray, y_train: np.ndarray,
    X_seq_val: np.ndarray, X_static_val: np.ndarray, y_val: np.ndarray,
) -> tuple[GRUModel, tuple]:
    torch.manual_seed(SEED)

    # Normalización con estadísticas calculadas solo en entrenamiento (ver README).
    seq_mean = X_seq_train.mean(axis=(0, 1), keepdims=True)
    seq_std = X_seq_train.std(axis=(0, 1), keepdims=True) + 1e-8
    static_mean = X_static_train.mean(axis=0, keepdims=True)
    static_std = X_static_train.std(axis=0, keepdims=True) + 1e-8
    stats = (seq_mean, seq_std, static_mean, static_std)

    def normalize(X_seq, X_static):
        return (X_seq - seq_mean) / seq_std, (X_static - static_mean) / static_std

    X_seq_train_n, X_static_train_n = normalize(X_seq_train, X_static_train)
    X_seq_val_n, X_static_val_n = normalize(X_seq_val, X_static_val)

    model = GRUModel(X_seq_train.shape[-1], X_static_train.shape[-1]).to(DEVICE)
    optimizer = torch.optim.Adam(model.parameters(), lr=GRU_LR)
    loss_fn = nn.L1Loss()

    train_loader = DataLoader(
        TensorDataset(
            torch.from_numpy(X_seq_train_n.astype(np.float32)),
            torch.from_numpy(X_static_train_n.astype(np.float32)),
            torch.from_numpy(y_train),
        ),
        batch_size=GRU_BATCH_SIZE,
        shuffle=True,
    )

    X_seq_val_t = torch.from_numpy(X_seq_val_n.astype(np.float32)).to(DEVICE)
    X_static_val_t = torch.from_numpy(X_static_val_n.astype(np.float32)).to(DEVICE)
    y_val_t = torch.from_numpy(y_val).to(DEVICE)

    best_val_loss, best_state, patience_left = np.inf, None, GRU_PATIENCE
    for epoch in range(GRU_EPOCHS):
        model.train()
        for seq_b, static_b, y_b in train_loader:
            seq_b, static_b, y_b = seq_b.to(DEVICE), static_b.to(DEVICE), y_b.to(DEVICE)
            optimizer.zero_grad()
            loss = loss_fn(model(seq_b, static_b), y_b)
            loss.backward()
            optimizer.step()

        model.eval()
        with torch.no_grad():
            val_loss = loss_fn(model(X_seq_val_t, X_static_val_t), y_val_t).item()
        print(f"  época {epoch + 1:>3}: val MAE = {val_loss:.5f}")

        if val_loss < best_val_loss:
            best_val_loss = val_loss
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
            patience_left = GRU_PATIENCE
        else:
            patience_left -= 1
            if patience_left == 0:
                print(f"  parada temprana en la época {epoch + 1}")
                break

    model.load_state_dict(best_state)
    return model, stats


def predict_gru(model: GRUModel, stats: tuple, X_seq: np.ndarray, X_static: np.ndarray) -> np.ndarray:
    seq_mean, seq_std, static_mean, static_std = stats
    X_seq_n = ((X_seq - seq_mean) / seq_std).astype(np.float32)
    X_static_n = ((X_static - static_mean) / static_std).astype(np.float32)

    model.eval()
    with torch.no_grad():
        preds = model(torch.from_numpy(X_seq_n).to(DEVICE), torch.from_numpy(X_static_n).to(DEVICE))
    return preds.cpu().numpy()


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

    print("\nConstruyendo ventanas de 60 días para la GRU...")
    df_full = pd.read_parquet(DATA_PATH).sort_values(["ticker", "date"]).reset_index(drop=True)
    X_seq, X_static, y_seq, meta = build_sequences(df_full)
    train_mask, val_mask, test_mask = split_sequences(meta)
    print(f"ventanas: train={train_mask.sum()}  val={val_mask.sum()}  test={test_mask.sum()}")

    print("Entrenando GRU...")
    gru_model, gru_stats = fit_gru(
        X_seq[train_mask], X_static[train_mask], y_seq[train_mask],
        X_seq[val_mask], X_static[val_mask], y_seq[val_mask],
    )

    for split_name, mask in [("train", train_mask), ("val", val_mask), ("test", test_mask)]:
        preds = predict_gru(gru_model, gru_stats, X_seq[mask], X_static[mask])
        results[("gru", split_name)] = ev.evaluate_predictions(meta.loc[mask, "date"], y_seq[mask], preds)

    print_results(results)


if __name__ == "__main__":
    main()
