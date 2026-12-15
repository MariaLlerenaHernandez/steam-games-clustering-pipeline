"""Entrenamiento independiente del modelo de clustering (K-Means).

Lee SOLO del datamart (mart_games), prueba varias k, elige la configuración,
interpreta los perfiles de cada grupo y guarda:
    models/kmeans_pipeline.joblib  -> escalador + K-Means (transformaciones incluidas)
    models/model_meta.json         -> k, métricas, perfiles y nombres de los grupos
    tabla game_clusters            -> grupo asignado a cada juego (para el dashboard)
No se ejecuta en cada consulta: el backend solo carga el archivo guardado.

Uso:  python -m model.train [--k 4]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import davies_bouldin_score, silhouette_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

SEED = 42
PROFILE_COLS = ["price_usd", "discount_pct", "review_pct", "review_count", "age_years", "n_platforms"]


def auto_name(p: pd.Series, g: pd.Series) -> str:
    """Nombre legible a partir del perfil del grupo comparado con la mediana global."""
    parts = []
    if p["price_usd"] == 0:
        parts.append("Gratuitos")
    elif p["price_usd"] >= 1.5 * g["price_usd"]:
        parts.append("Precio alto")
    elif p["price_usd"] <= 0.6 * g["price_usd"]:
        parts.append("Precio bajo")
    else:
        parts.append("Precio medio")
    if p["review_count"] >= 3 * g["review_count"]:
        parts.append("muy populares")
    elif p["review_count"] <= 0.4 * g["review_count"]:
        parts.append("de nicho")
    if p["review_pct"] >= g["review_pct"] + 5:
        parts.append("muy bien valorados")
    elif p["review_pct"] <= g["review_pct"] - 10:
        parts.append("valoración mixta")
    if p["discount_pct"] >= 25:
        parts.append("en oferta")
    if p["age_years"] <= 0.5 * g["age_years"]:
        parts.append("recientes")
    elif p["age_years"] >= 1.6 * g["age_years"]:
        parts.append("catálogo antiguo")
    return ", ".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=None, help="forzar k; por defecto se elige por silhouette")
    args = ap.parse_args()

    con = sqlite3.connect(config.DB_PATH)
    df = pd.read_sql("SELECT * FROM mart_games WHERE model_ready = 1", con)
    X = df[config.FEATURES].to_numpy(dtype=float)
    print(f"[train] {len(df)} juegos del datamart con variables completas")

    # ---- Búsqueda de k ------------------------------------------------------
    Xs = StandardScaler().fit_transform(X)
    search = []
    for k in range(2, 9):
        km = KMeans(n_clusters=k, n_init=20, random_state=SEED).fit(Xs)
        search.append({"k": k, "inertia": float(km.inertia_),
                       "silhouette": float(silhouette_score(Xs, km.labels_, sample_size=min(3000, len(Xs)), random_state=SEED)),
                       "davies_bouldin": float(davies_bouldin_score(Xs, km.labels_))})
        print(f"  k={k}  silhouette={search[-1]['silhouette']:.3f}  DB={search[-1]['davies_bouldin']:.3f}")
    # k=2 suele separar solo gratis/pago: se elige entre 3 y 6 para que los grupos sirvan a decisiones
    cand = [s for s in search if 3 <= s["k"] <= 6]
    k = args.k or max(cand, key=lambda s: s["silhouette"] - 0.05 * s["davies_bouldin"])["k"]

    pipe = Pipeline([("scaler", StandardScaler()),
                     ("kmeans", KMeans(n_clusters=k, n_init=50, random_state=SEED))])
    labels = pipe.fit_predict(X)
    Xt = pipe.named_steps["scaler"].transform(X)
    sil = float(silhouette_score(Xt, labels))
    dbi = float(davies_bouldin_score(Xt, labels))

    # ---- Estabilidad: semillas distintas deben dar grupos parecidos -------
    from sklearn.metrics import adjusted_rand_score
    ari = [adjusted_rand_score(labels, KMeans(n_clusters=k, n_init=10, random_state=s).fit_predict(Xt))
           for s in (1, 7, 99)]

    # ---- Perfiles e interpretación ---------------------------------------
    df["cluster"] = labels
    g = df[PROFILE_COLS].median()
    prof = df.groupby("cluster")[PROFILE_COLS].median()
    prof["n"] = df.groupby("cluster").size()
    prof["share_pct"] = (100 * prof["n"] / len(df)).round(1)
    prof["pct_free"] = (100 * df.groupby("cluster")["is_free"].mean()).round(1)
    prof["pct_on_sale"] = (100 * df.groupby("cluster")["on_sale"].mean()).round(1)
    names_file = config.MODELS_DIR / "cluster_names.json"   # nombres revisados por el equipo (opcional)
    overrides = json.loads(names_file.read_text()) if names_file.exists() else {}
    clusters = []
    for c, p in prof.iterrows():
        examples = (df[df["cluster"] == c].sort_values("review_count", ascending=False)["title"].head(5).tolist())
        clusters.append({"cluster": int(c), "name": overrides.get(str(c), {}).get("name", auto_name(p, g)),
                         "decision": overrides.get(str(c), {}).get("decision", ""),
                         "n": int(p["n"]), "share_pct": float(p["share_pct"]),
                         "median": {col: float(p[col]) for col in PROFILE_COLS},
                         "pct_free": float(p["pct_free"]), "pct_on_sale": float(p["pct_on_sale"]),
                         "examples": examples})

    meta = {
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "algorithm": "StandardScaler + KMeans (scikit-learn)", "random_state": SEED,
        "features": config.FEATURES, "n_train": int(len(df)), "k": int(k),
        "silhouette": sil, "davies_bouldin": dbi, "stability_ari": [float(a) for a in ari],
        "k_search": search, "global_median": {c: float(g[c]) for c in PROFILE_COLS},
        "clusters": clusters,
        "data_snapshot": pd.read_sql("SELECT MAX(captured_at) m FROM mart_games", con)["m"][0],
    }
    joblib.dump(pipe, config.MODELS_DIR / "kmeans_pipeline.joblib")
    (config.MODELS_DIR / "model_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    df[["appid", "cluster"]].to_sql("game_clusters", con, if_exists="replace", index=False)
    con.close()

    print(f"[train] k={k}  silhouette={sil:.3f}  Davies-Bouldin={dbi:.3f}  ARI estabilidad={np.round(ari, 3)}")
    for c in clusters:
        print(f"  grupo {c['cluster']}: {c['n']:5d} ({c['share_pct']}%)  {c['name']}")
    print("[train] modelo guardado en models/kmeans_pipeline.joblib")


if __name__ == "__main__":
    main()
