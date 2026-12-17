"""每日省錢懶人包靜態刊物網頁產生器 ＋ LINE / Threads 推播文案 ＋ 通知推播。

產出：
  - docs/index.html                 最新一期手機版暖色報紙風懶人包（可直接上 GitHub Pages）
  - docs/archive/YYYY-MM-DD.html    歷史刊期永久存檔
  - docs/archive/index.json         過往刊期清單（供網頁頂部「過往刊期」切換）
  - data/latest_digest.json         最新一期結構化 JSON（供 Streamlit 看板整合預覽）
  - output/line_digest_YYYYMMDD.txt LINE 社群／群組 19:00 推播文案
  - output/threads_post_YYYYMMDD.txt Threads 同步導流貼文草稿
"""
from __future__ import annotations

import html
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import requests

import affiliate

CATEGORY_META = [
    ("featured", "01", "💥", "精選", "今日超值精選"),
    ("coupon", "02", "🎟️", "優惠券", "優惠券・買一送一"),
    ("flash_sale", "03", "⚡", "限時特價", "限時特價與下殺"),
    ("points", "04", "🎁", "免費・點數", "點數與免費好康"),
    ("price_drop", "05", "📉", "跨平台低價", "電商比價低價・歷史新低"),
]


def apply_affiliates(items: list[dict], affiliate_cfg: dict | None) -> list[dict]:
    out = []
    for it in items:
        copy = dict(it)
        rewritten, is_aff = affiliate.to_affiliate_url(copy.get("url", ""), affiliate_cfg)
        copy["url"] = rewritten
        copy["is_affiliate"] = is_aff
        out.append(copy)
    return out


def _esc(val: str) -> str:
    return html.escape(str(val or ""), quote=True)


def _render_card(item: dict) -> str:
    merchant = _esc(item.get("merchant") or "精選情報")
    expiry = _esc(item.get("expiry") or "效期未標示")
    title = _esc(item.get("title") or "")
    price_hl = _esc(item.get("price_highlight") or "")
    orig_p = _esc(item.get("original_price") or "")
    cond = _esc(item.get("conditions") or "")
    src = _esc(item.get("source_platform") or "")
    url = _esc(item.get("url") or "")
    badge_type = item.get("badge_type") or "price"
    cat = _esc(item.get("category") or "flash_sale")

    price_html = ""
    if price_hl:
        if badge_type == "points":
            price_html = f'<span class="badge-points">{price_hl}</span>'
        else:
            orig_span = f' <span class="orig-price">（{orig_p}）</span>' if orig_p else ""
            price_html = f'<div class="price-row"><span class="price-main">{price_hl}</span>{orig_span}</div>'
    elif orig_p:
        price_html = f'<div class="price-row"><span class="orig-price">{orig_p}</span></div>'

    link_html = (
        f'<a class="card-link" href="{url}" target="_blank" rel="noopener noreferrer">原連結 ↗</a>'
        if url else '<span class="card-link muted">現場活動・無網址</span>'
    )

    return f"""
      <article class="deal-card" data-category="{cat}" data-source="{src}">
        <div class="card-meta">
          <span class="merchant-pill">{merchant}</span>
          <span class="expiry-text">{expiry}</span>
          <span class="source-chip">{src}</span>
        </div>
        <h3 class="card-title">{title}</h3>
        {price_html}
        {f'<p class="card-cond">{cond}</p>' if cond else ''}
        <div class="card-foot">
          {link_html}
        </div>
      </article>"""


def render_html(digest: dict, archive_list: list[dict], is_archive_page: bool = False) -> str:
    title = _esc(digest.get("title") or "省錢懶人包")
    issue_label = _esc(digest.get("issue_label") or "")
    window_text = _esc(digest.get("window_text") or "")
    raw_count = int(digest.get("raw_count") or 0)
    items = digest.get("items") or []
    disclosure = _esc(digest.get("disclosure") or "本頁記錄刊出時的價格與條件，部分連結含分潤。")
    editor_note = _esc(digest.get("editor_note") or "")
    engine = _esc(digest.get("engine") or "")
    model = _esc(digest.get("model") or "")
    source_stats = digest.get("source_stats") or {}

    # 計算各分類數量與來源清單
    by_cat: dict[str, list[dict]] = {code: [] for code, *_ in CATEGORY_META}
    sources_seen: list[str] = []
    for it in items:
        c = it.get("category") or "flash_sale"
        by_cat.setdefault(c, []).append(it)
        s = it.get("source_platform") or ""
        if s and s not in sources_seen:
            sources_seen.append(s)

    tabs_html = ['<button class="tab-btn active" data-tab="all">全部 <span class="tab-cnt">' + str(len(items)) + '</span></button>']
    for code, _, emoji, short_name, _ in CATEGORY_META:
        cnt = len(by_cat.get(code) or [])
        if cnt:
            tabs_html.append(
                f'<button class="tab-btn" data-tab="{code}">{emoji} {short_name} <span class="tab-cnt">{cnt}</span></button>'
            )

    source_chips = ['<button class="src-btn active" data-src="all">全部來源</button>']
    for s in sources_seen:
        source_chips.append(f'<button class="src-btn" data-src="{_esc(s)}">{_esc(s)}</button>')

    sections_html = []
    for code, num, emoji, _, heading in CATEGORY_META:
        cat_items = by_cat.get(code) or []
        if not cat_items:
            continue
        cards = "\n".join(_render_card(it) for it in cat_items)
        sections_html.append(f"""
    <section class="deal-section" data-section="{code}">
      <div class="section-head">
        <span class="sec-num">{num}</span>
        <h2>{emoji} {heading}</h2>
        <span class="sec-count">{len(cat_items)} 則</span>
      </div>
      <div class="card-list">{cards}
      </div>
    </section>""")

    prefix = "" if is_archive_page else "archive/"
    home_href = "../index.html" if is_archive_page else "index.html"
    archive_opts = [f'<a class="arch-item" href="{home_href}">最新一期（{issue_label}）</a>']
    for a in archive_list[:20]:
        href = f"{prefix}{a['date']}.html" if not is_archive_page else f"{a['date']}.html"
        archive_opts.append(
            f'<a class="arch-item" href="{_esc(href)}">{_esc(a["issue_label"])} · 收錄 {a["count"]} 則</a>'
        )

    stats_pills = " · ".join(f"{_esc(k)} {v}" for k, v in source_stats.items() if v)
    engine_badge = f"AI 編輯：{engine} ({model})" if engine in ("gemini", "openai") else "規則預覽模式（填入 API Key 啟用 AI）"

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}｜{issue_label}</title>
  <style>
    :root {{
      --bg: #f8f3ea;
      --paper: #fffdf8;
      --ink: #2b241d;
      --muted: #766a5e;
      --line: #e4dacb;
      --accent: #c94732;
      --accent-soft: #fdebe7;
      --gold: #f7d469;
      --gold-ink: #5a3e00;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: -apple-system, BlinkMacSystemFont, "PingFang TC", "Noto Sans TC", "Microsoft JhengHei", sans-serif;
      line-height: 1.55;
      -webkit-font-smoothing: antialiased;
    }}
    .wrap {{
      max-width: 560px;
      margin: 0 auto;
      padding: 16px 14px 48px;
    }}
    .masthead {{
      background: var(--paper);
      border: 1.5px solid var(--ink);
      border-radius: 16px;
      padding: 16px 16px 14px;
      box-shadow: 3px 3px 0 rgba(43, 36, 29, 0.12);
    }}
    .mast-top {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }}
    .mast-title {{
      margin: 0;
      font-size: 24px;
      font-weight: 800;
      letter-spacing: 0.04em;
    }}
    .issue-row {{
      display: flex;
      align-items: center;
      gap: 8px;
      margin-top: 8px;
      flex-wrap: wrap;
    }}
    .issue-badge {{
      background: var(--gold);
      color: var(--gold-ink);
      border: 1px solid #d4a72c;
      font-weight: 700;
      font-size: 13px;
      padding: 2px 10px;
      border-radius: 7px;
    }}
    .archive-wrap {{ position: relative; }}
    .archive-btn {{
      background: #f3ece0;
      border: 1px solid var(--line);
      color: var(--muted);
      font-size: 12px;
      padding: 3px 10px;
      border-radius: 7px;
      cursor: pointer;
    }}
    .archive-menu {{
      display: none;
      position: absolute;
      top: 110%;
      left: 0;
      min-width: 210px;
      background: var(--paper);
      border: 1.5px solid var(--ink);
      border-radius: 10px;
      padding: 6px;
      z-index: 30;
      box-shadow: 0 8px 20px rgba(0,0,0,0.12);
    }}
    .archive-menu.open {{ display: block; }}
    .arch-item {{
      display: block;
      padding: 6px 10px;
      text-decoration: none;
      color: var(--ink);
      font-size: 13px;
      border-radius: 6px;
    }}
    .arch-item:hover {{ background: var(--accent-soft); }}
    .meta-lines {{
      margin-top: 10px;
      font-size: 12.5px;
      color: var(--muted);
    }}
    .meta-lines strong {{ color: var(--ink); }}
    .editor-note {{
      margin: 10px 0 0;
      padding: 8px 10px;
      background: #fbf6ec;
      border-left: 3px solid var(--accent);
      border-radius: 4px;
      font-size: 13px;
      color: #463a2e;
    }}
    .tabs {{
      display: flex;
      gap: 6px;
      overflow-x: auto;
      padding: 12px 0 6px;
      scrollbar-width: none;
    }}
    .tabs::-webkit-scrollbar {{ display: none; }}
    .tab-btn {{
      flex: 0 0 auto;
      background: var(--paper);
      border: 1.5px solid var(--line);
      color: var(--ink);
      font-size: 13px;
      font-weight: 600;
      padding: 7px 12px;
      border-radius: 11px;
      cursor: pointer;
      transition: all .15s;
    }}
    .tab-btn.active {{
      background: var(--accent-soft);
      border-color: var(--accent);
      color: var(--accent);
    }}
    .tab-cnt {{
      font-size: 11px;
      opacity: 0.78;
      margin-left: 2px;
    }}
    .src-bar {{
      display: flex;
      gap: 6px;
      overflow-x: auto;
      padding: 4px 0 8px;
      scrollbar-width: none;
    }}
    .src-bar::-webkit-scrollbar {{ display: none; }}
    .src-btn {{
      flex: 0 0 auto;
      background: transparent;
      border: 1px solid var(--line);
      color: var(--muted);
      font-size: 11.5px;
      padding: 3px 9px;
      border-radius: 999px;
      cursor: pointer;
    }}
    .src-btn.active {{
      background: var(--ink);
      border-color: var(--ink);
      color: #fff;
    }}
    .disclosure {{
      font-size: 11.5px;
      color: var(--muted);
      margin: 2px 2px 12px;
    }}
    .deal-section {{ margin-bottom: 20px; }}
    .section-head {{
      display: flex;
      align-items: center;
      gap: 8px;
      margin: 0 0 10px;
    }}
    .sec-num {{
      font-size: 12px;
      font-weight: 800;
      border: 1.5px solid var(--ink);
      border-radius: 6px;
      padding: 1px 6px;
      background: var(--paper);
    }}
    .section-head h2 {{
      margin: 0;
      font-size: 16.5px;
      font-weight: 800;
    }}
    .sec-count {{
      margin-left: auto;
      font-size: 12px;
      color: var(--muted);
    }}
    .card-list {{
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}
    .deal-card {{
      background: var(--paper);
      border: 1.2px solid #d9cdbc;
      border-radius: 14px;
      padding: 13px 14px;
      box-shadow: 0 2px 6px rgba(43, 36, 29, 0.04);
    }}
    .card-meta {{
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
      font-size: 12px;
      margin-bottom: 5px;
    }}
    .merchant-pill {{
      font-weight: 700;
      color: var(--ink);
    }}
    .expiry-text {{
      color: var(--muted);
    }}
    .source-chip {{
      margin-left: auto;
      font-size: 11px;
      color: var(--muted);
      background: #f4eee3;
      padding: 1px 7px;
      border-radius: 999px;
    }}
    .card-title {{
      margin: 2px 0 6px;
      font-size: 15.5px;
      font-weight: 700;
      line-height: 1.4;
    }}
    .price-row {{
      margin: 4px 0 6px;
    }}
    .price-main {{
      color: var(--accent);
      font-size: 18px;
      font-weight: 800;
    }}
    .orig-price {{
      color: var(--muted);
      font-size: 13px;
    }}
    .badge-points {{
      display: inline-block;
      background: var(--gold);
      color: var(--gold-ink);
      border: 1px solid #d4a72c;
      font-weight: 800;
      font-size: 14px;
      padding: 2px 10px;
      border-radius: 7px;
      margin: 3px 0 6px;
    }}
    .card-cond {{
      margin: 4px 0 8px;
      font-size: 13px;
      color: #5a5046;
    }}
    .card-foot {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding-top: 6px;
      border-top: 1px dashed var(--line);
    }}
    .card-link {{
      color: var(--accent);
      font-size: 13px;
      font-weight: 700;
      text-decoration: none;
    }}
    .card-link:hover {{ text-decoration: underline; }}
    .card-link.muted {{ color: var(--muted); font-weight: 500; }}
    .footer {{
      margin-top: 26px;
      text-align: center;
      font-size: 11.5px;
      color: var(--muted);
    }}
    .hidden {{ display: none !important; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header class="masthead">
      <div class="mast-top">
        <h1 class="mast-title">{title}</h1>
        <span style="font-size:11px;color:var(--muted)">{engine_badge}</span>
      </div>
      <div class="issue-row">
        <span class="issue-badge">{issue_label}</span>
        <div class="archive-wrap">
          <button class="archive-btn" id="archBtn" type="button">過往刊期 ▾</button>
          <div class="archive-menu" id="archMenu">{''.join(archive_opts)}</div>
        </div>
      </div>
      <div class="meta-lines">
        <div>資料區間：{window_text}</div>
        <div>參考 <strong>{raw_count}</strong> 則情報・本期收錄 <strong>{len(items)}</strong> 則</div>
        {f'<div style="font-size:11.5px;margin-top:2px;">來源分布：{stats_pills}</div>' if stats_pills else ''}
      </div>
      {f'<p class="editor-note">{editor_note}</p>' if editor_note else ''}
    </header>

    <nav class="tabs" id="catTabs">{''.join(tabs_html)}</nav>
    <div class="src-bar" id="srcBar">{''.join(source_chips)}</div>
    <div class="disclosure">{disclosure}</div>

    <main id="digestMain">
      {''.join(sections_html) or '<p style="text-align:center;color:var(--muted)">本期無符合條件之情報。</p>'}
    </main>

    <footer class="footer">
      <div>由 tw-price-compare 多平台省錢情報引擎自動產出</div>
    </footer>
  </div>

  <script>
    const archBtn = document.getElementById('archBtn');
    const archMenu = document.getElementById('archMenu');
    archBtn?.addEventListener('click', (e) => {{
      e.stopPropagation();
      archMenu.classList.toggle('open');
    }});
    document.addEventListener('click', () => archMenu?.classList.remove('open'));

    let curTab = 'all';
    let curSrc = 'all';

    function applyFilter() {{
      document.querySelectorAll('.deal-section').forEach(sec => {{
        const secCat = sec.dataset.section;
        const tabMatch = (curTab === 'all' || curTab === secCat);
        let visibleCards = 0;
        sec.querySelectorAll('.deal-card').forEach(card => {{
          const srcMatch = (curSrc === 'all' || card.dataset.source === curSrc);
          const show = tabMatch && srcMatch;
          card.classList.toggle('hidden', !show);
          if (show) visibleCards++;
        }});
        sec.classList.toggle('hidden', visibleCards === 0);
      }});
    }}

    document.querySelectorAll('.tab-btn').forEach(btn => {{
      btn.addEventListener('click', () => {{
        document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        curTab = btn.dataset.tab;
        applyFilter();
      }});
    }});

    document.querySelectorAll('.src-btn').forEach(btn => {{
      btn.addEventListener('click', () => {{
        document.querySelectorAll('.src-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        curSrc = btn.dataset.src;
        applyFilter();
      }});
    }});
  </script>
</body>
</html>
"""


def build_line_text(digest: dict, public_url: str = "") -> str:
    items = digest.get("items") or []
    top = [it for it in items if it.get("category") == "featured"] or items[:6]
    lines = [
        f"🔥【{digest.get('title', '省錢懶人包')}｜{digest.get('issue_label', '')}】",
        f"參考 {digest.get('raw_count', 0)} 則多平台情報，今日精選 {len(items)} 則！",
    ]
    if digest.get("editor_note"):
        lines.append(f"💡 {digest['editor_note']}")
    lines.append("")
    lines.append("💥 今日超值精選搶先看：")
    for idx, it in enumerate(top[:6], 1):
        hl = f"【{it['price_highlight']}】" if it.get("price_highlight") else ""
        exp = f"（{it['expiry']}）" if it.get("expiry") and it["expiry"] != "效期未標示" else ""
        lines.append(f"{idx}. [{it['merchant']}] {it['title']} {hl}{exp}")
    lines.append("")
    if public_url:
        lines.append(f"👉 完整 {len(items)} 則懶人包＋原連結：\n{public_url}")
    else:
        lines.append(f"👉 完整 {len(items)} 則懶人包（含優惠券／限時特價／點數／跨平台低價）請見今日特刊連結！")
    lines.append("※ 部分連結含分潤，價格與條件以刊出當下為準。")
    return "\n".join(lines)


def build_threads_text(digest: dict, public_url: str = "") -> str:
    items = digest.get("items") or []
    top = [it for it in items if it.get("category") == "featured"][:4] or items[:4]
    lines = [
        f"{digest.get('issue_label', '')} {digest.get('title', '省錢懶人包')}出刊！",
        f"今天從 {digest.get('raw_count', 0)} 則多平台情報裡幫大家篩出 {len(items)} 則真正划算的：",
        "",
    ]
    for it in top:
        hl = f" → {it['price_highlight']}" if it.get("price_highlight") else ""
        lines.append(f"・{it['merchant']}：{it['title']}{hl}")
    lines.append("")
    if public_url:
        lines.append(f"完整版跟原連結放這邊：{public_url}")
    else:
        lines.append("完整版懶人包跟購買連結放留言區 👇")
    lines.append("#省錢情報 #台灣優惠 #懶人包 #比價")
    return "\n".join(lines)


def save_digest_outputs(
    digest: dict,
    base_dir: Path,
    now: datetime | None = None,
) -> dict[str, Path]:
    now = now or datetime.now()
    date_str = now.strftime("%Y-%m-%d")
    ymd = now.strftime("%Y%m%d")

    docs_dir = base_dir / "docs"
    arch_dir = docs_dir / "archive"
    data_dir = base_dir / "data"
    out_dir = base_dir / "output"
    for d in (docs_dir, arch_dir, data_dir, out_dir):
        d.mkdir(parents=True, exist_ok=True)

    # 更新過往刊期索引
    idx_path = arch_dir / "index.json"
    archive_list: list[dict] = []
    if idx_path.exists():
        try:
            archive_list = json.loads(idx_path.read_text(encoding="utf-8"))
        except Exception:
            archive_list = []
    archive_list = [a for a in archive_list if a.get("date") != date_str]
    archive_list.insert(0, {
        "date": date_str,
        "issue_label": digest.get("issue_label") or f"{now.month}/{now.day} 刊",
        "count": len(digest.get("items") or []),
        "raw_count": int(digest.get("raw_count") or 0),
    })
    archive_list = archive_list[:60]
    idx_path.write_text(json.dumps(archive_list, ensure_ascii=False, indent=2), encoding="utf-8")

    # 產出最新頁與存檔頁
    index_html = render_html(digest, archive_list, is_archive_page=False)
    arch_html = render_html(digest, archive_list, is_archive_page=True)
    index_path = docs_dir / "index.html"
    arch_path = arch_dir / f"{date_str}.html"
    index_path.write_text(index_html, encoding="utf-8")
    arch_path.write_text(arch_html, encoding="utf-8")

    # 儲存最新結構化 JSON（給 Streamlit 看板讀取）
    json_path = data_dir / "latest_digest.json"
    json_path.write_text(json.dumps(digest, ensure_ascii=False, indent=2), encoding="utf-8")

    # 產出 LINE & Threads 文案
    pub_url = (digest.get("public_base_url") or "").strip()
    line_path = out_dir / f"line_digest_{ymd}.txt"
    threads_path = out_dir / f"threads_post_{ymd}.txt"
    line_path.write_text(build_line_text(digest, pub_url), encoding="utf-8")
    threads_path.write_text(build_threads_text(digest, pub_url), encoding="utf-8")

    return {
        "index_html": index_path,
        "archive_html": arch_path,
        "latest_json": json_path,
        "line_text": line_path,
        "threads_text": threads_path,
    }


def push_notifications(line_text: str) -> list[str]:
    """依 .env 設定推播至 LINE Messaging API 或 Telegram Bot。"""
    sent = []
    line_token = os.getenv("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
    line_to = os.getenv("LINE_TARGET_ID", "").strip()
    if line_token and line_to:
        r = requests.post(
            "https://api.line.me/v2/bot/message/push",
            headers={
                "Authorization": f"Bearer {line_token}",
                "Content-Type": "application/json",
            },
            json={"to": line_to, "messages": [{"type": "text", "text": line_text[:4900]}]},
            timeout=20,
        )
        r.raise_for_status()
        sent.append("LINE Messaging API")

    tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if tg_token and tg_chat:
        r = requests.post(
            f"https://api.telegram.org/bot{tg_token}/sendMessage",
            json={"chat_id": tg_chat, "text": line_text[:4000], "disable_web_page_preview": False},
            timeout=20,
        )
        r.raise_for_status()
        sent.append("Telegram Bot")
    return sent
