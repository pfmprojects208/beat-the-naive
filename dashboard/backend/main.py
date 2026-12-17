"""API del dashboard: predicción frente a resultado, mejora acumulada frente al
naive, métricas en ventana móvil y versión del modelo activo.

Ver sección "Dashboard" del README. Ejecutar con:
    uvicorn dashboard.backend.main:app --reload
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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
