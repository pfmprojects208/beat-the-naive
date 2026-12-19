"""API del dashboard: predicción frente a resultado, mejora acumulada frente al
naive, métricas en ventana móvil y versión del modelo activo.

Ver sección "Dashboard" del README. Ejecutar con:
    uvicorn dashboard.backend.main:app --reload
"""

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

DASHBOARD_DATA_PATH = Path(__file__).resolve().parent / "data" / "dashboard_data.json"

app = FastAPI(title="Beat the naive")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/dashboard")
def dashboard() -> dict:
    """Datos reales generados por src/predict.py: comparativa de modelos, mejora
    acumulada frente al naive y simulación de cartera."""
    if not DASHBOARD_DATA_PATH.exists():
        raise HTTPException(
            status_code=503,
            detail="Todavía no se ha generado dashboard_data.json. Ejecuta: python3 src/predict.py",
        )
    return json.loads(DASHBOARD_DATA_PATH.read_text())
