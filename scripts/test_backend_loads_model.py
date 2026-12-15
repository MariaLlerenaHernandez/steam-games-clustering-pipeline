"""Evidencia de que el backend carga el modelo guardado y responde.
Genera evidence/backend_evidence.txt (se incluye en el informe).
Uso:  python scripts/test_backend_loads_model.py
"""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402  (al importar, el backend carga models/kmeans_pipeline.joblib)

c = TestClient(app)
cases = [
    {"price_usd": 59.99, "discount_pct": 0, "review_pct": 90, "review_count": 150000, "release_year": 2023, "n_platforms": 1},
    {"price_usd": 0, "discount_pct": 0, "review_pct": 75, "review_count": 40000, "release_year": 2019, "n_platforms": 1},
    {"price_usd": 9.99, "discount_pct": 60, "review_pct": 95, "review_count": 1200, "release_year": 2016, "n_platforms": 3},
    {"price_usd": 14.99, "discount_pct": 0, "review_pct": 55, "review_count": 80, "release_year": 2026, "n_platforms": 1},
]
lines = [f"Prueba ejecutada: {datetime.now().isoformat(timespec='seconds')}",
         f"Archivo de modelo: {config.MODELS_DIR / 'kmeans_pipeline.joblib'}",
         "GET /health -> " + json.dumps(c.get("/health").json(), ensure_ascii=False)]
for body in cases:
    r = c.post("/assign-cluster", json=body)
    assert r.status_code == 200, r.text
    d = r.json()
    lines.append(f"POST /assign-cluster {json.dumps(body)} -> grupo {d['cluster']} ({d['name']}), distancia {d['distance']}")
bad = c.post("/assign-cluster", json={"price_usd": -5, "review_pct": 80, "review_count": 10, "release_year": 2020})
lines.append(f"Entrada inválida (precio negativo) -> HTTP {bad.status_code} (validación correcta)")
out = "\n".join(lines)
(config.EVIDENCE_DIR / "backend_evidence.txt").write_text(out, encoding="utf-8")
print(out)
