"""多平台省錢優惠情報蒐集模組。

統一輸出 list[dict]，每筆情報包含：
    source_platform, merchant, title, raw_text, price_text, orig_price_text,
    discount_pct, expiry, url, popularity, published_at
"""
from __future__ import annotations

import html
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import requests

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "zh-TW,zh;q=0.9"}
TIMEOUT = 15

_PTT_POST_RE = re.compile(
    r'<div class="nrec">(.*?)</div>.*?'
    r'<div class="title">\s*<a href="([^"]+)">(.*?)</a>.*?'
    r'<div class="date">\s*([^<]+)</div>',
    re.S,
)
_PTT_PREV_RE = re.compile(r'<a class="btn wide" href="([^"]+)">&lsaquo; 上頁</a>')
_URL_RE = re.compile(r"https?://[^\s<>\"'）)」】]+")
_DEAL_TITLE_KW = ("情報", "優惠", "省錢", "特價", "買一送一", "折", "免費", "代碼", "點數", "免運", "下殺", "回饋", "半價")


def _http_get(url: str, cookies: dict | None = None):
    r = requests.get(url, headers=HEADERS, cookies=cookies, timeout=TIMEOUT)
    r.raise_for_status()
    return r


def _parse_push_score(nrec_html: str) -> int:
    txt = re.sub(r"<[^>]+>", "", nrec_html).strip()
    if txt == "爆":
        return 100
    if txt.startswith("X"):
        return -100 if txt == "XX" else -10 * int(txt[1:] or 1)
    try:
        return int(txt)
    except ValueError:
        return 0


def _extract_ptt_body(article_html: str) -> tuple[str, str]:
    """從 PTT 文章 HTML 抽取乾淨正文前 600 字與第一個外部連結。"""
    m = re.search(r'<div id="main-content"[^>]*>(.*?)<span class="f2">※ 發信站', article_html, re.S)
    chunk = m.group(1) if m else article_html
    chunk = re.sub(r'<div class="article-metaline[^"]*">.*?</div>', "", chunk, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", chunk)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    ext_url = ""
    for u in _URL_RE.findall(text):
        low = u.lower()
        if any(skip in low for skip in ("ptt.cc", "imgur.com", "i.imgur.com", ".jpg", ".png", ".webp")):
            continue
        ext_url = u.rstrip(".,;)")
        break
    return text[:650], ext_url


def fetch_ptt_board(
    board: str = "Lifeismoney",
    pages: int = 2,
    fetch_body_top_n: int = 20,
    min_push: int = 0,
    deal_only: bool = True,
) -> list[dict]:
    """抓取 PTT 公開看板（預設 Lifeismoney / fastfood / CVS）優惠情報。"""
    cookies = {"over18": "1"}
    url = f"https://www.ptt.cc/bbs/{board}/index.html"
    collected = []
    seen = set()

    for page_idx in range(max(1, pages)):
        resp = _http_get(url, cookies=cookies)
        page_html = resp.text
        for nrec, href, raw_title, dt in _PTT_POST_RE.findall(page_html):
            title = html.unescape(raw_title).strip()
            if title.startswith("Re:") or title.startswith("Fw:"):
                continue
            if any(skip in title for skip in ("[公告]", "[討論]", "[問題]", "[抱怨]", "[心得]")):
                if board != "Lifeismoney" or not any(k in title for k in ("情報", "優惠", "免費", "代碼")):
                    continue
            if deal_only and not any(k in title for k in _DEAL_TITLE_KW):
                continue
            push = _parse_push_score(nrec)
            if push < min_push:
                continue
            full_url = "https://www.ptt.cc" + href
            if full_url in seen:
                continue
            seen.add(full_url)
            collected.append({
                "source_platform": f"PTT {board}",
                "merchant": "",
                "title": title,
                "raw_text": title,
                "price_text": "",
                "orig_price_text": "",
                "discount_pct": None,
                "expiry": "",
                "url": full_url,
                "article_url": full_url,
                "popularity": push,
                "published_at": dt.strip(),
            })

        m_prev = _PTT_PREV_RE.search(page_html)
        if not m_prev or page_idx + 1 >= pages:
            break
        url = "https://www.ptt.cc" + m_prev.group(1)
        time.sleep(0.8)

    # 依熱度排序，幫前 N 篇抓正文細節（條件、效期、原購買連結）
    collected.sort(key=lambda x: x["popularity"], reverse=True)
    for item in collected[:fetch_body_top_n]:
        try:
            art_html = _http_get(item["article_url"], cookies=cookies).text
            snippet, ext_url = _extract_ptt_body(art_html)
            if snippet:
                item["raw_text"] = f"{item['title']}\n{snippet}"
            if ext_url:
                item["url"] = ext_url
            time.sleep(0.4)
        except Exception:
            pass
    return collected


def fetch_pchome_onsale(max_items: int = 40) -> list[dict]:
    """抓取 PChome 24h 官方限時瘋搶 JSON API。"""
    data = _http_get("https://ecapi-cdn.pchome.com.tw/fsapi/cms/onsale").json()
    out = []
    seen = set()
    for slot in data.get("data") or []:
        end_time = slot.get("endTime") or slot.get("date") or ""
        slot_status = slot.get("status") or ""
        for p in slot.get("products") or []:
            pid = p.get("id")
            if not pid or pid in seen:
                continue
            seen.add(pid)
            price_obj = p.get("price") or {}
            onsale = price_obj.get("onsale")
            origin = price_obj.get("origin")
            if not onsale:
                continue
            disc = None
            if origin and origin > onsale:
                disc = round((1 - onsale / origin) * 100, 1)
            expiry = f"限時至 {end_time[:16].replace('T', ' ')}" if end_time else "限時瘋搶"
            out.append({
                "source_platform": "PChome 限時瘋搶",
                "merchant": "PChome 24h",
                "title": (p.get("name") or "").strip(),
                "raw_text": (
                    f"PChome 24h 限時瘋搶（{slot_status}）：{p.get('name', '')}，"
                    f"特價 ${int(onsale)}"
                    + (f"（原價 ${int(origin)}，省 {disc}%）" if disc else "")
                    + f"，{expiry}"
                ),
                "price_text": f"${int(onsale):,}",
                "orig_price_text": f"原價 ${int(origin):,}" if origin and origin > onsale else "",
                "discount_pct": disc,
                "expiry": expiry,
                "url": p.get("url") or f"https://24h.pchome.com.tw/prod/{pid}",
                "popularity": int(disc or 0),
                "published_at": datetime.now().strftime("%m/%d"),
            })
    out.sort(key=lambda x: x["discount_pct"] or 0, reverse=True)
    return out[:max_items]


def fetch_google_news_deals(queries: list[str], max_items: int = 35) -> list[dict]:
    """抓取 Google News 台灣優惠／買一送一／速食／超商／百貨 RSS 情報。"""
    out = []
    seen_titles = set()
    for q in queries:
        rss_url = (
            "https://news.google.com/rss/search?"
            + urllib.parse.urlencode({"q": q, "hl": "zh-TW", "gl": "TW", "ceid": "TW:zh-Hant"})
        )
        try:
            resp = _http_get(rss_url)
            root = ET.fromstring(resp.content)
        except Exception:
            continue
        for item in root.findall(".//item"):
            raw_title = (item.findtext("title") or "").strip()
            if not raw_title:
                continue
            # Google News 標題格式多為「標題 - 媒體名稱」
            parts = raw_title.rsplit(" - ", 1)
            clean_title = parts[0].strip()
            outlet = parts[1].strip() if len(parts) == 2 else "媒體快訊"
            key = re.sub(r"\W+", "", clean_title)[:24]
            if key in seen_titles:
                continue
            seen_titles.add(key)
            link = (item.findtext("link") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()
            out.append({
                "source_platform": f"媒體優惠（{outlet}）",
                "merchant": outlet,
                "title": clean_title,
                "raw_text": f"[{outlet}] {clean_title}（發布：{pub}）",
                "price_text": "",
                "orig_price_text": "",
                "discount_pct": None,
                "expiry": "",
                "url": link,
                "popularity": 10,
                "published_at": pub[:16],
            })
            if len(out) >= max_items:
                return out
        time.sleep(0.5)
    return out


def fetch_price_db_deals(
    db_path: str | Path,
    commission_rates: dict,
    min_gap_pct: float = 12.0,
    max_items: int = 25,
) -> list[dict]:
    """從本機 SQLite 比價資料庫（PChome/momo/Yahoo/ETMall/Shopee）撈取歷史新低與大價差商品。"""
    import compare
    import db as db_mod

    p = Path(db_path)
    if not p.exists():
        demo = p.parent / "demo.db"
        if demo.exists():
            p = demo
        else:
            return []

    obs, _ = db_mod.load(p)
    if obs.empty:
        return []

    # 1. 跨平台同款大價差
    last_run = obs.groupby("keyword")["run_id"].transform("max")
    snap = obs[obs["run_id"] == last_run].copy().rename(columns={"grp": "group"})
    result, _ = compare.analyze(snap, commission_rates)

    out = []
    seen = set()
    if len(result):
        good = result[result["价差%"] >= min_gap_pct].head(max_items)
        for _, r in good.iterrows():
            pf = str(r["最低价平台"]).split(" / ")[0].replace("（同价）", "").strip()
            link = r.get(f"{pf} 链接") or ""
            name = str(r["商品（最低价平台的名称）"])
            lo, hi, gap_pct = int(r["最低价"]), int(r["最高价"]), float(r["价差%"])
            key = (pf, name[:30])
            if key in seen:
                continue
            seen.add(key)
            out.append({
                "source_platform": f"跨平台比價（{pf}）",
                "merchant": pf,
                "title": name,
                "raw_text": (
                    f"{pf} 跨平台比價最低價 ${lo:,}（他站最高 ${hi:,}，價差 {gap_pct:.1f}%，"
                    f"涵蓋 {int(r['上架平台数'])} 平台，關鍵字：{r['关键字']}）"
                ),
                "price_text": f"${lo:,}",
                "orig_price_text": f"他站最高 ${hi:,}",
                "discount_pct": gap_pct,
                "expiry": "即時比價",
                "url": link,
                "popularity": int(gap_pct),
                "published_at": datetime.now().strftime("%m/%d"),
            })

    # 2. 單一平台歷史新低降價
    o = obs.sort_values("scraped_at")
    g = o.groupby(["platform", "item_id"])
    agg = g.agg(
        name=("name", "last"),
        url=("url", "last"),
        now=("price", "last"),
        low=("price", "min"),
        high=("price", "max"),
        times=("price", "size"),
    ).reset_index()
    prev = g["price"].apply(lambda s: s.iloc[-2] if len(s) > 1 else None).reset_index(name="prev")
    agg = agg.merge(prev, on=["platform", "item_id"])
    drops = agg[agg["prev"].notna() & (agg["now"] < agg["prev"]) & (agg["now"] <= agg["low"]) & (agg["times"] > 1)].copy()
    if len(drops):
        drops["drop_pct"] = ((drops["prev"] - drops["now"]) / drops["prev"] * 100).round(1)
        drops = drops.sort_values("drop_pct", ascending=False).head(max_items)
        for _, r in drops.iterrows():
            pf = str(r["platform"])
            name = str(r["name"])
            key = (pf, name[:30])
            if key in seen:
                continue
            seen.add(key)
            now_p, prev_p, drop_pct = int(r["now"]), int(r["prev"]), float(r["drop_pct"])
            out.append({
                "source_platform": f"歷史新低（{pf}）",
                "merchant": pf,
                "title": name,
                "raw_text": f"{pf} 創追蹤歷史新低！現價 ${now_p:,}（上次 ${prev_p:,}，降幅 {drop_pct:.1f}%）",
                "price_text": f"${now_p:,}",
                "orig_price_text": f"前次 ${prev_p:,}",
                "discount_pct": drop_pct,
                "expiry": "歷史新低",
                "url": str(r["url"] or ""),
                "popularity": int(drop_pct) + 20,
                "published_at": datetime.now().strftime("%m/%d"),
            })

    return out[:max_items]


def fetch_inbox_deals(path: str | Path) -> list[dict]:
    """讀取手動貼入的 Threads（脆）／LINE 省錢群情報收件匣（以空行或 --- 分隔每則）。"""
    p = Path(path)
    if not p.exists():
        return []
    text = p.read_text(encoding="utf-8").strip()
    if not text:
        return []
    blocks = re.split(r"\n\s*---+\s*\n|\n{2,}", text)
    out = []
    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip() and not ln.strip().startswith("#")]
        if not lines:
            continue
        joined = "\n".join(lines)
        urls = _URL_RE.findall(joined)
        out.append({
            "source_platform": "社群收件匣（Threads/LINE）",
            "merchant": "",
            "title": lines[0][:80],
            "raw_text": joined[:800],
            "price_text": "",
            "orig_price_text": "",
            "discount_pct": None,
            "expiry": "",
            "url": urls[0].rstrip(".,;)") if urls else "",
            "popularity": 50,
            "published_at": datetime.now().strftime("%m/%d"),
        })
    return out


def collect_all_deals(
    cfg: dict,
    base_dir: Path,
    db_path: Path,
    only_sources: list[str] | None = None,
) -> tuple[list[dict], dict[str, int]]:
    """執行所有已啟用的多平台情報抓取器，回傳 (合併後清單, 各來源筆數統計)。"""
    ds = cfg.get("deal_sources") or {}
    allow = {s.lower() for s in only_sources} if only_sources else None

    def want(key: str) -> bool:
        if allow is not None and key not in allow:
            return False
        return bool((ds.get(key) or {}).get("enabled", False))

    all_items: list[dict] = []
    stats: dict[str, int] = {}

    def run_source(label: str, fn):
        try:
            got = fn()
            stats[label] = len(got)
            print(f"  [{label}] {len(got)} 則")
            all_items.extend(got)
        except Exception as e:
            stats[label] = 0
            print(f"  [{label}] 抓取失敗：{e}")

    if want("ptt_lifeismoney"):
        c = ds["ptt_lifeismoney"]
        run_source(
            "PTT 省錢板",
            lambda: fetch_ptt_board(
                "Lifeismoney",
                pages=int(c.get("pages", 3)),
                fetch_body_top_n=int(c.get("fetch_body_top_n", 25)),
                min_push=int(c.get("min_push", 5)),
            ),
        )
    if want("ptt_fastfood"):
        c = ds["ptt_fastfood"]
        run_source(
            "PTT 速食板",
            lambda: fetch_ptt_board(
                "fastfood",
                pages=int(c.get("pages", 2)),
                fetch_body_top_n=int(c.get("fetch_body_top_n", 8)),
                min_push=0,
            ),
        )
    if want("ptt_cvs"):
        c = ds["ptt_cvs"]
        run_source(
            "PTT 超商板",
            lambda: fetch_ptt_board(
                "CVS",
                pages=int(c.get("pages", 2)),
                fetch_body_top_n=int(c.get("fetch_body_top_n", 8)),
                min_push=0,
            ),
        )
    if want("pchome_onsale"):
        c = ds["pchome_onsale"]
        run_source(
            "PChome 限時瘋搶",
            lambda: fetch_pchome_onsale(max_items=int(c.get("max_items", 45))),
        )
    if want("google_news_tw"):
        c = ds["google_news_tw"]
        run_source(
            "台灣媒體優惠快訊",
            lambda: fetch_google_news_deals(
                c.get("queries") or ["買一送一 優惠 when:2d"],
                max_items=int(c.get("max_items", 40)),
            ),
        )
    if want("price_db_drops"):
        c = ds["price_db_drops"]
        run_source(
            "電商比價低價庫",
            lambda: fetch_price_db_deals(
                db_path,
                cfg.get("commission_rates") or {},
                min_gap_pct=float(c.get("min_gap_pct", 12.0)),
                max_items=int(c.get("max_items", 25)),
            ),
        )
    if want("inbox"):
        c = ds["inbox"]
        inbox_path = base_dir / (c.get("path") or "data/inbox.txt")
        run_source("社群收件匣", lambda: fetch_inbox_deals(inbox_path))

    # URL + 標題去重
    deduped = []
    seen = set()
    for it in all_items:
        norm_t = re.sub(r"\W+", "", (it.get("title") or "")).lower()[:28]
        key = it.get("url") or norm_t
        if key in seen or norm_t in seen:
            continue
        seen.add(key)
        if norm_t:
            seen.add(norm_t)
        deduped.append(it)

    return deduped, stats
