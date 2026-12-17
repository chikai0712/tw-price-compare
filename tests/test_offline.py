"""离线测试：用 fixtures 模拟各平台回应，跑完整个流程（不需要联网）
执行：python tests/test_offline.py"""
import json, sys, pathlib
from unittest import mock
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import scrapers, compare

F = ROOT / "tests" / "fixtures"

class Resp:
    def __init__(self, text): self.text = text
    def json(self): return json.loads(self.text)
    def raise_for_status(self): pass

def fake_get(url, **kw):
    if "pchome" in url: return Resp((F/"pchome.json").read_text(encoding="utf-8"))
    if "momoshop" in url: return Resp((F/"momo.html").read_text(encoding="utf-8"))
    if "yahoo" in url: return Resp((F/"yahoo.html").read_text(encoding="utf-8"))
    if "etmall" in url: return Resp((F/"etmall.json").read_text(encoding="utf-8"))
    raise AssertionError(url)

def fake_post(url, data=None, headers=None, **kw):
    assert headers["Authorization"].startswith("SHA256 Credential=test, Timestamp=")
    json.loads(data)
    return Resp((F/"shopee.json").read_text(encoding="utf-8"))

def run():
    with mock.patch.object(scrapers, "_get", fake_get), \
         mock.patch.object(scrapers.requests, "post", fake_post), \
         mock.patch.object(scrapers.time, "sleep", lambda s: None):
        p = scrapers.search_pchome("氣炸鍋"); m = scrapers.search_momo("氣炸鍋")
        y = scrapers.search_yahoo("氣炸鍋"); e = scrapers.search_etmall("氣炸鍋")
        s = scrapers.search_shopee("氣炸鍋", "test", "secret")
        assert len(p) == 12 and p[1]["price"] == 891 and p[1]["url"].endswith("DMAGQB-A900J546J")
        assert len(m) == 10 and m[0]["price"] == 891 and m[0]["list_price"] == 1480 and m[0]["is_ad"] and m[2]["reviews"] == 1194
        assert len(y) == 10 and y[0]["price"] == 4111
        assert len(e) == 2 and e[0]["price"] == 1899 and e[0]["url"] == "https://www.etmall.com.tw/i/7580804" and e[1]["is_ad"]
        assert len(s) == 1 and s[0]["commission_rate"] == 0.05
        print("parsers ok:", len(p), len(m), len(y), len(e), len(s))

        import tempfile
        cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        cfg["shopee"] = {"app_id": "test", "secret": "secret"}
        tmp = pathlib.Path(tempfile.mkdtemp()) / "config.json"
        tmp.write_text(json.dumps(cfg), encoding="utf-8")
        sys.argv = ["compare.py", "氣炸鍋", "--config", str(tmp), "--db", str(tmp.parent / "test.db"), "--excel"]
        compare.main()


if __name__ == "__main__":
    run()
