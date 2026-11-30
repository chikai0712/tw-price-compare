"""产生示范数据库 data/demo.db（只用来看看板长什么样）
- 最后一次 = 2026-11-21 实际抓到的「氣炸鍋」数据（节选，见 fixtures）
- 前面 6 天 = 在实际价格上随机加减产生的【模拟】历史，不是真实价格
执行：python tests/make_demo_db.py  →  streamlit run dashboard.py，侧边栏数据库改成 data/demo.db"""
import json, random, sys, pathlib
from datetime import datetime, timedelta
from unittest import mock
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
import scrapers, compare, db
from test_offline import fake_get

out = ROOT / "data" / "demo.db"
out.parent.mkdir(exist_ok=True); out.unlink(missing_ok=True)
cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
with mock.patch.object(scrapers, "_get", fake_get), mock.patch.object(scrapers.time, "sleep", lambda s: None):
    rows = scrapers.search_pchome("氣炸鍋") + scrapers.search_momo("氣炸鍋") + scrapers.search_yahoo("氣炸鍋")
for r in rows: r["keyword"] = "氣炸鍋"

random.seed(7)
real_day = datetime(2026, 11, 21, 10, 17)
for d in range(6, -1, -1):
    day_rows = []
    for r in rows:
        r2 = dict(r)
        if d:  # 模拟历史：在实际价格附近浮动
            r2["price"] = round(r["price"] * random.choice([1, 1, 1, 1.03, 1.06, 0.97, 1.1]))
        day_rows.append(r2)
    df = compare.prepare(day_rows)
    _, raw = compare.analyze(df, cfg["commission_rates"])
    db.save_run(raw, ["氣炸鍋"], out, real_day - timedelta(days=d))
print("demo db:", out)
