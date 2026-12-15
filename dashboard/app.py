"""Dashboard Streamlit conectado al datamart (SQLite).

Uso:  streamlit run dashboard/app.py
"""
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

st.set_page_config(page_title="Steam BI · Grupo 08", layout="wide")


@st.cache_data(ttl=60)
def load():
    con = sqlite3.connect(config.DB_PATH)
    mart = pd.read_sql("SELECT * FROM mart_games", con)
    runs = pd.read_sql("SELECT * FROM scrape_runs ORDER BY started_at", con)
    fact = pd.read_sql("SELECT appid, run_id, captured_at, price_usd, discount_pct FROM fact_game_snapshot", con)
    dq = json.loads(pd.read_sql("SELECT report FROM dq_report ORDER BY built_at DESC LIMIT 1", con)["report"][0])
    try:
        cl = pd.read_sql("SELECT * FROM game_clusters", con)
    except Exception:
        cl = pd.DataFrame(columns=["appid", "cluster"])
    con.close()
    return mart, runs, fact, dq, cl


mart, runs, fact, dq, cl = load()
meta_path = config.MODELS_DIR / "model_meta.json"
meta = json.loads(meta_path.read_text()) if meta_path.exists() else None

st.title("Mercado de videojuegos en Steam")
st.caption(f"Fuente: {config.SOURCE_NAME} · {config.SEARCH_URL}")

# ---- Estado de actualización -------------------------------------------------
ok_runs = runs[runs["status"] == "ok"]
c = st.columns(5)
c[0].metric("Juegos únicos (datamart)", f"{len(mart):,}")
c[1].metric("Listos para el modelo", f"{int(mart['model_ready'].sum()):,}")
c[2].metric("Corridas del worker", len(ok_runs))
c[3].metric("Última actualización (UTC)", str(mart["captured_at"].max())[:16].replace("T", " "))
c[4].metric("Capturas en historial", f"{len(fact):,}")

# ---- Filtros -------------------------------------------------------------------
with st.sidebar:
    st.header("Filtros")
    years = mart["release_year"].dropna()
    yr = st.slider("Año de lanzamiento", int(years.min()), int(years.max()), (int(years.min()), int(years.max())))
    pmax = st.slider("Precio máximo (USD)", 0, int(mart["price_usd"].max()) + 1, int(mart["price_usd"].max()) + 1)
    free = st.selectbox("Tipo", ["Todos", "Solo pago", "Solo gratuitos"])
df = mart[(mart["release_year"].between(*yr) | mart["release_year"].isna()) & (mart["price_usd"] <= pmax)]
if free == "Solo pago":
    df = df[df["is_free"] == 0]
elif free == "Solo gratuitos":
    df = df[df["is_free"] == 1]

k = st.columns(4)
k[0].metric("Precio mediano (pago)", f"${df.loc[df.is_free == 0, 'price_usd'].median():.2f}")
k[1].metric("% en oferta", f"{100 * df['on_sale'].mean():.1f}%")
k[2].metric("% gratuitos", f"{100 * df['is_free'].mean():.1f}%")
k[3].metric("% reseñas positivas (mediana)", f"{df['review_pct'].median():.0f}%")

tab1, tab2, tab3, tab4 = st.tabs(["Mercado", "Reseñas y precios", "Calidad y actualización", "Segmentos (modelo)"])

with tab1:
    a, b = st.columns(2)
    by_year = df.dropna(subset=["release_year"]).groupby("release_year").size().reset_index(name="juegos")
    a.plotly_chart(px.bar(by_year, x="release_year", y="juegos", title="Juegos por año de lanzamiento"), use_container_width=True)
    tags = df["tags"].dropna().str.split("|").explode()
    tags = tags[~tags.str.startswith("tag_")].value_counts().head(15).reset_index()
    tags.columns = ["etiqueta", "juegos"]
    b.plotly_chart(px.bar(tags.sort_values("juegos"), x="juegos", y="etiqueta", orientation="h",
                          title="Etiquetas más frecuentes"), use_container_width=True)
    a, b = st.columns(2)
    a.plotly_chart(px.histogram(df[df.is_free == 0], x="price_usd", nbins=40, title="Distribución de precios (pago)"),
                   use_container_width=True)
    plat = df["platforms"].fillna("").str.split(",").explode().replace("", pd.NA).dropna().value_counts().reset_index()
    plat.columns = ["plataforma", "juegos"]
    b.plotly_chart(px.pie(plat, names="plataforma", values="juegos", title="Soporte de plataformas"), use_container_width=True)

with tab2:
    a, b = st.columns(2)
    a.plotly_chart(px.histogram(df, x="review_pct", nbins=30, title="% de reseñas positivas"), use_container_width=True)
    lab = df["review_label"].value_counts().reset_index()
    lab.columns = ["valoración", "juegos"]
    b.plotly_chart(px.bar(lab, x="valoración", y="juegos", title="Etiqueta de valoración de Steam"), use_container_width=True)
    st.plotly_chart(px.scatter(df.dropna(subset=["review_pct"]), x="review_count", y="review_pct", color="is_free",
                               log_x=True, hover_name="title", opacity=0.5,
                               title="Popularidad (n.º reseñas, escala log) vs. valoración"), use_container_width=True)
    disc = df[df.on_sale == 1]
    st.plotly_chart(px.histogram(disc, x="discount_pct", nbins=20, title=f"Descuentos vigentes ({len(disc)} juegos en oferta)"),
                    use_container_width=True)

with tab3:
    st.subheader("Historial de corridas del worker")
    st.dataframe(runs[["run_id", "started_at", "finished_at", "n_scrolls", "n_rows", "status"]], use_container_width=True)
    per_run = fact.groupby("run_id").size().reset_index(name="capturas")
    st.plotly_chart(px.bar(per_run, x="run_id", y="capturas", title="Capturas por corrida"), use_container_width=True)
    st.subheader("Calidad de datos (última construcción del datamart)")
    q = st.columns(4)
    q[0].metric("Filas originales", f"{dq['raw_rows']:,}")
    q[1].metric("Filas inválidas", dq["raw_invalid_rows"])
    q[2].metric("Capturas repetidas del mismo juego", f"{dq['repeated_captures_same_game']:,}")
    q[3].metric("Juegos únicos válidos", f"{dq['games_unique_valid']:,}")
    st.write("Valores faltantes en el datamart:", dq["missing"])

with tab4:
    if meta is None or cl.empty:
        st.info("Aún no hay modelo. Ejecute: python -m model.train")
    else:
        names = {c["cluster"]: f"{c['cluster']}: {c['name']}" for c in meta["clusters"]}
        m = df.merge(cl, on="appid")
        m["segmento"] = m["cluster"].map(names)
        st.write(f"K-Means con k={meta['k']} · silhouette={meta['silhouette']:.3f} · "
                 f"Davies-Bouldin={meta['davies_bouldin']:.3f} · entrenado {meta['trained_at'][:16]}")
        a, b = st.columns(2)
        a.plotly_chart(px.bar(m["segmento"].value_counts().reset_index(), x="count", y="segmento", orientation="h",
                              title="Juegos por segmento"), use_container_width=True)
        b.plotly_chart(px.scatter(m, x="review_count", y="price_usd", color="segmento", log_x=True, opacity=0.6,
                                  hover_name="title", title="Segmentos: popularidad vs. precio"), use_container_width=True)
        prof = pd.DataFrame([{"grupo": c["cluster"], "nombre": c["name"], "n": c["n"], **c["median"]} for c in meta["clusters"]])
        st.dataframe(prof, use_container_width=True)
