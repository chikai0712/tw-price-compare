"""每日多平台省錢懶人包主程式（情報蒐集 → Gemini/OpenAI 分析 → 自動轉鏈 → 報紙風網頁與社群文案）。

用法：
    python daily_digest.py                                # 依 config.json 抓全部已啟用平台 + 自動偵測 Gemini/OpenAI
    python daily_digest.py --provider gemini              # 指定使用 Gemini API
    python daily_digest.py --provider openai              # 指定使用 OpenAI API
    python daily_digest.py --fallback-rules               # 未設 API Key 時仍以規則引擎產出預覽
    python daily_digest.py --sources ptt_lifeismoney pchome_onsale google_news_tw
    python daily_digest.py --notify                       # 同時推播至 LINE / Telegram（需於 .env 設定）
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path

import ai_analyzer
import db
import deal_sources
import digest_builder

HERE = Path(__file__).parent


def run_digest(
    config_path: Path,
    db_path: Path,
    provider: str | None = None,
    only_sources: list[str] | None = None,
    allow_fallback: bool = True,
    notify: bool = False,
    now: datetime | None = None,
) -> tuple[dict, dict[str, Path]]:
    ai_analyzer.load_dotenv(HERE / ".env")
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    now = now or datetime.now()
    window_start = now - timedelta(hours=24)

    print(f"[{now:%Y-%m-%d %H:%M:%S}] 開始蒐集多平台省錢情報...")
    raw_items, source_stats = deal_sources.collect_all_deals(
        cfg, base_dir=HERE, db_path=db_path, only_sources=only_sources
    )
    print(f"合計去重後候選情報：{len(raw_items)} 則（來源統計：{source_stats}）")

    analyzed = ai_analyzer.analyze_deals(
        raw_items,
        cfg,
        provider_override=provider,
        allow_fallback=allow_fallback,
    )
    items = digest_builder.apply_affiliates(analyzed["items"], cfg.get("affiliate"))

    dcfg = cfg.get("digest") or {}
    digest = {
        "title": dcfg.get("title") or "省錢懶人包",
        "issue_label": f"{now.month}/{now.day} 刊",
        "generated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "window_text": f"{window_start:%m/%d %H:%M} – {now:%m/%d %H:%M}",
        "raw_count": len(raw_items),
        "source_stats": source_stats,
        "engine": analyzed.get("engine"),
        "model": analyzed.get("model"),
        "editor_note": analyzed.get("editor_note") or "",
        "disclosure": dcfg.get("disclosure") or "本頁記錄刊出時的價格與條件，部分連結含分潤。",
        "public_base_url": dcfg.get("public_base_url") or "",
        "items": items,
    }

    paths = digest_builder.save_digest_outputs(digest, base_dir=HERE, now=now)
    print(f"\n✓ 已收錄 {len(items)} 則（模式：{digest['engine']} / {digest['model']}）")
    print(f"  網頁特刊：{paths['index_html']}")
    print(f"  歷史存檔：{paths['archive_html']}")
    print(f"  LINE 文案：{paths['line_text']}")
    print(f"  Threads ：{paths['threads_text']}")

    if notify:
        line_text = paths["line_text"].read_text(encoding="utf-8")
        sent = digest_builder.push_notifications(line_text)
        if sent:
            print("  已推播至：", ", ".join(sent))
        else:
            print("  未設定 LINE / Telegram 推播金鑰（請檢查 .env），略過自動推播。")

    return digest, paths


def main():
    ap = argparse.ArgumentParser(description="多平台省錢情報 AI 懶人包產生器")
    ap.add_argument("--config", default=str(HERE / "config.json"), help="設定檔路徑")
    ap.add_argument("--db", default=str(db.DB_PATH), help="比價 SQLite 路徑")
    ap.add_argument("--provider", choices=["auto", "gemini", "openai", "rules"], default=None,
                    help="指定 AI 引擎（預設依 config.json / .env 自動偵測）")
    ap.add_argument("--sources", nargs="*",
                    help="只抓指定來源：ptt_lifeismoney ptt_fastfood ptt_cvs pchome_onsale google_news_tw price_db_drops inbox")
    ap.add_argument("--strict-ai", action="store_true",
                    help="強制使用雲端 AI（沒設定 API Key 時直接報錯，不降級為規則模式）")
    ap.add_argument("--notify", action="store_true", help="完成後推播到 LINE / Telegram")
    args = ap.parse_args()

    run_digest(
        config_path=Path(args.config),
        db_path=Path(args.db),
        provider=args.provider,
        only_sources=args.sources,
        allow_fallback=not args.strict_ai,
        notify=args.notify,
    )


if __name__ == "__main__":
    main()
