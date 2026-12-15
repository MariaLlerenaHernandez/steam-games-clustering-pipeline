"""Configuración central del proyecto Steam BI (Grupo 08)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"          # capturas originales (JSONL, una por ejecución)
DB_PATH = DATA_DIR / "steam.db"     # SQLite: staging (raw) + datamart
MODELS_DIR = ROOT / "models"
EVIDENCE_DIR = ROOT / "evidence"

SOURCE_NAME = "Steam Store - búsqueda con scroll infinito"
SEARCH_URL = (
    "https://store.steampowered.com/search/"
    "?category1=998"          # solo juegos
    "&ndl=1&cc=us&l=english"  # precios en USD, textos en inglés (parseo estable)
)

# Límites de acceso responsables
TARGET_ITEMS = 4000        # registros a recolectar por ejecución
MAX_SCROLLS = 150          # tope de desplazamientos
SCROLL_PAUSE_S = 1.5       # pausa entre desplazamientos (no saturar la fuente)
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36 UPSE-BI-Academic/1.0"
)

# Variables del modelo de clustering
FEATURES = [
    "log_price",        # log(1 + precio final USD)
    "discount_pct",     # % de descuento vigente
    "review_pct",       # % de reseñas positivas
    "log_reviews",      # log(1 + número de reseñas)
    "age_years",        # años desde el lanzamiento
    "n_platforms",      # Windows / Mac / Linux
]

for d in (DATA_DIR, RAW_DIR, MODELS_DIR, EVIDENCE_DIR):
    d.mkdir(parents=True, exist_ok=True)
