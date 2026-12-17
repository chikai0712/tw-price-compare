"""
台湾电商比价 + 联盟佣金分析

用法：
    python compare.py 氣炸鍋 "Dyson V12" --pages 2
    python compare.py 氣炸鍋 --platforms pchome momo      # 只抓部分平台

输出：output/比价_<日期时间>.xlsx（三张表：比价结果 / 全部商品 / 说明）
提示：关键字请用繁体中文（台湾平台的商品名都是繁体）。
"""
import argparse
import json
import re
import unicodedata
from collections import defaultdict
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

import scrapers

HERE = Path(__file__).parent
PLATFORMS = ["PChome", "momo", "Yahoo", "ETMall", "Shopee"]


# ================================================================ 抓取
def fetch_all(keyword, pages, cfg, only=None):
    jobs = {
        "PChome": lambda: scrapers.search_pchome(keyword, pages),
        "momo": lambda: scrapers.search_momo(keyword, pages),
        "Yahoo": lambda: scrapers.search_yahoo(keyword, pages),
        "ETMall": lambda: scrapers.search_etmall(keyword, pages),
        "Shopee": lambda: scrapers.search_shopee(
            keyword, cfg["shopee"].get("app_id"), cfg["shopee"].get("secret"), pages),
    }
    rows = []
    for name, fn in jobs.items():
        if only and name.lower() not in only:
            continue
        try:
            got = fn()
            print(f"  [{name}] {len(got)} 笔")
            rows += got
        except Exception as e:  # 单一平台失败不影响其他平台
            print(f"  [{name}] 失败：{e}")
    for r in rows:
        r["keyword"] = keyword
    return rows


# ================================================================ 同款商品比对
_UNIT = re.compile(r"^\d+(\.\d+)?(l|ml|w|v|cm|mm|kg|g|入|件|吋|人|年|個|组|組)$")
_MODEL = re.compile(r"[a-z]{1,6}[-_]?\d{2,6}[a-z0-9]*(?:[-_][a-z0-9]+)?")
_NOISE = re.compile(r"(官方旗艦館|旗艦店|官方|公司貨|原廠|保固|免運|限時|特價|現貨|贈品?|送.{0,12}|\d+年)")


def normalize(name):
    s = unicodedata.normalize("NFKC", name).lower()
    s = re.sub(r"[【】\[\]（）()「」|｜/／,，+＋!！~～★☆]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def model_codes(name):
    """抽型号，例如 AF-205 -> af205、V12 slim -> v12。排除 7L / 1000W 这类规格。"""
    codes = set()
    for m in _MODEL.findall(normalize(name)):
        c = re.sub(r"[-_]", "", m)
        if len(c) >= 3 and not _UNIT.match(c) and re.search(r"\d", c):
            codes.add(c)
    return codes


_CAP = re.compile(r"(\d+(?:\.\d+)?)\s*(?:l|公升)(?![a-z])")


def capacity(name):
    """容量规格，例如 6.5L / 5公升 -> {'6.5'}；用来避免把 4.5L 和 6.5L 当成同款"""
    return {str(float(x)) for x in _CAP.findall(normalize(name))}


def title_sim(a, b):
    a, b = _NOISE.sub(" ", normalize(a)), _NOISE.sub(" ", normalize(b))
    return SequenceMatcher(None, a, b).ratio()


def group_products(df, sim_threshold=0.80, max_price_ratio=2.5):
    """
    把不同平台的「同一款商品」分到同一组：
      1) 型号相同，且价格差不超过 max_price_ratio 倍（避免把配件/耗材当成主机）
      2) 没有型号时，用商品名相似度 >= sim_threshold
    """
    n = len(df)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    names, prices, plats = df["name"].tolist(), df["price"].tolist(), df["platform"].tolist()
    codes = [model_codes(x) for x in names]

    by_code = defaultdict(list)
    for i, cs in enumerate(codes):
        for c in cs:
            by_code[c].append(i)
    for idx in by_code.values():
        for a in idx:
            for b in idx:
                if a < b and plats[a] != plats[b] and prices[a] and prices[b]:
                    if max(prices[a], prices[b]) / min(prices[a], prices[b]) <= max_price_ratio:
                        parent[find(a)] = find(b)

    caps = [capacity(x) for x in names]
    for a in range(n):
        if codes[a]:
            continue
        for b in range(a + 1, n):
            if plats[a] == plats[b] or codes[b]:
                continue
            if caps[a] and caps[b] and caps[a] != caps[b]:
                continue
            if title_sim(names[a], names[b]) >= sim_threshold:
                parent[find(a)] = find(b)

    df = df.copy()
    df["model"] = [", ".join(sorted(c)) for c in codes]
    df["group"] = [find(i) for i in range(n)]
    return df


# ================================================================ 价差 + 佣金分析
def analyze(df, rates):
    df = df.copy()

    def rate(row):
        r = row.get("commission_rate")
        if pd.notna(r) and r:
            return r / 100 if r > 1 else r
        return rates.get(row["platform"], 0)

    df["commission_rate"] = df.apply(rate, axis=1)
    df["est_commission"] = (df["price"] * df["commission_rate"]).round(1)

    out = []
    for gid, g in df.groupby("group"):
        if g["platform"].nunique() < 2:
            continue
        best = g.loc[g.groupby("platform")["price"].idxmin()]   # 每个平台取最低价那一笔
        cheapest = best.loc[best["price"].idxmin()]
        top_comm = best.loc[best["est_commission"].idxmax()]
        lo, hi = best["price"].min(), best["price"].max()
        if hi == lo:   # 各平台同价：推荐佣金最高的
            cheapest = top_comm
        rec = {
            "_group": gid,
            "关键字": cheapest["keyword"],
            "商品（最低价平台的名称）": cheapest["name"],
            "型号": cheapest["model"],
            "上架平台数": len(best),
            "最低价": lo,
            "最低价平台": " / ".join(best.loc[best["price"] == lo, "platform"]) +
                         ("（同价）" if (best["price"] == lo).sum() > 1 else ""),
            "最高价": hi,
            "价差": hi - lo,
            "价差%": round((hi - lo) / lo * 100, 1),
            "最低价平台预估佣金": cheapest["est_commission"],
            "佣金最高平台": top_comm["platform"],
            "佣金最高金额": top_comm["est_commission"],
            "推荐导流": cheapest["platform"] if cheapest["platform"] == top_comm["platform"]
                        else f"{cheapest['platform']}（最便宜）/ {top_comm['platform']}（佣金高）",
        }
        for p in PLATFORMS:
            row = best[best["platform"] == p]
            rec[f"{p} 价格"] = row["price"].iloc[0] if len(row) else None
            rec[f"{p} 链接"] = row["url"].iloc[0] if len(row) else None
        out.append(rec)

    res = pd.DataFrame(out)
    if len(res):
        res = res.sort_values(["价差%", "上架平台数"], ascending=False).reset_index(drop=True)
    return res, df


# ================================================================ 输出 Excel
def to_excel(result, raw, path, rates):
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    raw_cols = ["keyword", "platform", "name", "model", "price", "list_price", "rating", "reviews",
                "sales_text", "commission_rate", "est_commission", "group", "is_ad", "url"]
    raw = raw[[c for c in raw_cols if c in raw.columns]].sort_values(["group", "price"])

    notes = pd.DataFrame({"说明": [
        f"生成时间：{datetime.now():%Y-%m-%d %H:%M}",
        "价差% = (最高价 - 最低价) / 最低价。价差越大，越适合写「XX 哪里买最便宜」比价文章。",
        "预估佣金 = 售价 × 佣金率。虾皮佣金率来自联盟 API；其他平台使用 config.json 中的费率。",
        f"目前 config.json 中的费率：{json.dumps(rates, ensure_ascii=False)}",
        "⚠ 费率为示例占位值，请改成你在各平台联盟后台看到的实际分类费率。",
        "同款比对：先比型号（如 AF-205），没有型号再比商品名相似度；建议人工抽查后再发布。",
        "价格为抓取当下的搜索页价格，不含折价券、会员价、信用卡回馈。",
    ]})

    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        result.drop(columns=["_group"], errors="ignore").to_excel(xw, sheet_name="比价结果", index=False)
        raw.to_excel(xw, sheet_name="全部商品", index=False)
        notes.to_excel(xw, sheet_name="说明", index=False)

        head = PatternFill("solid", fgColor="1F4E78")
        for ws in xw.book.worksheets:
            for c in ws[1]:
                c.font, c.fill = Font(bold=True, color="FFFFFF"), head
                c.alignment = Alignment(wrap_text=True, vertical="center")
            ws.freeze_panes = "A2"
            for col in ws.columns:
                letter = get_column_letter(col[0].column)
                title = str(col[0].value or "")
                width = 60 if ("商品" in title or title == "name" or title == "说明") else \
                        14 if ("链接" in title or title == "url") else max(10, min(18, len(title) * 2 + 2))
                ws.column_dimensions[letter].width = width
                if "链接" in title or title == "url":
                    for c in col[1:]:
                        if c.value:
                            c.hyperlink, c.value, c.style = c.value, "打开", "Hyperlink"
        ws = xw.book["比价结果"]
        hi = PatternFill("solid", fgColor="FCE4D6")
        for row in ws.iter_rows(min_row=2):
            for c in row:
                if ws.cell(1, c.column).value == "价差%" and (c.value or 0) >= 15:
                    c.fill = hi


# ================================================================ 流程
def prepare(rows, no_ads=False):
    """清洗 + 去重 + 分组；rows 为空时返回 None"""
    if not rows:
        return None
    df = pd.DataFrame(rows)
    if "commission_rate" not in df.columns:
        df["commission_rate"] = None
    df = df[df["price"].notna() & (df["price"] > 0)]
    if no_ads:
        df = df[~df["is_ad"].astype(bool)]
    # momo 的广告位和自然排序会出现同一个商品，去重
    df = df.drop_duplicates(["keyword", "platform", "item_id"]).reset_index(drop=True)
    parts = []
    for kw, sub in df.groupby("keyword", sort=False):   # 各关键字分开比对
        g = group_products(sub.reset_index(drop=True))
        g["group"] = kw + "#" + g["group"].astype(str)
        parts.append(g)
    return pd.concat(parts, ignore_index=True)


def read_keywords(args):
    kws = list(args.keywords)
    if args.keywords_file:
        for line in Path(args.keywords_file).read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if line:
                kws.append(line)
    return list(dict.fromkeys(kws))


# ================================================================ main
def main():
    import db

    ap = argparse.ArgumentParser(description="台湾电商比价 + 联盟佣金分析")
    ap.add_argument("keywords", nargs="*", help="搜索关键字（繁体）")
    ap.add_argument("--keywords-file", help="关键字清单文件，一行一个（定时执行用 keywords.txt）")
    ap.add_argument("--pages", type=int, default=1, help="每个平台抓几页（默认 1）")
    ap.add_argument("--platforms", nargs="*", help="只抓这些平台：pchome momo yahoo etmall shopee")
    ap.add_argument("--no-ads", action="store_true", help="排除广告商品")
    ap.add_argument("--excel", action="store_true", help="另外输出 Excel 到 output/")
    ap.add_argument("--db", default=str(db.DB_PATH), help="SQLite 路径（默认 data/prices.db）")
    ap.add_argument("--config", default=str(HERE / "config.json"), help="配置文件路径")
    args = ap.parse_args()

    keywords = read_keywords(args)
    if not keywords:
        ap.error("请给关键字，或用 --keywords-file keywords.txt")
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    only = [p.lower() for p in args.platforms] if args.platforms else None

    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] 开始抓取 {len(keywords)} 个关键字")
    rows = []
    for kw in keywords:
        print(f"抓取：{kw}")
        rows += fetch_all(kw, args.pages, cfg, only)
    df = prepare(rows, args.no_ads)
    if df is None or df.empty:
        print("没有抓到任何商品，本次不写入数据库。")
        raise SystemExit(1)

    result, raw = analyze(df, cfg["commission_rates"])
    run_id = db.save_run(raw, keywords, args.db)
    print(f"\n共 {len(df)} 笔商品，比对出 {len(result)} 组跨平台同款；已写入数据库（run #{run_id}）")

    if len(result):
        cols = ["商品（最低价平台的名称）", "最低价", "最低价平台", "最高价", "价差%"]
        with pd.option_context("display.max_colwidth", 40, "display.width", 200):
            print(result[cols].head(10).to_string(index=False))

    if args.excel:
        outdir = HERE / "output"
        outdir.mkdir(exist_ok=True)
        path = outdir / f"比价_{datetime.now():%Y%m%d_%H%M}.xlsx"
        to_excel(result, raw, path, cfg["commission_rates"])
        print(f"Excel：{path}")


if __name__ == "__main__":
    main()
