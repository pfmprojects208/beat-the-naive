"""Evalúa un modelo entrenado frente al naive.

Calcula mejora frente al naive, Information Coefficient y acierto de
dirección. Ver sección "Evaluación" del README.
"""

import numpy as np
import pandas as pd
from scipy import stats

OVERLAP_SESSIONS = 5  # el objetivo mira 5 sesiones adelante: hay solapamiento entre filas


def mae_improvement(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """1 - MAE_modelo / MAE_naive, con el naive prediciendo siempre 0."""
    mae_model = np.mean(np.abs(y_true - y_pred))
    mae_naive = np.mean(np.abs(y_true))
    return 1 - mae_model / mae_naive


def information_coefficient(dates: pd.Series, y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Correlación de Spearman diaria entre predicción y resultado, promediada en el tiempo."""
    df = pd.DataFrame({"date": dates, "y_true": y_true, "y_pred": y_pred})

    def _daily_ic(group: pd.DataFrame) -> float:
        if len(group) < 2:
            return np.nan
        return stats.spearmanr(group["y_pred"], group["y_true"]).correlation

    daily_ic = df.groupby("date")[["y_true", "y_pred"]].apply(_daily_ic)
    return daily_ic.mean()


def _newey_west_variance(x: np.ndarray, lag: int) -> float:
    """Varianza de la media de `x` ajustada por autocorrelación hasta `lag` retardos."""
    x = x - x.mean()
    n = len(x)
    var = np.sum(x * x) / n
    for k in range(1, lag + 1):
        weight = 1 - k / (lag + 1)
        gamma_k = np.sum(x[:-k] * x[k:]) / n
        var += 2 * weight * gamma_k
    return var


def directional_accuracy(y_true: np.ndarray, y_pred: np.ndarray) -> tuple[float, tuple[float, float]]:
    """Acierto de dirección, con intervalo de confianza al 95% que tiene en cuenta el
    solapamiento de los objetivos a 5 días (ajuste tipo Newey-West)."""
    if np.all(y_pred == 0):
        # Un modelo que nunca predice una dirección (p. ej. el naive) no se puede evaluar así.
        return np.nan, (np.nan, np.nan)

    correct = (np.sign(y_true) == np.sign(y_pred)).astype(float)
    n = len(correct)
    accuracy = correct.mean()

    var = _newey_west_variance(correct, lag=OVERLAP_SESSIONS - 1) / n
    half_width = 1.96 * np.sqrt(max(var, 0))
    return accuracy, (accuracy - half_width, accuracy + half_width)


def evaluate_predictions(dates: pd.Series, y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    accuracy, accuracy_ci = directional_accuracy(np.asarray(y_true), np.asarray(y_pred))
    return {
        "n": len(y_true),
        "mae_improvement": mae_improvement(np.asarray(y_true), np.asarray(y_pred)),
        "information_coefficient": information_coefficient(dates, y_true, y_pred),
        "directional_accuracy": accuracy,
        "directional_accuracy_ci": accuracy_ci,
    }


def main() -> None:
    raise NotImplementedError


if __name__ == "__main__":
    main()
