#!/usr/bin/env bash
# Flujo completo en Linux/Mac: instala, scraping 2 veces, datamart, modelo, evidencias e informe PDF.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
python -m scraper.worker
echo "Esperando 2 minutos antes de la segunda corrida..."; sleep 120
python -m scraper.worker
python -m etl.build_datamart
python -m model.train
python scripts/check_no_duplicates.py
python scripts/test_backend_loads_model.py
python report/make_report.py
echo "LISTO -> Informe_Tecnico_Grupo08.pdf"
echo "Dashboard:  streamlit run dashboard/app.py"
echo "Aplicacion: uvicorn backend.main:app --port 8000  (http://localhost:8000)"
