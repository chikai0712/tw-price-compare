"""
台湾电商平台搜索抓取模块
每个函数都返回统一格式的 list[dict]：
    platform, item_id, name, price, list_price, rating, reviews, sales_text, url, image, is_ad, commission_rate
"""
import hashlib
import json
import re
import time
import urllib.parse

import requests

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "zh-TW,zh;q=0.9"}
TIMEOUT = 20


def _num(v):
    """'$$1,480' / '4111.0' / 891 -> float；无法解析返回 None"""
    if v is None:
        return None
    s = re.sub(r"[^\d.]", "", str(v))
    try:
        return float(s) if s else None
    except ValueError:
        return None


def _get(url, **kw):
    r = requests.get(url, headers=HEADERS, timeout=TIMEOUT, **kw)
    r.raise_for_status()
    return r


# ---------------------------------------------------------------- PChome 24h
def search_pchome(keyword, pages=1, page_size=20):
    out = []
    for page in range(1, pages + 1):
        url = ("https://ecshweb.pchome.com.tw/search/v4.3/all/results?"
               + urllib.parse.urlencode({"q": keyword, "page": page, "pageCount": page_size}))
        data = _get(url).json()
        out += parse_pchome(data)
        if page >= int(data.get("TotalPage") or 1):
            break
        time.sleep(1.5)
    return out


def parse_pchome(data):
    rows = []
    for p in data.get("Prods") or []:
        pid = p.get("Id")
        rows.append({
            "platform": "PChome",
            "item_id": pid,
            "name": p.get("Name", "").strip(),
            "price": _num(p.get("Price")),
            "list_price": _num(p.get("OriginPrice")),
            "rating": p.get("ratingValue"),
            "reviews": p.get("reviewCount"),
            "sales_text": "",
            "url": f"https://24h.pchome.com.tw/prod/{pid}",
            "image": "https://cs-a.ecimg.tw" + (p.get("PicB") or ""),
            "is_ad": False,
        })
    return rows


# ---------------------------------------------------------------- momo
# momo 搜索页是 Next.js (App Router)，商品数据藏在 self.__next_f.push([1,"..."]) 里
_NEXT_F = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)')


def search_momo(keyword, pages=1):
    out = []
    for page in range(1, pages + 1):
        url = ("https://www.momoshop.com.tw/search/"
               + urllib.parse.quote(keyword)
               + "?" + urllib.parse.urlencode({"curPage": page}))
        out += parse_momo(_get(url).text)
        time.sleep(1.5)
    return out


def _extract_json_array(text, key):
    """在大字符串里找到 "key":[ ... ] 并完整解析这个数组"""
    i = text.find(f'"{key}":[')
    if i < 0:
        return []
    start = text.index("[", i)
    arr, _ = json.JSONDecoder().raw_decode(text[start:])
    return arr


def parse_momo(html):
    buf = "".join(json.loads('"' + m + '"') for m in _NEXT_F.findall(html))
    rows = []
    for g in _extract_json_array(buf, "goodsInfoList"):
        code = g.get("goodsCode") or g.get("goodsId") or str((g.get("action") or {}).get("actionValue") or "")
        rating = _num(g.get("rating"))
        rows.append({
            "platform": "momo",
            "item_id": code,
            "name": (g.get("goodsName") or "").strip(),
            "price": _num(g.get("SALE_PRICE") or g.get("goodsPrice")),
            "list_price": _num(g.get("goodsPriceOri")),
            "rating": rating,
            "reviews": int(_num(g.get("ratingTimes")) or 0),
            "sales_text": (g.get("totalSalesInfo") or {}).get("text", ""),
            "url": f"https://www.momoshop.com.tw/goods/GoodsDetail.jsp?i_code={code}",
            "image": g.get("imgUrl", ""),
            "is_ad": bool(g.get("isAdGoods")) and str(g.get("isAdGoods")) not in ("0", "false", "N"),
        })
    return rows


# ---------------------------------------------------------------- Yahoo 购物中心
_ISOREDUX = re.compile(r'<script[^>]*id="isoredux-data"[^>]*>(.*?)</script>', re.S)


def search_yahoo(keyword, pages=1):
    out = []
    for page in range(1, pages + 1):
        url = ("https://tw.buy.yahoo.com/search/product?"
               + urllib.parse.urlencode({"p": keyword, "pg": page}))
        out += parse_yahoo(_get(url).text)
        time.sleep(1.5)
    return out


def parse_yahoo(html):
    m = _ISOREDUX.search(html)
    if not m:
        return []
    data = json.loads(m.group(1))
    hits = (((data.get("search") or {}).get("ecsearch") or {}).get("hits")) or []
    rows = []
    for h in hits:
        rows.append({
            "platform": "Yahoo",
            "item_id": h.get("ec_productno") or (re.findall(r"(\d+)(?:\.html)?$", h.get("ec_item_url") or "") or [None])[0],
            "name": (h.get("ec_title") or "").strip(),
            "price": _num(h.get("ec_price")),
            "list_price": _num(h.get("ec_listprice")),
            "rating": _num(h.get("ec_global_rating")),
            "reviews": int(_num(h.get("ec_rating_count")) or 0),
            "sales_text": h.get("ec_storename", ""),
            "url": h.get("ec_item_url") or (h.get("pres_data") or {}).get("producturl", ""),
            "image": h.get("ec_image", ""),
            "is_ad": False,
        })
    return rows


# ---------------------------------------------------------------- ETMall 東森購物
def search_etmall(keyword, pages=1):
    out = []
    for page in range(pages):
        url = ("https://www.etmall.com.tw/Search/Get?"
               + urllib.parse.urlencode({"Keyword": keyword, "Page": page}))
        data = _get(url).json()
        got = parse_etmall(data)
        out += got
        total_pages = int(((data.get("SearchProductResult") or {}).get("totalPages")) or 1)
        if page + 1 >= total_pages or not got:
            break
        time.sleep(1.5)
    return out


def parse_etmall(data):
    prods = ((data.get("SearchProductResult") or {}).get("products")) or []
    rows = []
    for p in prods:
        pid = p.get("id")
        if pid is None:
            continue
        link = p.get("pageLink") or f"/i/{pid}"
        if link.startswith("/"):
            link = "https://www.etmall.com.tw" + link
        img = p.get("imageUrl") or ""
        if img.startswith("//"):
            img = "https:" + img
        rows.append({
            "platform": "ETMall",
            "item_id": str(pid),
            "name": (p.get("title") or "").strip(),
            "price": _num(p.get("finalPrice")),
            "list_price": _num(p.get("marketingPrice")),
            "rating": None,
            "reviews": None,
            "sales_text": " / ".join(p.get("productTags") or []),
            "url": link,
            "image": img,
            "is_ad": bool(p.get("advertisementId")),
        })
    return rows


# ---------------------------------------------------------------- 虾皮（联盟官方 API）
# 虾皮反爬严格，不建议直接爬页面。申请「蝦皮分潤計畫」后在后台拿 AppID / Secret：
# https://affiliate.shopee.tw/
SHOPEE_ENDPOINT = "https://open-api.affiliate.shopee.tw/graphql"
SHOPEE_QUERY = """
query($keyword: String, $page: Int, $limit: Int) {
  productOfferV2(keyword: $keyword, page: $page, limit: $limit, sortType: 2) {
    nodes {
      itemId productName price priceMin priceMax
      commissionRate sales ratingStar shopName
      imageUrl productLink offerLink
    }
    pageInfo { page limit hasNextPage }
  }
}"""


def search_shopee(keyword, app_id, secret, pages=1, limit=20):
    if not app_id or not secret:
        print("  [Shopee] 未设置 AppID/Secret，跳过（见 config.json）")
        return []
    out = []
    for page in range(1, pages + 1):
        payload = json.dumps({"query": SHOPEE_QUERY,
                              "variables": {"keyword": keyword, "page": page, "limit": limit}},
                             separators=(",", ":"))
        ts = str(int(time.time()))
        sign = hashlib.sha256((app_id + ts + payload + secret).encode()).hexdigest()
        r = requests.post(SHOPEE_ENDPOINT, data=payload, timeout=TIMEOUT, headers={
            "Content-Type": "application/json",
            "Authorization": f"SHA256 Credential={app_id}, Timestamp={ts}, Signature={sign}",
        })
        r.raise_for_status()
        body = r.json()
        if body.get("errors"):
            raise RuntimeError(body["errors"])
        out += parse_shopee(body)
        if not body["data"]["productOfferV2"]["pageInfo"].get("hasNextPage"):
            break
        time.sleep(1)
    return out


def parse_shopee(body):
    rows = []
    for n in body["data"]["productOfferV2"]["nodes"]:
        rows.append({
            "platform": "Shopee",
            "item_id": str(n.get("itemId")),
            "name": (n.get("productName") or "").strip(),
            "price": _num(n.get("priceMin") or n.get("price")),
            "list_price": _num(n.get("priceMax")),
            "rating": _num(n.get("ratingStar")),
            "reviews": None,
            "sales_text": f"已售 {n.get('sales')}",
            "url": n.get("offerLink") or n.get("productLink"),   # offerLink 已带你的联盟追踪
            "image": n.get("imageUrl", ""),
            "is_ad": False,
            "commission_rate": _num(n.get("commissionRate")),     # 虾皮 API 直接给实际佣金率
        })
    return rows
