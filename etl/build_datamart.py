"""Limpieza, validación y construcción del datamart.

Entrada : tabla `raw_games` (datos originales de todas las corridas del worker).
Salida  : datamart en la misma base SQLite:
    dim_game            una fila por juego (appid) -> entidad independiente
    fact_game_snapshot  una fila por (juego, corrida): historial de precio/reseñas
    mart_games          vista analítica: juego + su captura más reciente + variables derivadas
    dq_report           métricas de calidad de la última construcción
El proceso es idempotente: se puede ejecutar cuantas veces se quiera sin duplicar.

Uso:  python -m etl.build_datamart
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

REVIEW_RE = re.compile(r"^(?P<label>[^<]+)<br>(?P<pct>\d{1,3})% of the (?P<n>[\d,]+) user reviews", re.I)
MONEY_RE = re.compile(r"[\d.,]+")
PLAT = {"win": "Windows", "mac": "Mac", "linux": "Linux"}


def parse_money(txt):
    if not txt:
        return np.nan
    if "free" in txt.lower():
        return 0.0
    m = MONEY_RE.search(txt.replace(",", ""))
    return float(m.group()) if m else np.nan


def parse_date(txt):
    if not txt:
        return pd.NaT
    for fmt in ("%d %b, %Y", "%b %d, %Y", "%d %B, %Y", "%B %d, %Y", "%b %Y", "%Y"):
        try:
            return pd.Timestamp(datetime.strptime(txt.strip(), fmt))
        except ValueError:
            continue
    return pd.NaT


def parse_row(p: dict) -> dict:
    rev = REVIEW_RE.search((p.get("review_tooltip") or "").replace("&lt;", "<").replace("&gt;", ">"))
    cents = p.get("price_final_cents")
    price = float(cents) / 100 if cents not in (None, "", "null") else parse_money(p.get("final_price_text"))
    orig = parse_money(p.get("original_price_text"))
    disc = p.get("discount_attr")
    plats = [PLAT[x] for x in p.get("platforms", []) if x in PLAT]
    try:
        tag_ids = json.loads(p.get("tag_ids") or "[]")
    except json.JSONDecodeError:
        tag_ids = []
    return {
        "appid": int(p["appid"]) if str(p.get("appid", "")).isdigit() else None,
        "title": (p.get("title") or "").strip() or None,
        "url": p.get("url"),
        "released_raw": p.get("released"),
        "release_date": parse_date(p.get("released")),
        "price_usd": price,
        "original_price_usd": orig if not np.isnan(orig) else price,
        "discount_pct": float(disc) if disc not in (None, "") else 0.0,
        "review_label": rev.group("label").strip() if rev else None,
        "review_pct": float(rev.group("pct")) if rev else np.nan,
        "review_count": float(rev.group("n").replace(",", "")) if rev else np.nan,
        "platforms": ",".join(plats),
        "n_platforms": len(plats),
        "tag_ids": ",".join(str(t) for t in tag_ids),
        "position": p.get("position"),
    }


def build() -> dict:
    con = sqlite3.connect(config.DB_PATH)
    raw = pd.read_sql("SELECT run_id, captured_at, source_url, appid, payload FROM raw_games", con)
    if raw.empty:
        raise SystemExit("No hay datos en raw_games. Ejecute primero: python -m scraper.worker")
    parsed = pd.DataFrame([parse_row(json.loads(x)) for x in raw["payload"]])
    df = pd.concat([raw[["run_id", "captured_at", "source_url"]], parsed], axis=1)

    dq = {"built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
          "raw_rows": int(len(df)), "runs": int(df["run_id"].nunique())}

    # ---- Validación de formatos y rangos --------------------------------
    rules = {
        "appid_invalido": df["appid"].isna(),
        "titulo_faltante": df["title"].isna(),
        "precio_faltante": df["price_usd"].isna(),
        "precio_fuera_rango": ~df["price_usd"].between(0, 1000) & df["price_usd"].notna(),
        "descuento_fuera_rango": ~df["discount_pct"].between(0, 100),
        "resena_pct_fuera_rango": df["review_pct"].notna() & ~df["review_pct"].between(0, 100),
        "resenas_negativas": df["review_count"].notna() & (df["review_count"] < 0),
    }
    invalid = np.zeros(len(df), dtype=bool)
    for k, mask in rules.items():
        dq[f"invalid_{k}"] = int(mask.sum())
        invalid |= mask.to_numpy()
    dq["raw_invalid_rows"] = int(invalid.sum())
    df = df[~invalid].copy()
    df["appid"] = df["appid"].astype(int)

    # ---- Duplicados -----------------------------------------------------
    # 1) dentro de una misma corrida (no debería ocurrir por UNIQUE, se verifica)
    dq["dup_same_run"] = int(df.duplicated(["run_id", "appid"]).sum())
    df = df.drop_duplicates(["run_id", "appid"])
    # 2) el mismo juego capturado en varias corridas = varias observaciones de
    #    UNA entidad. Se conservan en el historial (fact) pero el análisis usa
    #    solo la captura más reciente por appid -> registros independientes.
    dq["snapshots_valid"] = int(len(df))
    dq["repeated_captures_same_game"] = int(df.duplicated("appid").sum())

    df = df.sort_values("captured_at")
    latest = df.drop_duplicates("appid", keep="last")
    first_seen = df.groupby("appid")["captured_at"].min()
    n_caps = df.groupby("appid")["run_id"].nunique()

    tag_names = dict(con.execute("SELECT tag_id, name FROM tag_names").fetchall())

    def tag_text(ids: str) -> str:
        return "|".join(tag_names.get(t, f"tag_{t}") for t in ids.split(",") if t)

    dim = latest[["appid", "title", "url", "released_raw", "release_date", "platforms",
                  "n_platforms", "tag_ids", "source_url"]].copy()
    dim["tags"] = dim["tag_ids"].map(tag_text)
    dim["release_year"] = dim["release_date"].dt.year
    dim["first_seen"] = dim["appid"].map(first_seen)
    dim["last_seen"] = latest["captured_at"].values
    dim["n_captures"] = dim["appid"].map(n_caps)

    fact = df[["appid", "run_id", "captured_at", "price_usd", "original_price_usd", "discount_pct",
               "review_label", "review_pct", "review_count", "position"]].copy()

    # ---- Variables derivadas para análisis --------------------------------
    ref = pd.Timestamp(datetime.now(timezone.utc).date())
    mart = dim.merge(latest[["appid", "price_usd", "original_price_usd", "discount_pct", "review_label",
                             "review_pct", "review_count", "captured_at"]], on="appid")
    mart["age_years"] = ((ref - mart["release_date"]).dt.days / 365.25).round(2)
    mart["log_price"] = np.log1p(mart["price_usd"])
    mart["log_reviews"] = np.log1p(mart["review_count"])
    mart["is_free"] = (mart["price_usd"] == 0).astype(int)
    mart["on_sale"] = (mart["discount_pct"] > 0).astype(int)
    mart["model_ready"] = mart[config.FEATURES].notna().all(axis=1) & (mart["age_years"] >= 0)

    for c in ("release_date",):
        dim[c] = dim[c].dt.strftime("%Y-%m-%d")
        mart[c] = mart[c].dt.strftime("%Y-%m-%d")

    # ---- Perfil de calidad --------------------------------------------------
    dq["games_unique_valid"] = int(len(mart))
    dq["games_model_ready"] = int(mart["model_ready"].sum())
    dq["missing"] = {c: int(mart[c].isna().sum()) for c in
                     ["release_date", "review_pct", "review_count", "price_usd", "platforms"]}
    dq["missing"]["platforms"] = int((mart["n_platforms"] == 0).sum())
    desc = mart[["price_usd", "discount_pct", "review_pct", "review_count", "age_years", "n_platforms"]].describe()
    dq["describe"] = json.loads(desc.round(3).to_json())

    with con:
        for t in ("dim_game", "fact_game_snapshot", "mart_games"):
            con.execute(f"DROP TABLE IF EXISTS {t}")
        dim.to_sql("dim_game", con, index=False)
        fact.to_sql("fact_game_snapshot", con, index=False)
        mart.to_sql("mart_games", con, index=False)
        con.execute("CREATE UNIQUE INDEX ux_dim ON dim_game(appid)")
        con.execute("CREATE UNIQUE INDEX ux_fact ON fact_game_snapshot(appid, run_id)")
        con.execute("CREATE UNIQUE INDEX ux_mart ON mart_games(appid)")
        con.execute("CREATE TABLE IF NOT EXISTS dq_report (built_at TEXT, report TEXT)")
        con.execute("INSERT INTO dq_report VALUES (?,?)", (dq["built_at"], json.dumps(dq)))
    con.close()
    (config.EVIDENCE_DIR / "data_quality.json").write_text(json.dumps(dq, indent=2, ensure_ascii=False))
    return dq


if __name__ == "__main__":
    r = build()
    print(json.dumps({k: v for k, v in r.items() if k != "describe"}, indent=2, ensure_ascii=False))
