"""Backend FastAPI: carga el modelo guardado y asigna un grupo a un juego.

Endpoints
  GET  /health            estado y metadatos del modelo cargado
  GET  /clusters          perfiles de los grupos
  POST /assign-cluster    {precio, descuento, % positivas, n.º reseñas, año, plataformas} -> grupo
  GET  /                  aplicación web (app/index.html)

Uso:  uvicorn backend.main:app --port 8000
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import joblib
import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

MODEL_PATH = config.MODELS_DIR / "kmeans_pipeline.joblib"
META_PATH = config.MODELS_DIR / "model_meta.json"
if not MODEL_PATH.exists():
    raise RuntimeError("No existe el modelo. Ejecute primero: python -m model.train")
PIPE = joblib.load(MODEL_PATH)          # se carga UNA vez al iniciar
META = json.loads(META_PATH.read_text())
CLUSTERS = {c["cluster"]: c for c in META["clusters"]}

app = FastAPI(title="Steam BI - asignación de segmento", version="1.0")


class Game(BaseModel):
    price_usd: float = Field(..., ge=0, le=1000, examples=[19.99])
    discount_pct: float = Field(0, ge=0, le=100, examples=[0])
    review_pct: float = Field(..., ge=0, le=100, examples=[88])
    review_count: int = Field(..., ge=0, examples=[2500])
    release_year: int = Field(..., ge=1990, le=date.today().year, examples=[2022])
    n_platforms: int = Field(1, ge=1, le=3, examples=[1])


def to_features(g: Game) -> np.ndarray:
    age = max(0.0, date.today().year + date.today().timetuple().tm_yday / 365.25 - (g.release_year + 0.5))
    row = {"log_price": np.log1p(g.price_usd), "discount_pct": g.discount_pct, "review_pct": g.review_pct,
           "log_reviews": np.log1p(g.review_count), "age_years": age, "n_platforms": g.n_platforms}
    return np.array([[row[f] for f in META["features"]]])


@app.get("/health")
def health():
    return {"status": "ok", "model": META["algorithm"], "k": META["k"], "trained_at": META["trained_at"],
            "n_train": META["n_train"], "silhouette": round(META["silhouette"], 3)}


@app.get("/clusters")
def clusters():
    return META["clusters"]


@app.post("/assign-cluster")
def assign(g: Game):
    try:
        X = to_features(g)
        c = int(PIPE.predict(X)[0])
        dist = PIPE.named_steps["kmeans"].transform(PIPE.named_steps["scaler"].transform(X))[0]
    except Exception as e:  # pragma: no cover
        raise HTTPException(400, str(e))
    info = CLUSTERS[c]
    order = np.argsort(dist)
    return {"cluster": c, "name": info["name"], "decision": info.get("decision", ""),
            "profile_median": info["median"], "examples": info["examples"],
            "distance": round(float(dist[c]), 3),
            "second_closest": {"cluster": int(order[1]), "name": CLUSTERS[int(order[1])]["name"],
                               "distance": round(float(dist[order[1]]), 3)}}


@app.get("/")
def index():
    return FileResponse(config.ROOT / "app" / "index.html")
