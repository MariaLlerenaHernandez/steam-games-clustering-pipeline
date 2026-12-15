"""Genera el informe técnico en PDF con los resultados REALES del datamart y del modelo.

Uso:  python report/make_report.py  ->  Informe_Tecnico_Grupo08.pdf
Edite TEAM, REPO_URL y VIDEO_URL antes de entregar (o páselos como variables de entorno).
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_CENTER  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,  # noqa: E402
                                TableStyle, KeepTogether)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

TEAM = os.environ.get("TEAM", "Grupo 08 — [Integrante 1], [Integrante 2], [Integrante 3], [Integrante 4]")
REPO_URL = os.environ.get("REPO_URL", "https://github.com/[usuario]/steam-bi")
VIDEO_URL = os.environ.get("VIDEO_URL", "https://youtu.be/[enlace-publico]")
FIG = config.ROOT / "report" / "fig"
FIG.mkdir(parents=True, exist_ok=True)
OUT = config.ROOT / "Informe_Tecnico_Grupo08.pdf"

ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Heading1"], fontSize=15, spaceBefore=10, spaceAfter=6, textColor=colors.HexColor("#1b2430"))
H2 = ParagraphStyle("H2", parent=ss["Heading2"], fontSize=12, spaceBefore=8, spaceAfter=4, textColor=colors.HexColor("#1b2430"))
P = ParagraphStyle("P", parent=ss["BodyText"], fontSize=10.5, leading=14.5, spaceAfter=6)
SMALL = ParagraphStyle("S", parent=P, fontSize=8.5, leading=11, textColor=colors.HexColor("#5b6675"))
CODE = ParagraphStyle("C", parent=P, fontName="Courier", fontSize=8.3, leading=10.5, backColor=colors.HexColor("#f3f4f6"))
ACCENT = "#1f6feb"


def fmt(x, d=1):
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def ent(x):
    return f"{int(x):,}".replace(",", ".")


def table(rows, widths=None, header=True):
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    st = [("FONTSIZE", (0, 0), (-1, -1), 8.5), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#d9dee5")),
          ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if header:
        st += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef3fd")), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]
    t.setStyle(TableStyle(st))
    return t


def para_rows(rows):
    return [[Paragraph(str(c), ParagraphStyle("t", parent=P, fontSize=8.5, leading=10.5, spaceAfter=0)) for c in r] for r in rows]


def img(path, w=16):
    from reportlab.lib.utils import ImageReader
    iw, ih = ImageReader(str(path)).getSize()
    return Image(str(path), width=w * cm, height=w * cm * ih / iw)


def style_ax(ax, title):
    ax.set_title(title, fontsize=10, loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=8)


# ---------------------------------------------------------------- figuras
def fig_architecture():
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.axis("off")
    boxes = [(0.02, 0.62, "Steam Store\n/search (scroll\ninfinito, JS)"), (0.22, 0.62, "Worker\nPlaywright\n(scraper/worker.py)"),
             (0.42, 0.62, "Datos originales\nraw_games +\ndata/raw/*.jsonl"), (0.62, 0.62, "Limpieza y\nvalidación\n(etl/)"),
             (0.82, 0.62, "Datamart SQLite\ndim_game · fact\nmart_games"),
             (0.82, 0.12, "Dashboard\nStreamlit"), (0.62, 0.12, "Entrenamiento\nK-Means\n(model/train.py)"),
             (0.42, 0.12, "Modelo guardado\nkmeans_pipeline\n.joblib"), (0.22, 0.12, "Backend\nFastAPI\n/assign-cluster"),
             (0.02, 0.12, "Aplicación web\n(app/index.html)")]
    for x, y, t in boxes:
        ax.add_patch(plt.Rectangle((x, y), 0.16, 0.26, fc="#eef3fd", ec=ACCENT, lw=1.2))
        ax.text(x + 0.08, y + 0.13, t, ha="center", va="center", fontsize=7.6)
    arrows = [((0.18, 0.75), (0.22, 0.75)), ((0.38, 0.75), (0.42, 0.75)), ((0.58, 0.75), (0.62, 0.75)),
              ((0.78, 0.75), (0.82, 0.75)), ((0.90, 0.62), (0.90, 0.38)), ((0.86, 0.62), (0.70, 0.38)),
              ((0.62, 0.25), (0.58, 0.25)), ((0.42, 0.25), (0.38, 0.25)), ((0.22, 0.25), (0.18, 0.25))]
    for a, b in arrows:
        ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="->", color="#1b2430", lw=1))
    fig.savefig(FIG / "arquitectura.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def fig_profile(m):
    fig, axs = plt.subplots(2, 2, figsize=(10, 6.4))
    paid = m[m.is_free == 0]
    axs[0, 0].hist(paid.price_usd, bins=40, color=ACCENT)
    style_ax(axs[0, 0], "Precio final (juegos de pago, USD)")
    axs[0, 1].hist(m.review_pct.dropna(), bins=30, color=ACCENT)
    style_ax(axs[0, 1], "% de reseñas positivas")
    axs[1, 0].hist(np.log10(m.review_count.dropna() + 1), bins=30, color=ACCENT)
    style_ax(axs[1, 0], "log10(1 + número de reseñas)")
    yr = m.release_year.dropna().astype(int).value_counts().sort_index()
    axs[1, 1].bar(yr.index, yr.values, color=ACCENT)
    style_ax(axs[1, 1], "Juegos por año de lanzamiento")
    fig.tight_layout()
    fig.savefig(FIG / "perfil.png", dpi=170)
    plt.close(fig)


def fig_corr(m):
    cols = ["price_usd", "discount_pct", "review_pct", "log_reviews", "age_years", "n_platforms"]
    c = m[m.model_ready == 1][cols].corr()
    fig, ax = plt.subplots(figsize=(5.4, 4.4))
    im = ax.imshow(c, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(cols)), cols, rotation=45, ha="right", fontsize=8)
    ax.set_yticks(range(len(cols)), cols, fontsize=8)
    for i in range(len(cols)):
        for j in range(len(cols)):
            ax.text(j, i, f"{c.iloc[i, j]:.2f}", ha="center", va="center", fontsize=7)
    fig.colorbar(im, shrink=0.8)
    ax.set_title("Correlación (Pearson) de variables del modelo", fontsize=10, loc="left")
    fig.tight_layout()
    fig.savefig(FIG / "correlacion.png", dpi=170)
    plt.close(fig)


def fig_ksearch(meta):
    ks = pd.DataFrame(meta["k_search"])
    fig, axs = plt.subplots(1, 3, figsize=(10, 2.9))
    for ax, col, t in zip(axs, ["inertia", "silhouette", "davies_bouldin"],
                          ["Inercia (codo)", "Silhouette (mayor es mejor)", "Davies-Bouldin (menor es mejor)"]):
        ax.plot(ks.k, ks[col], marker="o", color=ACCENT)
        ax.axvline(meta["k"], color="#b42318", ls="--", lw=1)
        style_ax(ax, t)
        ax.set_xlabel("k", fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG / "seleccion_k.png", dpi=170)
    plt.close(fig)


def fig_clusters(m, meta):
    import joblib
    from sklearn.decomposition import PCA
    pipe = joblib.load(config.MODELS_DIR / "kmeans_pipeline.joblib")
    d = m[m.model_ready == 1]
    Xs = pipe.named_steps["scaler"].transform(d[config.FEATURES].to_numpy(float))
    lab = pipe.named_steps["kmeans"].predict(Xs)
    pca = PCA(2, random_state=42).fit(Xs)
    Z = pca.transform(Xs)
    fig, axs = plt.subplots(1, 2, figsize=(10.5, 4.2))
    cmap = plt.get_cmap("tab10")
    for c in sorted(set(lab)):
        s = lab == c
        axs[0].scatter(Z[s, 0], Z[s, 1], s=6, alpha=0.5, color=cmap(c), label=f"Grupo {c}")
        axs[1].scatter(d.review_count[s] + 1, d.price_usd[s], s=6, alpha=0.5, color=cmap(c))
    axs[0].legend(fontsize=7, markerscale=2)
    style_ax(axs[0], f"Proyección PCA ({100 * pca.explained_variance_ratio_.sum():.0f}% de varianza)")
    axs[1].set_xscale("log")
    axs[1].set_xlabel("Número de reseñas (log)", fontsize=8)
    axs[1].set_ylabel("Precio USD", fontsize=8)
    style_ax(axs[1], "Popularidad vs. precio por grupo")
    fig.tight_layout()
    fig.savefig(FIG / "clusters.png", dpi=170)
    plt.close(fig)

    # perfil estandarizado (z de las medias por grupo)
    zs = pd.DataFrame(Xs, columns=config.FEATURES).groupby(lab).mean()
    fig, ax = plt.subplots(figsize=(7.5, 0.55 * len(zs) + 1.2))
    im = ax.imshow(zs.values, cmap="RdBu_r", vmin=-2, vmax=2, aspect="auto")
    ax.set_xticks(range(len(config.FEATURES)), config.FEATURES, rotation=30, ha="right", fontsize=8)
    ax.set_yticks(range(len(zs)), [f"Grupo {i}" for i in zs.index], fontsize=8)
    for i in range(zs.shape[0]):
        for j in range(zs.shape[1]):
            ax.text(j, i, f"{zs.values[i, j]:+.1f}", ha="center", va="center", fontsize=7)
    fig.colorbar(im, shrink=0.8)
    ax.set_title("Centro de cada grupo (desviaciones estándar respecto a la media)", fontsize=9.5, loc="left")
    fig.tight_layout()
    fig.savefig(FIG / "centros.png", dpi=170)
    plt.close(fig)



def corr_text(m):
    """Lectura de la matriz de correlación calculada con los datos reales (no texto fijo)."""
    cols = config.FEATURES
    c = m[m.model_ready == 1][cols].corr()
    pairs = [(abs(c.iloc[i, j]), c.iloc[i, j], cols[i], cols[j]) for i in range(len(cols)) for j in range(i + 1, len(cols))]
    a, v, x, y = max(pairs)
    if a >= 0.7:
        lect = (f"La mayor correlación es {fmt(v, 2)} entre {x} y {y}: son variables parcialmente redundantes y "
                "conviene tenerlo en cuenta al interpretar los grupos.")
    else:
        lect = (f"La mayor correlación en valor absoluto es {fmt(a, 2)} (entre {x} y {y}); ningún par supera 0,7, "
                "por lo que no hay redundancia fuerte entre las variables.")
    return lect + " Esto no garantiza por sí solo que los grupos sean útiles; eso se evalúa en la sección 6."

# ---------------------------------------------------------------- interpretación
def decision_for(name: str) -> str:
    n = name.lower()
    if "gratuitos" in n:
        return ("Modelo free-to-play: la decisión no es el precio sino la monetización interna y la retención; "
                "no aplica una campaña de descuentos.")
    out = []
    if "precio alto" in n and "muy populares" in n:
        out.append("Títulos ancla con demanda probada: mantener precio, usar descuentos moderados y puntuales.")
    elif "precio alto" in n:
        out.append("Precio alto sin popularidad equivalente: candidatos a revisar el precio o a descuentos de lanzamiento.")
    if "de nicho" in n and "muy bien valorados" in n:
        out.append("Joyas poco conocidas: buena valoración con poca visibilidad; priorizar promoción y destacados.")
    elif "de nicho" in n:
        out.append("Baja tracción: evaluar con cuidado la inversión en publicidad.")
    if "valoración mixta" in n:
        out.append("Valoración por debajo del mercado: atender la calidad antes de invertir en marketing.")
    if "en oferta" in n:
        out.append("Muy sensibles a ofertas: útiles para campañas estacionales y para medir la elasticidad del precio.")
    if "catálogo antiguo" in n:
        out.append("Catálogo antiguo: adecuado para bundles y descuentos profundos.")
    if "recientes" in n:
        out.append("Lanzamientos recientes: seguir la evolución de reseñas antes de rebajar el precio.")
    if "muy populares" in n and not out:
        out.append("Alta demanda: segmento prioritario para posicionamiento y referencias de precio.")
    return " ".join(out) or "Segmento intermedio del mercado: sirve como referencia de precio y valoración típicos."


# ---------------------------------------------------------------- documento
def build():
    con = sqlite3.connect(config.DB_PATH)
    m = pd.read_sql("SELECT * FROM mart_games", con)
    runs = pd.read_sql("SELECT * FROM scrape_runs WHERE status='ok' ORDER BY started_at", con)
    dq = json.loads(pd.read_sql("SELECT report FROM dq_report ORDER BY built_at DESC LIMIT 1", con)["report"][0])
    con.close()
    meta = json.loads((config.MODELS_DIR / "model_meta.json").read_text())
    ded = json.loads((config.EVIDENCE_DIR / "dedup_evidence.json").read_text())
    be = config.EVIDENCE_DIR / "backend_evidence.txt"
    backend_ev = be.read_text(encoding="utf-8") if be.exists() else "(ejecute scripts/test_backend_loads_model.py)"

    fig_architecture(); fig_profile(m); fig_corr(m); fig_ksearch(meta); fig_clusters(m, meta)

    paid = m[m.is_free == 0]
    mr = m[m.model_ready == 1]
    S = []
    # ---- portada
    S += [Spacer(1, 4 * cm),
          Paragraph("Universidad Estatal Península de Santa Elena", ParagraphStyle("c", parent=P, alignment=TA_CENTER, fontSize=12)),
          Paragraph("Inteligencia de Negocios · Software 6/1", ParagraphStyle("c", parent=P, alignment=TA_CENTER)),
          Spacer(1, 1.5 * cm),
          Paragraph("Del scraping dinámico a una aplicación con modelo", ParagraphStyle("t", parent=H1, alignment=TA_CENTER, fontSize=20, leading=24)),
          Paragraph("Segmentación del mercado de videojuegos de Steam con K-Means", ParagraphStyle("t", parent=H2, alignment=TA_CENTER, fontSize=13)),
          Spacer(1, 1.5 * cm),
          Paragraph("Informe técnico", ParagraphStyle("c", parent=P, alignment=TA_CENTER)),
          Paragraph(TEAM, ParagraphStyle("c", parent=P, alignment=TA_CENTER)),
          Paragraph(datetime.now().strftime("%d/%m/%Y"), ParagraphStyle("c", parent=P, alignment=TA_CENTER)),
          Spacer(1, 1.5 * cm),
          Paragraph(f"Repositorio: {REPO_URL}<br/>Video: {VIDEO_URL}", ParagraphStyle("c", parent=P, alignment=TA_CENTER)),
          PageBreak()]

    # ---- 1. planteamiento
    S += [Paragraph("1. Planteamiento", H1),
          Paragraph("<b>Dominio.</b> Mercado de videojuegos para PC en la tienda Steam.", P),
          Paragraph("<b>Pregunta de negocio.</b> ¿Qué segmentos de juegos existen según su precio, descuento, valoración, "
                    "popularidad, antigüedad y plataformas, y qué decisión de precio o promoción conviene para cada uno? "
                    "La respuesta sirve a un publisher o distribuidor que debe decidir a qué títulos aplicar descuentos, "
                    "cuáles promocionar y cuáles mantener a precio completo.", P),
          Paragraph("<b>Enfoque.</b> Aprendizaje no supervisado (clustering). No existe una etiqueta correcta de \"segmento\" "
                    "por juego, así que el modelo busca estructura en los datos y el equipo interpreta los grupos.", P),
          Paragraph("<b>Observaciones y variables.</b> Cada observación es un juego único (identificado por su <i>appid</i> de Steam). "
                    "Variables: log(1+precio final), % de descuento vigente, % de reseñas positivas, log(1+número de reseñas), "
                    "años desde el lanzamiento y número de plataformas soportadas.", P)]

    # ---- 2. arquitectura
    S += [Paragraph("2. Arquitectura", H1), img(FIG / "arquitectura.png", 16.5),
          Paragraph("Cada componente es un proceso separado. El worker solo escribe datos originales; el ETL construye el "
                    "datamart; el dashboard y el entrenamiento solo leen el datamart; el entrenamiento se ejecuta de forma "
                    "manual (no en cada consulta) y guarda el modelo; el backend carga ese archivo una vez al iniciar.", P),
          table(para_rows([["Componente", "Tecnología", "Archivo"],
                           ["Worker de scraping", "Python + Playwright (Chromium)", "scraper/worker.py"],
                           ["Limpieza, validación y datamart", "pandas + SQLite", "etl/build_datamart.py"],
                           ["Dashboard", "Streamlit + Plotly", "dashboard/app.py"],
                           ["Entrenamiento", "scikit-learn (StandardScaler + KMeans)", "model/train.py"],
                           ["Backend", "FastAPI + joblib", "backend/main.py"],
                           ["Aplicación web", "HTML + JavaScript (fetch)", "app/index.html"]]),
                [4.5 * cm, 6 * cm, 5.5 * cm])]

    # ---- 3. fuente y scraping
    rr = [["Corrida", "Inicio (UTC)", "Scrolls", "Juegos capturados"]] + \
         [[r.run_id, str(r.started_at)[:19].replace("T", " "), ent(r.n_scrolls), ent(r.n_rows)] for r in runs.itertuples()]
    S += [Paragraph("3. Fuente y scraping dinámico", H1),
          Paragraph(f"<b>Fuente.</b> {config.SEARCH_URL} (búsqueda pública de Steam filtrada a juegos, precios en USD).", P),
          Paragraph("<b>Por qué es dinámica.</b> Al abrir la página solo se cargan 50 resultados. Las filas siguientes no están "
                    "en el HTML inicial: cuando el usuario se desplaza, un script de la página solicita "
                    "<i>/search/results/?infinite=1</i> de forma asíncrona y añade los juegos al DOM (scroll infinito). "
                    "Una petición HTTP simple solo obtendría los primeros 50.", P),
          Paragraph("<b>Worker.</b> Abre la página en Chromium sin interfaz con Playwright, se desplaza hasta el final de la "
                    f"lista, espera {config.SCROLL_PAUSE_S} s entre desplazamientos y se detiene al alcanzar {ent(config.TARGET_ITEMS)} "
                    "juegos o cuando la fuente deja de entregar filas. Luego extrae de cada fila: appid, título, URL, fecha de "
                    "lanzamiento, texto de reseñas, precio final, descuento, precio original, plataformas y etiquetas.", P),
          Paragraph("<b>Trazabilidad.</b> Cada corrida queda en la tabla <i>scrape_runs</i> (id, fuente, inicio, fin, estado) y "
                    "cada registro original se guarda sin modificar en <i>raw_games</i> y en <i>data/raw/&lt;run_id&gt;.jsonl</i>, con "
                    "la URL de origen y la fecha y hora de captura.", P),
          Paragraph("<b>Actualización sin duplicados.</b> El worker se ejecutó al menos dos veces. <i>raw_games</i> tiene la "
                    "restricción UNIQUE(run_id, appid); el datamart guarda una fila por juego en <i>dim_game</i> (clave appid) y "
                    "el historial en <i>fact_game_snapshot</i> (clave appid + corrida). Las capturas repetidas del mismo juego no "
                    "se cuentan como casos independientes: el análisis usa solo la captura más reciente de cada appid.", P),
          table(rr, [5.5 * cm, 4.2 * cm, 2 * cm, 3.3 * cm]), Spacer(1, 6),
          table(para_rows([["Verificación", "Resultado"],
                           ["Filas originales acumuladas (todas las corridas)", ent(ded["raw_rows"])],
                           ["Juegos únicos en dim_game", ent(ded["unique_games"])],
                           ["appid duplicados en dim_game", ent(ded["dup_appid_dim"])],
                           ["(appid, corrida) duplicados en el historial", ent(ded["dup_appid_run_fact"])],
                           ["Juegos vistos en 2 o más corridas (actualizados, no duplicados)", ent(ded["games_seen_2plus"])],
                           ["Juegos nuevos en la última corrida", ent(ded["new_in_last_run"])],
                           ["Juegos con cambio de precio entre corridas", ent(ded["price_changes"])]]),
                [11 * cm, 4 * cm]),
          Paragraph("<b>Reglas respetadas.</b> Página pública sin inicio de sesión; robots.txt de Steam no restringe /search/; "
                    "no se evaden CAPTCHA ni protecciones; ritmo de acceso limitado; no se almacenan datos personales ni "
                    "credenciales.", P)]

    # ---- 4. datamart y calidad
    inv = [[k.replace("invalid_", "").replace("_", " "), ent(v)] for k, v in dq.items() if k.startswith("invalid_")]
    miss = [[k, ent(v), f"{fmt(100 * v / max(1, dq['games_unique_valid']))} %"] for k, v in dq["missing"].items()]
    d = m[["price_usd", "discount_pct", "review_pct", "review_count", "age_years", "n_platforms"]].describe().T
    desc = [["Variable", "n", "media", "mediana", "mín", "máx"]] + \
           [[i, ent(r["count"]), fmt(r["mean"], 2), fmt(r["50%"], 2), fmt(r["min"], 2), fmt(r["max"], 2)] for i, r in d.iterrows()]
    S += [PageBreak(), Paragraph("4. Limpieza, validación y datamart", H1),
          Paragraph("<b>Modelo del datamart.</b> <i>dim_game</i>: una fila por juego (título, URL, fecha de lanzamiento, "
                    "plataformas, etiquetas, primera y última captura, número de capturas). <i>fact_game_snapshot</i>: precio, "
                    "descuento y reseñas de cada juego en cada corrida. <i>mart_games</i>: vista analítica con la última captura "
                    "y las variables derivadas. <i>dq_report</i>: métricas de calidad de cada construcción.", P),
          Paragraph("<b>Reglas de limpieza.</b> Precio tomado del atributo <i>data-price-final</i> (centavos USD); \"Free\" = 0. "
                    "Porcentaje y número de reseñas extraídos del texto \"X% of the N user reviews\". Fechas convertidas desde "
                    "varios formatos; \"Coming soon\" o trimestres quedan como faltantes. Se descartan registros sin appid, sin "
                    "título, sin precio o con valores fuera de rango (precio 0–1000, porcentajes 0–100, reseñas ≥ 0).", P),
          Paragraph("<b>Resultado de la validación</b>", H2),
          table(para_rows([["Indicador", "Valor"],
                           ["Corridas del worker", ent(dq["runs"])],
                           ["Filas originales", ent(dq["raw_rows"])],
                           ["Filas inválidas descartadas", ent(dq["raw_invalid_rows"])],
                           ["Duplicados dentro de una corrida", ent(dq["dup_same_run"])],
                           ["Capturas repetidas del mismo juego (historial)", ent(dq["repeated_captures_same_game"])],
                           ["<b>Juegos únicos válidos en el datamart</b>", f"<b>{ent(dq['games_unique_valid'])}</b>"],
                           ["<b>Juegos con todas las variables del modelo</b>", f"<b>{ent(dq['games_model_ready'])}</b>"]]),
                [11 * cm, 4 * cm]), Spacer(1, 6),
          KeepTogether([Paragraph("Registros rechazados por regla", H2), table([["Regla", "Filas"]] + inv, [11 * cm, 4 * cm])]),
          KeepTogether([Paragraph("Valores faltantes en el datamart", H2),
                        table([["Variable", "Faltantes", "%"]] + miss, [7 * cm, 4 * cm, 4 * cm]),
                        Paragraph("Los juegos sin reseñas suficientes o sin fecha de lanzamiento se conservan en el datamart "
                                  "y el dashboard, pero no entran al modelo (no se imputan para no inventar popularidad).", SMALL)]),
          KeepTogether([Paragraph("Distribución de las variables", H2), table(desc, [3.6 * cm, 1.8 * cm, 2.3 * cm, 2.3 * cm, 2 * cm, 2.5 * cm])]),
          img(FIG / "perfil.png", 16.5),
          Paragraph(f"El precio y el número de reseñas son muy asimétricos (mediana de precio de pago ${fmt(paid.price_usd.median(), 2)}, "
                    f"máximo ${fmt(paid.price_usd.max(), 2)}; mediana de reseñas {ent(m.review_count.median())} frente a un máximo de "
                    f"{ent(m.review_count.max())}). Por eso el modelo usa su logaritmo. {fmt(100 * m.is_free.mean())} % de los juegos "
                    f"son gratuitos y {fmt(100 * m.on_sale.mean())} % tenía un descuento vigente al momento de la captura.", P),
          img(FIG / "correlacion.png", 10),
          Paragraph(corr_text(m), P)]

    # ---- 5. dashboard
    S += [Paragraph("5. Dashboard", H1),
          Paragraph("El dashboard (Streamlit) consulta directamente las tablas del datamart. Muestra: juegos únicos, juegos listos "
                    "para el modelo, número de corridas, fecha de la última actualización y capturas en el historial; filtros por "
                    "año, precio y tipo (pago o gratuito); juegos por año, etiquetas más frecuentes, distribución de precios, "
                    "plataformas, valoración, popularidad vs. valoración y descuentos; historial de corridas y métricas de calidad; "
                    "y una pestaña de segmentos con los grupos del modelo.", P)]

    # ---- 6. enfoque y validación
    ks = [["k", "Inercia", "Silhouette", "Davies-Bouldin"]] + \
         [[s["k"], fmt(s["inertia"], 0), fmt(s["silhouette"], 3), fmt(s["davies_bouldin"], 3)] for s in meta["k_search"]]
    S += [PageBreak(), Paragraph("6. Enfoque elegido y validación", H1),
          Paragraph("<b>Modelo.</b> K-Means (scikit-learn) dentro de un <i>Pipeline</i> con <i>StandardScaler</i>. "
                    "Se eligió porque (1) la pregunta pide grupos y no hay una variable objetivo, (2) las seis variables son "
                    "numéricas y, tras el logaritmo y el escalado, comparables en distancia euclidiana, (3) cada grupo queda "
                    "descrito por un centro fácil de interpretar en términos de negocio y (4) asignar un juego nuevo es inmediato, "
                    "algo que necesita el backend. Se descartaron DBSCAN (marca muchos juegos como ruido y no asigna grupo a juegos "
                    "nuevos de forma directa) y modelos supervisados (no hay etiqueta).", P),
          Paragraph(f"<b>Configuración.</b> Se probaron k = 2 a 8 con 20 inicializaciones cada uno. k = 2 solo separa juegos "
                    f"gratuitos de pago, así que se eligió entre k = 3 y 6 con la mejor combinación de silhouette alto y "
                    f"Davies-Bouldin bajo. Resultado: <b>k = {meta['k']}</b>, entrenado con {ent(meta['n_train'])} juegos, "
                    f"semilla {meta['random_state']}.", P),
          table(ks, [2 * cm, 4 * cm, 4 * cm, 4 * cm]), Spacer(1, 4), img(FIG / "seleccion_k.png", 16.5),
          table(para_rows([["Métrica del modelo final", "Valor", "Lectura"],
                           ["Silhouette", fmt(meta["silhouette"], 3), "De −1 a 1; mayor a 0 indica que los juegos están más cerca de su grupo que de otro. Valores de 0,2 a 0,4 son habituales en datos de mercado reales, donde los segmentos se solapan."],
                           ["Davies-Bouldin", fmt(meta["davies_bouldin"], 3), "Menor es mejor; mide cuánto se parecen los grupos entre sí frente a su dispersión."],
                           ["Estabilidad (ARI con otras 3 semillas)", ", ".join(fmt(a, 2) for a in meta["stability_ari"]), "1 = misma partición. Valores altos indican que los grupos no dependen del azar de la inicialización."]]),
                [4.5 * cm, 2.5 * cm, 9 * cm]),
          Paragraph("Al no haber etiquetas reales, no se reporta accuracy ni falsos positivos.", SMALL)]

    # ---- 7. resultados
    pr = [["Grupo", "Nombre", "Juegos", "Precio med.", "% posit.", "Reseñas med.", "Antig. (años)", "% oferta"]]
    for c in meta["clusters"]:
        md = c["median"]
        pr.append([c["cluster"], c["name"], f"{ent(c['n'])} ({fmt(c['share_pct'])} %)", f"${fmt(md['price_usd'], 2)}",
                   fmt(md["review_pct"], 0), ent(md["review_count"]), fmt(md["age_years"]), fmt(c["pct_on_sale"])])
    S += [PageBreak(), Paragraph("7. Resultados e interpretación de los grupos", H1),
          table(para_rows(pr), [1.2 * cm, 4.4 * cm, 2.3 * cm, 1.8 * cm, 1.5 * cm, 1.9 * cm, 1.6 * cm, 1.5 * cm]),
          Spacer(1, 6), img(FIG / "clusters.png", 16.5), img(FIG / "centros.png", 13)]
    g = meta["global_median"]
    S += [Paragraph(f"Referencia del mercado (mediana global): precio ${fmt(g['price_usd'], 2)}, {fmt(g['review_pct'], 0)} % de "
                    f"reseñas positivas, {ent(g['review_count'])} reseñas, {fmt(g['age_years'])} años de antigüedad.", P)]
    for c in meta["clusters"]:
        md = c["median"]
        S += [KeepTogether([
            Paragraph(f"Grupo {c['cluster']} · {c['name']} ({fmt(c['share_pct'])} % de los juegos)", H2),
            Paragraph(f"Mediana: precio ${fmt(md['price_usd'], 2)}, descuento {fmt(md['discount_pct'], 0)} %, "
                      f"{fmt(md['review_pct'], 0)} % de reseñas positivas, {ent(md['review_count'])} reseñas, "
                      f"{fmt(md['age_years'])} años desde el lanzamiento, {fmt(md['n_platforms'], 0)} plataforma(s). "
                      f"{fmt(c['pct_free'])} % gratuitos y {fmt(c['pct_on_sale'])} % en oferta. "
                      f"Ejemplos: {', '.join(c['examples'][:4])}.", P),
            Paragraph(f"<b>Decisión sugerida:</b> {c.get('decision') or decision_for(c['name'])}", P)])]

    # ---- 8. persistencia e integración
    S += [Paragraph("8. Persistencia e integración", H1),
          Paragraph("<b>Modelo guardado.</b> <i>models/kmeans_pipeline.joblib</i> contiene el escalador y el K-Means "
                    "(las transformaciones necesarias para reutilizarlo). <i>models/model_meta.json</i> guarda las variables, k, "
                    "métricas, perfiles y nombres de los grupos.", P),
          Paragraph("<b>Backend.</b> FastAPI carga el archivo una sola vez al iniciar y expone <i>GET /health</i>, "
                    "<i>GET /clusters</i> y <i>POST /assign-cluster</i>. Este último recibe precio, descuento, % de reseñas "
                    "positivas, número de reseñas, año de lanzamiento y plataformas; aplica las mismas transformaciones "
                    "(logaritmos, antigüedad, escalado) y devuelve el grupo asignado, su perfil, juegos de ejemplo, la distancia "
                    "al centro y el segundo grupo más cercano. Pydantic valida los rangos de entrada.", P),
          Paragraph("<b>Aplicación web.</b> Formulario (app/index.html) servido por el mismo backend que consume "
                    "<i>/assign-cluster</i> con fetch y muestra el segmento y su decisión sugerida.", P),
          Paragraph("<b>Evidencia de carga desde el backend</b> (scripts/test_backend_loads_model.py):", H2),
          Paragraph(backend_ev.replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br/>"), CODE)]

    # ---- 9. limitaciones
    S += [Paragraph("9. Limitaciones", H1)]
    for t in [
        "<b>Sesgo de la fuente.</b> Se capturan los primeros resultados del orden \"relevancia\" de Steam, que favorece juegos "
        "populares y recientes. Los grupos describen esa porción del catálogo, no los más de 100.000 juegos de la tienda.",
        "<b>Variables limitadas.</b> El listado no incluye ventas, ingresos, horas jugadas ni género formal; el número de reseñas "
        "se usa como aproximación de la popularidad.",
        "<b>Descuento momentáneo.</b> El descuento depende del día de la captura (rebajas estacionales). Una misma app puede "
        "cambiar de grupo si cambia su oferta.",
        f"<b>Separación moderada.</b> Con silhouette de {fmt(meta['silhouette'], 2)} los segmentos se solapan en sus bordes; un "
        "juego cerca de dos centros debe interpretarse con la distancia y el segundo grupo que devuelve la API.",
        "<b>Juegos excluidos del modelo.</b> Los títulos sin reseñas suficientes o sin fecha exacta (próximos lanzamientos) no se "
        "segmentan.",
        "<b>Dependencia del HTML.</b> Si Steam cambia la estructura de la página, hay que actualizar los selectores del worker.",
    ]:
        S.append(Paragraph("• " + t, P))

    # ---- 10. ejecución
    S += [Paragraph("10. Reproducibilidad", H1),
          Paragraph(f"Repositorio: {REPO_URL}. Instrucciones completas en README.md.", P),
          Paragraph("pip install -r requirements.txt<br/>python -m playwright install chromium<br/>"
                    "python -m scraper.worker &nbsp;&nbsp;# ejecutar 2 veces<br/>python -m etl.build_datamart<br/>"
                    "python -m model.train<br/>streamlit run dashboard/app.py<br/>uvicorn backend.main:app --port 8000", CODE),
          Paragraph(f"Video de demostración: {VIDEO_URL}", P)]

    def footer(canv, doc):
        canv.setFont("Helvetica", 8)
        canv.setFillColor(colors.HexColor("#5b6675"))
        canv.drawString(2 * cm, 1.2 * cm, "Grupo 08 · Inteligencia de Negocios · UPSE")
        canv.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"{doc.page}")

    SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
                      title="Informe técnico Grupo 08 - Steam BI").build(S, onLaterPages=footer)
    print(f"[report] informe generado: {OUT}")


if __name__ == "__main__":
    build()