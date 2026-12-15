"""Worker de scraping dinámico de Steam.

La página de búsqueda de Steam muestra 50 juegos al cargar; el resto aparece
solo cuando el usuario se desplaza (scroll infinito: JavaScript pide
/search/results/?infinite=1 y añade filas al DOM). Por eso usamos un navegador
real (Playwright) que se desplaza, espera a que lleguen las filas y las lee.

Cada ejecución:
  1. registra la corrida en `scrape_runs` (fuente, hora de inicio y fin),
  2. guarda los datos ORIGINALES en data/raw/<run_id>.jsonl y en `raw_games`,
  3. no duplica: `raw_games` tiene UNIQUE(run_id, appid) y el datamart hace
     UPSERT por appid (ver etl/build_datamart.py).

Uso:  python -m scraper.worker [--items 4000]
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

EXTRACT_JS = r"""
() => {
  const rows = document.querySelectorAll('#search_resultsRows a.search_result_row');
  const out = [];
  for (const a of rows) {
    const appid = a.getAttribute('data-ds-appid');
    if (!appid || appid.includes(',')) continue;           // descarta paquetes/bundles
    const q = s => a.querySelector(s);
    const plats = [...a.querySelectorAll('.platform_img')].map(e => e.className.replace('platform_img','').trim());
    const rev = q('.search_review_summary');
    const priceBox = q('[data-price-final]');
    const disc = q('.discount_block');
    out.push({
      appid: appid,
      title: q('.title') ? q('.title').textContent.trim() : null,
      url: a.href.split('?')[0],
      released: q('.search_released') ? q('.search_released').textContent.trim() : null,
      review_tooltip: rev ? rev.getAttribute('data-tooltip-html') : null,
      price_final_cents: priceBox ? priceBox.getAttribute('data-price-final') : null,
      discount_attr: disc ? disc.getAttribute('data-discount') : null,
      original_price_text: q('.discount_original_price') ? q('.discount_original_price').textContent.trim() : null,
      final_price_text: q('.discount_final_price') ? q('.discount_final_price').textContent.trim() : null,
      platforms: plats,
      tag_ids: a.getAttribute('data-ds-tagids'),
      position: out.length + 1
    });
  }
  return out;
}
"""

TAGS_JS = r"""
() => {
  const m = {};
  document.querySelectorAll('[data-param="tags"][data-value]').forEach(e => {
    const name = e.getAttribute('data-loc') || (e.querySelector('.tab_filter_control_label')||{}).textContent;
    if (name) m[e.getAttribute('data-value')] = name.trim();
  });
  return m;
}
"""


def init_db(con: sqlite3.Connection) -> None:
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS scrape_runs (
            run_id TEXT PRIMARY KEY,
            source TEXT, url TEXT,
            started_at TEXT, finished_at TEXT,
            n_scrolls INTEGER, n_rows INTEGER, status TEXT
        );
        CREATE TABLE IF NOT EXISTS raw_games (
            run_id TEXT NOT NULL,
            captured_at TEXT NOT NULL,
            source_url TEXT NOT NULL,
            appid TEXT NOT NULL,
            payload TEXT NOT NULL,           -- JSON original tal como se extrajo
            UNIQUE (run_id, appid)
        );
        CREATE TABLE IF NOT EXISTS tag_names (
            tag_id TEXT PRIMARY KEY, name TEXT
        );
        """
    )


def scrape(target: int) -> tuple[list[dict], dict, int]:
    exe = os.environ.get("CHROME_PATH")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=os.environ.get("HEADFUL") != "1",
                                    executable_path=exe or None)
        page = browser.new_page(user_agent=config.USER_AGENT, locale="en-US")
        page.goto(config.SEARCH_URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_selector("#search_resultsRows a.search_result_row", timeout=60000)
        tags = page.evaluate(TAGS_JS)

        scrolls, stale = 0, 0
        last = 0
        while scrolls < config.MAX_SCROLLS:
            n = page.locator("#search_resultsRows a.search_result_row").count()
            print(f"[worker] scroll {scrolls:3d} -> {n} filas en el DOM", flush=True)
            if n >= target:
                break
            stale = stale + 1 if n == last else 0
            if stale >= 6:      # la fuente dejó de entregar filas
                break
            last = n
            page.mouse.wheel(0, 20000)
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(config.SCROLL_PAUSE_S)
            scrolls += 1
        rows = page.evaluate(EXTRACT_JS)
        browser.close()
    return rows[:target], tags, scrolls


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=int, default=config.TARGET_ITEMS)
    args = ap.parse_args()

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid.uuid4().hex[:6]
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    con = sqlite3.connect(config.DB_PATH)
    init_db(con)
    con.execute("INSERT INTO scrape_runs VALUES (?,?,?,?,?,?,?,?)",
                (run_id, config.SOURCE_NAME, config.SEARCH_URL, started, None, 0, 0, "running"))
    con.commit()

    try:
        rows, tags, scrolls = scrape(args.items)
    except Exception as e:  # registra el fallo y termina
        con.execute("UPDATE scrape_runs SET status=?, finished_at=? WHERE run_id=?",
                    (f"error: {e}"[:300], datetime.now(timezone.utc).isoformat(timespec="seconds"), run_id))
        con.commit()
        raise

    captured = datetime.now(timezone.utc).isoformat(timespec="seconds")
    raw_file = config.RAW_DIR / f"{run_id}.jsonl"
    with raw_file.open("w", encoding="utf-8") as f:
        for r in rows:
            r.update(run_id=run_id, captured_at=captured, source_url=config.SEARCH_URL)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    con.executemany(
        "INSERT OR IGNORE INTO raw_games VALUES (?,?,?,?,?)",
        [(run_id, captured, config.SEARCH_URL, r["appid"], json.dumps(r, ensure_ascii=False)) for r in rows],
    )
    con.executemany("INSERT OR REPLACE INTO tag_names VALUES (?,?)", list(tags.items()))
    n_saved = con.execute("SELECT COUNT(*) FROM raw_games WHERE run_id=?", (run_id,)).fetchone()[0]
    con.execute("UPDATE scrape_runs SET finished_at=?, n_scrolls=?, n_rows=?, status='ok' WHERE run_id=?",
                (captured, scrolls, n_saved, run_id))
    con.commit()
    con.close()
    print(f"[worker] corrida {run_id}: {n_saved} juegos guardados ({scrolls} scrolls) -> {raw_file.name}")


if __name__ == "__main__":
    main()
