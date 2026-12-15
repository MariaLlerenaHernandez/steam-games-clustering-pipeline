@echo off
REM Flujo completo en Windows: instala, hace scraping 2 veces, datamart, modelo, evidencias e informe PDF.
cd /d %~dp0
if not exist .venv python -m venv .venv
call .venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
echo === Corrida 1 del worker ===
python -m scraper.worker || goto :error
echo Esperando 2 minutos antes de la segunda corrida...
timeout /t 120
echo === Corrida 2 del worker (actualiza sin duplicar) ===
python -m scraper.worker || goto :error
python -m etl.build_datamart || goto :error
python -m model.train || goto :error
python scripts\check_no_duplicates.py
python scripts\test_backend_loads_model.py || goto :error
python report\make_report.py || goto :error
echo.
echo LISTO. Informe: Informe_Tecnico_Grupo08.pdf
echo Dashboard:  streamlit run dashboard\app.py
echo Aplicacion: uvicorn backend.main:app --port 8000   (abrir http://localhost:8000)
pause
exit /b 0
:error
echo Ocurrio un error. Revise el mensaje de arriba.
pause
exit /b 1
