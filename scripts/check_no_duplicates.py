"""Evidencia de actualización sin duplicados. Escribe evidence/dedup_evidence.json."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

con = sqlite3.connect(config.DB_PATH)
one = lambda s: con.execute(s).fetchone()[0]  # noqa: E731
ev = {
    "runs": [dict(zip(["run_id", "started_at", "finished_at", "n_scrolls", "n_rows", "status"], r)) for r in
             con.execute("SELECT run_id, started_at, finished_at, n_scrolls, n_rows, status FROM scrape_runs ORDER BY started_at")],
    "raw_rows": one("SELECT COUNT(*) FROM raw_games"),
    "fact_rows": one("SELECT COUNT(*) FROM fact_game_snapshot"),
    "unique_games": one("SELECT COUNT(*) FROM dim_game"),
    "dup_appid_dim": one("SELECT COUNT(*) FROM (SELECT appid FROM dim_game GROUP BY appid HAVING COUNT(*)>1)"),
    "dup_appid_run_fact": one("SELECT COUNT(*) FROM (SELECT 1 FROM fact_game_snapshot GROUP BY appid, run_id HAVING COUNT(*)>1)"),
    "games_seen_2plus": one("SELECT COUNT(*) FROM dim_game WHERE n_captures >= 2"),
    "new_in_last_run": one("SELECT COUNT(*) FROM dim_game WHERE first_seen = (SELECT MAX(captured_at) FROM fact_game_snapshot)"),
    "price_changes": one("SELECT COUNT(*) FROM (SELECT appid FROM fact_game_snapshot GROUP BY appid HAVING COUNT(DISTINCT price_usd) > 1)"),
}
(config.EVIDENCE_DIR / "dedup_evidence.json").write_text(json.dumps(ev, indent=2, ensure_ascii=False))
for k, v in ev.items():
    if k == "runs":
        print("Corridas del worker:")
        for r in v:
            print("   ", r)
    else:
        print(f"{k:22s}: {v}")
