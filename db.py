"""SQLite 价格历史库：每次抓取存一个 run，每笔商品存一笔 observation"""
import hashlib
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

DB_PATH = Path(__file__).parent / "data" / "prices.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT NOT NULL,
    keywords    TEXT
);
CREATE TABLE IF NOT EXISTS observations (
    run_id          INTEGER NOT NULL REFERENCES runs(run_id),
    scraped_at      TEXT NOT NULL,
    keyword         TEXT,
    platform        TEXT NOT NULL,
    item_id         TEXT NOT NULL,
    name            TEXT,
    model           TEXT,
    price           REAL,
    list_price      REAL,
    rating          REAL,
    reviews         INTEGER,
    sales_text      TEXT,
    url             TEXT,
    is_ad           INTEGER,
    commission_rate REAL,
    est_commission  REAL,
    grp             TEXT
);
CREATE INDEX IF NOT EXISTS idx_obs_item ON observations(platform, item_id);
CREATE INDEX IF NOT EXISTS idx_obs_run  ON observations(run_id);
"""

COLS = ["keyword", "platform", "item_id", "name", "model", "price", "list_price", "rating",
        "reviews", "sales_text", "url", "is_ad", "commission_rate", "est_commission"]


def connect(path=None):
    path = Path(path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    return con


def save_run(df, keywords, path=None, when=None):
    """df 是 compare.analyze() 返回的 raw（含 group / est_commission）"""
    when = (when or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    con = connect(path)
    with con:
        cur = con.execute("INSERT INTO runs(started_at, keywords) VALUES (?, ?)",
                          (when, ", ".join(keywords)))
        run_id = cur.lastrowid
        out = df.reindex(columns=COLS).copy()
        out["grp"] = df["group"].astype(str)
        miss = out["item_id"].isna() | (out["item_id"].astype(str).str.strip().isin(["", "None", "nan"]))
        if miss.any():
            print(f"  注意：{int(miss.sum())} 笔商品没有编号，已自动补上", out.loc[miss, "platform"].value_counts().to_dict())
            out.loc[miss, "item_id"] = [
                "h" + hashlib.md5(f"{p}|{u or n}".encode()).hexdigest()[:12]
                for p, u, n in out.loc[miss, ["platform", "url", "name"]].itertuples(index=False)]
        out["item_id"] = out["item_id"].astype(str)
        out["is_ad"] = out["is_ad"].fillna(False).astype(int)
        out["run_id"], out["scraped_at"] = run_id, when
        out = out.astype(object).where(out.notna(), None)
        out.to_sql("observations", con, if_exists="append", index=False)
    con.close()
    return run_id


def load(path=None):
    con = connect(path)
    obs = pd.read_sql("SELECT * FROM observations", con, parse_dates=["scraped_at"])
    runs = pd.read_sql("SELECT * FROM runs ORDER BY run_id", con, parse_dates=["started_at"])
    con.close()
    return obs, runs
