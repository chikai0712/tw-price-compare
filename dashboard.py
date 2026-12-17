"""
比价分析看板（自己选品用）
启动：streamlit run dashboard.py   → 浏览器打开 http://localhost:8501
数据来源：data/prices.db（compare.py 每次执行都会写入）
"""
import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

import compare
import db

HERE = Path(__file__).parent
# 颜色跟着平台走，不随筛选改变
PLATFORM_COLORS = {
    "PChome": "#2a78d6",
    "momo": "#eb6834",
    "Yahoo": "#1baf7a",
    "ETMall": "#d9387a",
    "Shopee": "#eda100",
}
PLATFORMS = list(PLATFORM_COLORS)

st.set_page_config(page_title="台湾电商比价看板", layout="wide")


@st.cache_data(ttl=60)
def load_data(db_path):
    obs, runs = db.load(db_path)
    return obs, runs


def latest_snapshot(obs):
    """每个关键字取最近一次抓取的数据"""
    last = obs.groupby("keyword")["run_id"].transform("max")
    return obs[obs["run_id"] == last].copy()


def item_changes(obs):
    """每个商品：最新价 vs 上一次价格、历史最低/最高"""
    o = obs.sort_values("scraped_at")
    g = o.groupby(["platform", "item_id"])
    out = g.agg(name=("name", "last"), keyword=("keyword", "last"), url=("url", "last"),
                now=("price", "last"), last_seen=("scraped_at", "last"),
                low=("price", "min"), high=("price", "max"), times=("price", "size")).reset_index()
    prev = g["price"].apply(lambda s: s.iloc[-2] if len(s) > 1 else None).reset_index(name="prev")
    out = out.merge(prev, on=["platform", "item_id"])
    out["prev"] = pd.to_numeric(out["prev"], errors="coerce")
    out["变动"] = out["now"] - out["prev"]
    out["变动%"] = (out["变动"] / out["prev"] * 100).round(1)
    out["历史新低"] = (out["now"] <= out["low"]) & (out["times"] > 1) & (out["变动"] < 0)
    return out


# ------------------------------------------------------------------ 侧边栏
st.sidebar.title("筛选")
DEMO = HERE / "data" / "demo.db"
default_db = db.DB_PATH if db.DB_PATH.exists() or not DEMO.exists() else DEMO
db_path = st.sidebar.text_input("数据库", str(default_db))
is_demo = Path(db_path).name == "demo.db"
obs, runs = load_data(db_path)

if obs.empty:
    st.title("台湾电商比价看板")
    st.info("数据库还没有数据。先执行一次：\n\n`python compare.py --keywords-file keywords.txt`")
    st.stop()

cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
keywords = sorted(obs["keyword"].dropna().unique())
sel_kw = st.sidebar.multiselect("关键字", keywords, default=keywords)
sel_pf = st.sidebar.multiselect("平台", PLATFORMS, default=PLATFORMS)
min_gap = st.sidebar.slider("价差% 至少", 0, 50, 0)
no_ads = st.sidebar.checkbox("排除广告商品", value=False)
if st.sidebar.button("重新读取数据"):
    st.cache_data.clear()
    st.rerun()

obs = obs[obs["keyword"].isin(sel_kw) & obs["platform"].isin(sel_pf)]
if no_ads:
    obs = obs[obs["is_ad"] == 0]
if obs.empty:
    st.warning("筛选后没有数据")
    st.stop()

snap = latest_snapshot(obs).rename(columns={"grp": "group"})
result, _ = compare.analyze(snap, cfg["commission_rates"])
if len(result):
    result = result[result["价差%"] >= min_gap].reset_index(drop=True)
changes = item_changes(obs)

# ------------------------------------------------------------------ 标题 + 指标
st.title("台湾电商比价看板")
if is_demo:
    st.warning("目前显示的是**示范数据**：最后一天是 2026-11-21 实际抓到的价格，前 6 天是模拟的。"
               "执行 `bash setup_mac.sh` 开始真正抓取后，会自动改用 data/prices.db。")
st.caption(f"最近抓取：{runs['started_at'].max():%Y-%m-%d %H:%M}　·　累计抓取 {len(runs)} 次　·　"
           f"佣金率来自 config.json（示例值请改成联盟后台的实际费率）")

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("最新一次商品数", f"{len(snap):,}")
c2.metric("跨平台同款", f"{len(result):,} 组")
c3.metric("价差 ≥ 15%", f"{int((result['价差%'] >= 15).sum()) if len(result) else 0} 组")
c4.metric("本次降价商品", f"{int((changes['变动'] < 0).sum())}")
c5.metric("创历史新低", f"{int(changes['历史新低'].sum())}")

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "价差排行", "价格走势", "降价 / 涨价", "哪个平台最常最便宜", "📰 每日懒人包",
])

# ------------------------------------------------------------------ 1. 价差排行
with tab1:
    if result.empty:
        st.info("最新一次抓取没有比对出跨平台同款（或被筛选条件排除）。")
    else:
        show = ["关键字", "商品（最低价平台的名称）", "型号", "上架平台数", "最低价", "最低价平台",
                "最高价", "价差", "价差%", "最低价平台预估佣金", "推荐导流"]
        link_cols = [f"{p} 链接" for p in PLATFORMS if f"{p} 链接" in result and result[f"{p} 链接"].notna().any()]
        price_cols = [f"{p} 价格" for p in PLATFORMS if f"{p} 价格" in result and result[f"{p} 价格"].notna().any()]
        st.dataframe(
            result[show + price_cols + link_cols], hide_index=True, use_container_width=True, height=min(560, 38 + 35 * len(result)),
            column_config={
                "价差%": st.column_config.ProgressColumn("价差%", format="%.1f%%", min_value=0,
                                                         max_value=max(30.0, float(result["价差%"].max()))),
                "最低价": st.column_config.NumberColumn(format="$%d"),
                "最高价": st.column_config.NumberColumn(format="$%d"),
                "价差": st.column_config.NumberColumn(format="$%d"),
                "最低价平台预估佣金": st.column_config.NumberColumn(format="$%.0f"),
                **{c: st.column_config.NumberColumn(format="$%d") for c in price_cols},
                **{c: st.column_config.LinkColumn(c, display_text="打开") for c in link_cols},
            })
        st.download_button("下载 CSV", result.to_csv(index=False).encode("utf-8-sig"),
                           "价差排行.csv", "text/csv")

# ------------------------------------------------------------------ 2. 价格走势
with tab2:
    if result.empty:
        st.info("需要有跨平台同款才能比较走势。")
    else:
        labels = {i: f"{r['商品（最低价平台的名称）'][:50]}（{r['型号'] or '无型号'}）" for i, r in result.iterrows()}
        pick = st.selectbox("选择商品", list(labels), format_func=labels.get)
        row = result.loc[pick]
        items = snap.loc[snap["group"] == row["_group"], ["platform", "item_id"]]
        hist = obs.merge(items, on=["platform", "item_id"])
        # 同一平台有多个 SKU（如不同颜色）时取最低价
        line = hist.groupby(["scraped_at", "platform"], as_index=False)["price"].min()

        domain = [p for p in PLATFORMS if p in line["platform"].unique()]
        color = alt.Color("platform:N", title="平台",
                          scale=alt.Scale(domain=domain, range=[PLATFORM_COLORS[p] for p in domain]))
        base = alt.Chart(line).encode(
            x=alt.X("scraped_at:T", title=None, axis=alt.Axis(format="%m/%d", tickCount="day", labelOverlap=True, grid=False)),
            y=alt.Y("price:Q", title="价格（NT$）", scale=alt.Scale(zero=False),
                    axis=alt.Axis(format=",.0f", gridColor="#e6e5e1")),
            color=color,
            tooltip=[alt.Tooltip("scraped_at:T", title="时间", format="%Y-%m-%d %H:%M"),
                     alt.Tooltip("platform:N", title="平台"),
                     alt.Tooltip("price:Q", title="价格", format="$,.0f")])
        chart = (base.mark_line(strokeWidth=2) + base.mark_point(size=64, filled=True)).properties(height=380)
        st.altair_chart(chart.configure_view(strokeWidth=0), use_container_width=True)

        summ = (hist.sort_values("scraped_at").groupby("platform")
                .agg(目前价格=("price", "last"), 历史最低=("price", "min"), 历史最高=("price", "max"),
                     记录次数=("price", "size"), 链接=("url", "last")).reset_index())
        summ["是否历史最低"] = summ["目前价格"] <= summ["历史最低"]
        st.dataframe(summ, hide_index=True, use_container_width=True, column_config={
            "链接": st.column_config.LinkColumn(display_text="打开"),
            **{c: st.column_config.NumberColumn(format="$%d") for c in ["目前价格", "历史最低", "历史最高"]}})
        if len(runs) < 3:
            st.caption("目前抓取次数还少，每天自动执行累积一两周后，走势会比较有参考价值。")

# ------------------------------------------------------------------ 3. 降价 / 涨价
with tab3:
    moved = changes[changes["prev"].notna() & (changes["变动"] != 0)].copy()
    if moved.empty:
        st.info("至少要抓取两次以上，才看得出价格变动。")
    else:
        moved = moved.sort_values("变动%")
        cols = ["历史新低", "platform", "keyword", "name", "prev", "now", "变动", "变动%", "low", "url"]
        cfgc = {"prev": st.column_config.NumberColumn("上次", format="$%d"),
                "now": st.column_config.NumberColumn("现在", format="$%d"),
                "变动": st.column_config.NumberColumn(format="%+d"),
                "变动%": st.column_config.NumberColumn(format="%+.1f%%"),
                "low": st.column_config.NumberColumn("历史最低", format="$%d"),
                "platform": "平台", "keyword": "关键字", "name": "商品",
                "url": st.column_config.LinkColumn("链接", display_text="打开")}
        a, b = st.columns(2)
        a.subheader(f"降价 {int((moved['变动'] < 0).sum())} 件")
        a.dataframe(moved[moved["变动"] < 0][cols], hide_index=True, use_container_width=True, column_config=cfgc)
        b.subheader(f"涨价 {int((moved['变动'] > 0).sum())} 件")
        b.dataframe(moved[moved["变动"] > 0].sort_values("变动%", ascending=False)[cols],
                    hide_index=True, use_container_width=True, column_config=cfgc)

# ------------------------------------------------------------------ 4. 平台对比
with tab4:
    if result.empty:
        st.info("需要有跨平台同款才能统计。")
    else:
        wins = result["最低价平台"].str.replace("（同价）", "").str.split(" / ").explode()
        cnt = wins.value_counts().rename_axis("平台").reset_index(name="次数")
        cnt["类型"] = "最低价（含同价）"
        st.caption("在最新一次比对出的同款里，各平台是最低价的次数（同价时每个平台都算一次）")
        domain = [p for p in PLATFORMS if p in cnt["平台"].unique()]
        bar = alt.Chart(cnt).mark_bar(cornerRadiusEnd=4, size=28).encode(
            y=alt.Y("平台:N", sort="-x", title=None),
            x=alt.X("次数:Q", title="是最低价的次数", axis=alt.Axis(tickMinStep=1, gridColor="#e6e5e1")),
            color=alt.Color("平台:N", legend=None,
                            scale=alt.Scale(domain=domain, range=[PLATFORM_COLORS[p] for p in domain])),
            tooltip=["平台", "次数"])
        text = bar.mark_text(align="left", dx=6, color="#52514e").encode(text="次数:Q", color=alt.value("#52514e"))
        st.altair_chart((bar + text).properties(height=60 + 44 * len(cnt)).configure_view(strokeWidth=0),
                        use_container_width=True)
        st.dataframe(cnt[["平台", "次数"]], hide_index=True)

# ------------------------------------------------------------------ 5. 每日懒人包
with tab5:
    digest_json = HERE / "data" / "latest_digest.json"
    if not digest_json.exists():
        st.info("尚未产生每日懒人包。请在终端机执行：\n\n`python daily_digest.py`")
    else:
        dg = json.loads(digest_json.read_text(encoding="utf-8"))
        st.subheader(f"{dg.get('title', '省錢懶人包')} · {dg.get('issue_label', '')}")
        st.caption(
            f"資料區間：{dg.get('window_text', '')}　·　"
            f"參考 {dg.get('raw_count', 0)} 則 → 收錄 {len(dg.get('items') or [])} 則　·　"
            f"引擎：{dg.get('engine', '')} ({dg.get('model', '')})"
        )
        if dg.get("editor_note"):
            st.info(dg["editor_note"])
        stats = dg.get("source_stats") or {}
        if stats:
            cols_s = st.columns(min(6, len(stats)))
            for idx_s, (k, v) in enumerate(stats.items()):
                cols_s[idx_s % len(cols_s)].metric(k, f"{v} 則")
        d_items = dg.get("items") or []
        if d_items:
            ddf = pd.DataFrame(d_items)
            show_d = [c for c in ["category", "merchant", "title", "price_highlight", "original_price", "expiry", "source_platform", "conditions", "url"] if c in ddf.columns]
            st.dataframe(
                ddf[show_d],
                hide_index=True,
                use_container_width=True,
                column_config={"url": st.column_config.LinkColumn("原連結", display_text="開啟")},
            )
        idx_html = HERE / "docs" / "index.html"
        if idx_html.exists():
            st.caption(f"手機版靜態特刊已輸出至：`{idx_html}`（可直接用瀏覽器開啟或推送上 GitHub Pages）")
