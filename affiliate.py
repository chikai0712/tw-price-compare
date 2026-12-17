"""聯盟分潤連結自動轉鏈器。

依據 config.json 的 affiliate 欄位，把各電商平台的原始商品網址套用成聯盟追蹤網址。
支援佔位符：
  - {url}         原始網址
  - {url_encoded} URL 編碼後的網址（聯盟網 Affiliates.One / 通路王 iChannels 常用）

未設定對應平台模板時，安全保留原始網址。
"""
from __future__ import annotations

import urllib.parse

DOMAIN_MAP = (
    ("pchome.com.tw", "pchome"),
    ("momoshop.com.tw", "momo"),
    ("buy.yahoo.com", "yahoo"),
    ("etmall.com.tw", "etmall"),
    ("coupang.com", "coupang"),
)


def detect_affiliate_key(url: str) -> str | None:
    if not url:
        return None
    host = urllib.parse.urlparse(url).netloc.lower()
    for suffix, key in DOMAIN_MAP:
        if suffix in host:
            return key
    return None


def to_affiliate_url(url: str, affiliate_cfg: dict | None) -> tuple[str, bool]:
    """回傳 (轉換後網址, 是否已套用分潤模板)。"""
    if not url or not affiliate_cfg:
        return url or "", False
    # 蝦皮聯盟 API 的 offerLink 本身已帶追蹤碼（s.shopee.tw / shope.ee）
    host = urllib.parse.urlparse(url).netloc.lower()
    if any(k in host for k in ("s.shopee.tw", "shope.ee", "affiliates.one", "vbtrax.com", "igamebuy")):
        return url, True

    key = detect_affiliate_key(url)
    template = ""
    if key:
        template = (affiliate_cfg.get(key) or "").strip()
    if not template:
        template = (affiliate_cfg.get("default") or "").strip()
    if not template:
        return url, False

    encoded = urllib.parse.quote(url, safe="")
    rewritten = template.replace("{url_encoded}", encoded).replace("{url}", url)
    return rewritten, rewritten != url
