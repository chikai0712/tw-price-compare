"""離線測試：驗證多平台情報蒐集、Gemini/OpenAI API 呼叫、聯盟轉鏈與懶人包網頁產出。
執行：python tests/test_digest.py
"""
import json
import os
import pathlib
import sys
import tempfile
from datetime import datetime
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import affiliate
import ai_analyzer
import deal_sources
import digest_builder


class FakeResp:
    def __init__(self, text="", content=None):
        self.text = text
        self.content = content if content is not None else text.encode("utf-8")

    def json(self):
        return json.loads(self.text)

    def raise_for_status(self):
        pass


SAMPLE_PTT_LIST = """
<div class="r-ent">
  <div class="nrec"><span class="hl f1">爆</span></div>
  <div class="title"><a href="/bbs/Lifeismoney/M.1797471631.A.505.html">[情報] 7-11 限量15萬杯免費中熱拿</a></div>
  <div class="date">12/17</div>
</div>
<div class="r-ent">
  <div class="nrec"><span class="hl f3">44</span></div>
  <div class="title"><a href="/bbs/Lifeismoney/M.1797415540.A.3F5.html">[情報] GoShare 騎乘金25</a></div>
  <div class="date">12/16</div>
</div>
"""

SAMPLE_PTT_ART = """
<div id="main-content">活動至 12/22，會員登入即可領取免費中熱拿，外送不適用。https://example.com/711-coffee
<span class="f2">※ 發信站</span></div>
"""

SAMPLE_PCHOME_ONSALE = json.dumps({
    "data": [{
        "slot": "1",
        "date": "2026-12-17",
        "status": "now",
        "endTime": "2026-12-17T23:59:59",
        "products": [{
            "id": "DGAFBG-A900KGZ1Q",
            "name": "DJI MIC MINI 2S 無線麥克風",
            "price": {"origin": 5390, "onsale": 3990, "discount": 75},
            "url": "https://24h.pchome.com.tw/prod/DGAFBG-A900KGZ1Q",
        }],
    }]
})

SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <item>
    <title>85度C平安夜大杯咖啡第二杯30元 - ETtoday新聞雲</title>
    <link>https://news.example.com/85c</link>
    <pubDate>Thu, 17 Dec 2026 06:52:00 GMT</pubDate>
  </item>
</channel></rss>
"""

MOCK_AI_JSON = {
    "editor_note": "今日主打 7-11 免費咖啡與 DJI 麥克風下殺 75 折！",
    "items": [
        {
            "merchant": "7-11",
            "source_platform": "PTT Lifeismoney",
            "category": "featured",
            "title": "限量 15 萬杯免費中熱拿",
            "price_highlight": "免費",
            "original_price": "",
            "badge_type": "points",
            "expiry": "至 12/22",
            "conditions": "會員登入領取，外送不適用。",
            "url": "https://example.com/711-coffee",
            "score": 96,
        },
        {
            "merchant": "PChome 24h",
            "source_platform": "PChome 限時瘋搶",
            "category": "flash_sale",
            "title": "DJI MIC MINI 2S 無線麥克風",
            "price_highlight": "$3,990",
            "original_price": "原價 $5,390",
            "badge_type": "price",
            "expiry": "至 12/17 23:59",
            "conditions": "限時瘋搶 75 折。",
            "url": "https://24h.pchome.com.tw/prod/DGAFBG-A900KGZ1Q",
            "score": 90,
        },
    ],
}


def test_sources_and_affiliate():
    def fake_get(url, cookies=None):
        if "index.html" in url:
            return FakeResp(SAMPLE_PTT_LIST)
        if "M.1797" in url:
            return FakeResp(SAMPLE_PTT_ART)
        if "fsapi/cms/onsale" in url:
            return FakeResp(SAMPLE_PCHOME_ONSALE)
        if "news.google.com/rss" in url:
            return FakeResp(SAMPLE_RSS)
        raise AssertionError(url)

    with mock.patch.object(deal_sources, "_http_get", fake_get), \
         mock.patch.object(deal_sources.time, "sleep", lambda s: None):
        ptt = deal_sources.fetch_ptt_board("Lifeismoney", pages=1, fetch_body_top_n=2)
        assert len(ptt) == 2 and ptt[0]["popularity"] == 100
        assert ptt[0]["url"] == "https://example.com/711-coffee"

        onsale = deal_sources.fetch_pchome_onsale(10)
        assert len(onsale) == 1 and onsale[0]["price_text"] == "$3,990"

        news = deal_sources.fetch_google_news_deals(["買一送一"], max_items=5)
        assert len(news) == 1 and news[0]["merchant"] == "ETtoday新聞雲"

    # 測試社群收件匣
    tmp = pathlib.Path(tempfile.mkdtemp())
    inbox = tmp / "inbox.txt"
    inbox.write_text("# 註解\n酷澎 NB 327 $799\n尺寸 23-25cm 都有 https://www.tw.coupang.com/p/123\n\n三商巧福排骨飯 $119\n至 12/16\n", encoding="utf-8")
    in_items = deal_sources.fetch_inbox_deals(inbox)
    assert len(in_items) == 2 and "coupang.com" in in_items[0]["url"]

    # 測試聯盟轉鏈
    rewritten, is_aff = affiliate.to_affiliate_url(
        "https://24h.pchome.com.tw/prod/ABC",
        {"pchome": "https://aff.example.com/go?u={url_encoded}"},
    )
    assert is_aff and rewritten.startswith("https://aff.example.com/go?u=https%3A%2F%2F")
    print("test_sources_and_affiliate: PASS")


def test_ai_providers_and_builder():
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    raw = [
        {"source_platform": "PTT Lifeismoney", "merchant": "7-11", "title": "[情報] 7-11 免費拿鐵", "raw_text": "免費領至12/22", "url": "https://example.com/711", "popularity": 100},
        {"source_platform": "PChome 限時瘋搶", "merchant": "PChome 24h", "title": "DJI MIC", "raw_text": "特價 $3990", "price_text": "$3,990", "orig_price_text": "原價 $5,390", "url": "https://24h.pchome.com.tw/prod/1", "popularity": 25},
    ]

    # 1. Gemini API mock
    def fake_gemini_post(url, params=None, json=None, timeout=None):
        assert "generativelanguage.googleapis.com" in url and params["key"] == "gem-test"
        return FakeResp(json_dumps({"candidates": [{"content": {"parts": [{"text": json_dumps(MOCK_AI_JSON)}]}}]}))

    def json_dumps(obj):
        return json.dumps(obj, ensure_ascii=False)

    with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "gem-test", "OPENAI_API_KEY": ""}, clear=False), \
         mock.patch.object(ai_analyzer.requests, "post", fake_gemini_post):
        res_g = ai_analyzer.analyze_deals(raw, cfg, provider_override="gemini")
        assert res_g["engine"] == "gemini" and len(res_g["items"]) == 2

    # 2. OpenAI API mock
    def fake_openai_post(url, headers=None, json=None, timeout=None):
        assert url.endswith("/chat/completions") and headers["Authorization"] == "Bearer oai-test"
        return FakeResp(json_dumps({"choices": [{"message": {"content": json_dumps(MOCK_AI_JSON)}}]}))

    with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "OPENAI_API_KEY": "oai-test"}, clear=False), \
         mock.patch.object(ai_analyzer.requests, "post", fake_openai_post):
        res_o = ai_analyzer.analyze_deals(raw, cfg, provider_override="openai")
        assert res_o["engine"] == "openai" and len(res_o["items"]) == 2

    # 3. Rules fallback
    res_r = ai_analyzer.analyze_with_rules(raw, target_pick_count=10)
    assert res_r["engine"] == "rules_fallback" and len(res_r["items"]) == 2

    # 4. Digest HTML + Archive + LINE / Threads output
    tmp = pathlib.Path(tempfile.mkdtemp())
    digest = {
        "title": "省錢懶人包",
        "issue_label": "12/17 刊",
        "window_text": "12/16 17:00 – 12/17 17:00",
        "raw_count": 200,
        "source_stats": {"PTT 省錢板": 50, "PChome 限時瘋搶": 40},
        "engine": "gemini",
        "model": "gemini-2.5-flash",
        "editor_note": MOCK_AI_JSON["editor_note"],
        "disclosure": "本頁記錄刊出時的價格與條件，部分連結含分潤。",
        "public_base_url": "https://chikai0712.github.io/tw-price-compare/",
        "items": digest_builder.apply_affiliates(res_g["items"], {"pchome": "https://aff.test/?u={url_encoded}"}),
    }
    paths = digest_builder.save_digest_outputs(digest, base_dir=tmp, now=datetime(2026, 12, 17, 19, 0))
    html_out = paths["index_html"].read_text(encoding="utf-8")
    assert "12/17 刊" in html_out and "限量 15 萬杯免費中熱拿" in html_out and "aff.test" in html_out
    assert "過往刊期" in html_out and paths["archive_html"].exists()
    line_out = paths["line_text"].read_text(encoding="utf-8")
    assert "省錢懶人包" in line_out and "chikai0712.github.io" in line_out
    threads_out = paths["threads_text"].read_text(encoding="utf-8")
    assert "#省錢情報" in threads_out
    print("test_ai_providers_and_builder: PASS")


if __name__ == "__main__":
    test_sources_and_affiliate()
    test_ai_providers_and_builder()
    print("ALL DIGEST TESTS PASSED (2/2)")
