# Steam BI — Del scraping dinámico a una aplicación con modelo (Grupo 08)

Segmentación del mercado de videojuegos de Steam con **K-Means**.
Flujo: página dinámica (scroll infinito) → worker Playwright → datos originales → limpieza y validación → datamart SQLite → dashboard Streamlit · entrenamiento → modelo guardado → backend FastAPI → aplicación web.

## Requisitos
- Python 3.10 o superior
- Internet (para el scraping)

## Opción rápida: todo con un comando
- **Windows:** doble clic en `EJECUTAR_TODO.bat`
- **Linux/Mac:** `bash scripts/run_pipeline.sh`

Esto instala las dependencias, ejecuta el worker **dos veces** (con 2 minutos entre corridas), construye el datamart, entrena el modelo, genera las evidencias en `evidence/` y crea **`Informe_Tecnico_Grupo08.pdf`** con los resultados reales.
Tarda unos 15–20 minutos.

Antes de generar el informe final, ponga sus nombres y enlaces (Windows):
```
set TEAM=Grupo 08 — Nombre 1, Nombre 2, Nombre 3
set REPO_URL=https://github.com/usuario/steam-bi
set VIDEO_URL=https://youtu.be/xxxx
python report\make_report.py
```
(En Linux/Mac use `export` en lugar de `set`.)

## Paso a paso (lo mismo, por separado)
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium

python -m scraper.worker            # 1. scraping dinámico (ejecutar 2 veces)
python -m etl.build_datamart        # 2. limpieza, validación y datamart
streamlit run dashboard/app.py      # 3. dashboard  -> http://localhost:8501
python -m model.train               # 4. entrenamiento independiente (K-Means)
uvicorn backend.main:app --port 8000   # 5. backend + aplicación -> http://localhost:8000
python scripts/check_no_duplicates.py      # evidencia: actualización sin duplicados
python scripts/test_backend_loads_model.py # evidencia: el backend carga el modelo
python report/make_report.py               # informe PDF
```
Para ver el navegador mientras hace scraping (útil para el video): `HEADFUL=1 python -m scraper.worker` (Windows: `set HEADFUL=1` y luego el comando).

## Estructura
| Carpeta | Contenido |
|---|---|
| `scraper/worker.py` | Worker Playwright: se desplaza por la búsqueda de Steam, extrae filas cargadas por JavaScript y registra cada corrida |
| `etl/build_datamart.py` | Reglas de limpieza y validación, deduplicación y tablas `dim_game`, `fact_game_snapshot`, `mart_games`, `dq_report` |
| `dashboard/app.py` | Dashboard conectado al datamart (indicadores, tendencias, calidad y estado de actualización) |
| `model/train.py` | Selección de k (silhouette, Davies-Bouldin, inercia), estabilidad, perfiles y guardado del modelo |
| `backend/main.py` | API FastAPI: `/health`, `/clusters`, `POST /assign-cluster` |
| `app/index.html` | Aplicación web que consume el backend |
| `models/` | `kmeans_pipeline.joblib` (escalador + K-Means) y `model_meta.json` |
| `data/` | `steam.db` (staging + datamart) y `raw/*.jsonl` (datos originales por corrida) |
| `evidence/` | Calidad de datos, control de duplicados y prueba del backend |

## Fuente y reglas de scraping
- Fuente: `https://store.steampowered.com/search/?category1=998` (pública, sin inicio de sesión). Solo carga 50 juegos; el resto llega por scroll infinito (`/search/results/?infinite=1`).
- robots.txt de Steam no restringe `/search/`. Pausa de 1,5 s entre desplazamientos. Sin evasión de CAPTCHA ni protecciones. Sin datos personales.
- Cada registro guarda la URL de origen y la fecha y hora de captura.

## Nombres de los grupos (opcional)
`model/train.py` nombra los grupos automáticamente. Para cambiar un nombre o su decisión, cree `models/cluster_names.json`:
```json
{"0": {"name": "Joyas de nicho", "decision": "Priorizar en destacados y promociones"}}
```
y vuelva a ejecutar `python -m model.train` y `python report/make_report.py`.

---

## Guion del video (5–8 min, mostrar el sistema funcionando)
| Tiempo | Qué mostrar | Qué decir |
|---|---|---|
| 0:00–0:40 | Portada del informe | Grupo, pregunta de negocio y por qué clustering (no hay etiqueta de segmento) |
| 0:40–1:40 | Steam en el navegador: bajar y ver que aparecen más juegos; F12 → Red → peticiones `infinite=1` | La fuente es dinámica: solo 50 filas al cargar, el resto por JavaScript |
| 1:40–2:50 | Terminal: `HEADFUL=1 python -m scraper.worker` (se ve el navegador bajando) y luego `python scripts/check_no_duplicates.py` | Segunda corrida: actualiza sin duplicar; juegos vistos 2 veces, 0 duplicados |
| 2:50–3:40 | `python -m etl.build_datamart` y abrir `data/steam.db` (DB Browser for SQLite) en `mart_games` y `dq_report` | Limpieza, reglas de validación, registros válidos (≥1.000) y trazabilidad |
| 3:40–4:40 | `streamlit run dashboard/app.py`: KPIs, fecha de actualización, filtros, pestañas | Qué dicen los datos del mercado |
| 4:40–5:50 | `python -m model.train` (salida de k, silhouette y Davies-Bouldin) y la pestaña Segmentos | Cómo se eligió k, qué significa cada grupo y qué decisión apoya |
| 5:50–6:40 | Carpeta `models/` y `uvicorn backend.main:app`; `http://localhost:8000/docs` | El backend carga el `.joblib` guardado |
| 6:40–7:30 | `http://localhost:8000`: ingresar un juego y ver su segmento | La aplicación consume el modelo |
| 7:30–8:00 | Sección de limitaciones | Una limitación: los grupos describen los juegos más relevantes de Steam, no todo el catálogo, y el descuento depende del día |

Suba el video a YouTube como **No listado** o **Público** y pruebe el enlace en una ventana de incógnito.
