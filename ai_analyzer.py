"""AI 省錢情報分析與結構化編輯引擎（原生支援 Gemini API 與 OpenAI API）。

自動讀取環境變數或專案目錄下的 `.env`：
  - GEMINI_API_KEY（預設模型 gemini-2.5-flash）
  - OPENAI_API_KEY（預設模型 gpt-4o-mini，支援 OPENAI_BASE_URL）

若尚未設定 API Key，需透過 `--fallback-rules`（或測試模式）以規則引擎降級產出，
並明確在結果中標記 `engine` 方便確認是否為雲端 AI 編輯結果。
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import requests

VALID_CATEGORIES = ("featured", "coupon", "flash_sale", "points", "price_drop")

SYSTEM_PROMPT = """你是台灣人氣「省錢懶人包」的主編。你的工作是把來自 PTT 省錢板、速食板、超商板、PChome 限時瘋搶、台灣媒體優惠、電商跨平台比價庫、以及社群收件匣的上百則原始情報，去雜訊、去重複，整理成乾淨、誠實、高轉化率的繁體中文每日省錢懶人包。

請嚴格遵守以下編輯規範：
1. 只收錄「真的划算、資訊明確、讀者立刻用得上」的優惠，排除純閒聊、業配廢文、明顯過期或已搶光無效的情報。
2. 相同優惠跨平台重複出現時，合併成一則最完整的項目，保留最直接可用的連結。
3. 每則務必精煉提取：
   - merchant：商家／通路名稱（例如：三商巧福、酷澎、7-11、全家、PChome 24h、新光三越南西、GoShare、LINE Points）
   - source_platform：保留原始情報來源名稱
   - category：從以下 5 個代碼中擇一：
     * "featured"   今日超值精選（最殺、必搶、免費或超低價，選 5~8 則）
     * "coupon"     優惠券／折扣碼／截圖優惠／買一送一
     * "flash_sale" 限時特價／電商下殺
     * "points"     點數／免費領／抽獎／騎乘金
     * "price_drop" 跨平台比價最低價／創歷史新低
   - title：簡短清楚的主標題（18~36 字，不加無意義符號）
   - price_highlight：醒目價格或點數亮點（例如 "$119"、"100 點"、"買一送一"、"免費"、"$799"）
   - original_price：原價或對照價（例如 "原價 $145"、"他站最高 $4,111"，沒有就留空字串 ""）
   - badge_type：若 price_highlight 是點數/免費/騎乘金填 "points"，若為折數/買一送一填 "percent"，金額填 "price"
   - expiry：效期（例如 "至 12/22"、"12/16-12/22"、"限時今日"，原文沒寫一律填 "效期未標示"）
   - conditions：使用條件、排除門市、尺寸、限量名額等重點提醒（20~60 字，若無特別限制可寫一句話亮點）
   - url：保留最直接的購買或情報原連結（務必從輸入資料中挑選，絕不捏造網址）
   - score：划算與實用度評分（1~100 整數）

請只輸出合法 JSON 物件，結構如下：
{
  "editor_note": "今天整體優惠亮點的一句話總結（25~45 字）",
  "items": [
    {
      "merchant": "...",
      "source_platform": "...",
      "category": "featured",
      "title": "...",
      "price_highlight": "...",
      "original_price": "...",
      "badge_type": "price",
      "expiry": "...",
      "conditions": "...",
      "url": "...",
      "score": 92
    }
  ]
}"""


def load_dotenv(env_path: str | Path) -> dict[str, str]:
    """輕量級 .env 載入器，不覆蓋已存在於 os.environ 的變數。"""
    p = Path(env_path)
    loaded: dict[str, str] = {}
    if not p.exists():
        return loaded
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v
            loaded[k] = v
    return loaded


def _build_user_payload(raw_items: list[dict], target_pick_count: int) -> str:
    compact = []
    for i, it in enumerate(raw_items, 1):
        compact.append({
            "idx": i,
            "source": it.get("source_platform", ""),
            "merchant": it.get("merchant", ""),
            "title": it.get("title", ""),
            "price": it.get("price_text", ""),
            "orig_price": it.get("orig_price_text", ""),
            "expiry": it.get("expiry", ""),
            "popularity": it.get("popularity", 0),
            "url": it.get("url", ""),
            "detail": (it.get("raw_text") or "")[:450],
        })
    return (
        f"以下是今日從多個台灣平台抓到的 {len(compact)} 則原始優惠情報。"
        f"請幫我嚴格篩選、去重並整理出最值得收錄的約 {target_pick_count} 則（最少 10 則、最多 {target_pick_count + 5} 則），"
        f"確保各大來源（超商／速食／電商限時特價／點數免費領／跨平台低價）都有代表性好康：\n\n"
        + json.dumps(compact, ensure_ascii=False)
    )


def _extract_json_obj(text: str) -> dict:
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", s, re.S)
        if not m:
            raise
        return json.loads(m.group(0))


def _call_gemini(user_prompt: str, api_key: str, model: str) -> dict:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }
    resp = requests.post(
        url,
        params={"key": api_key},
        json=payload,
        timeout=90,
    )
    resp.raise_for_status()
    data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return _extract_json_obj(text)


def _call_openai(user_prompt: str, api_key: str, model: str, base_url: str) -> dict:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }
    resp = requests.post(
        url,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=90,
    )
    resp.raise_for_status()
    data = resp.json()
    text = data["choices"][0]["message"]["content"]
    return _extract_json_obj(text)


def _normalize_items(items: list[dict]) -> list[dict]:
    cleaned = []
    seen = set()
    for it in items:
        if not isinstance(it, dict):
            continue
        title = str(it.get("title") or "").strip()
        if not title:
            continue
        key = re.sub(r"\W+", "", title).lower()[:24]
        if key in seen:
            continue
        seen.add(key)
        cat = str(it.get("category") or "flash_sale").strip()
        if cat not in VALID_CATEGORIES:
            cat = "flash_sale"
        badge = str(it.get("badge_type") or "price").strip()
        if badge not in ("price", "points", "percent"):
            badge = "price"
        try:
            score = int(it.get("score") or 70)
        except (TypeError, ValueError):
            score = 70
        cleaned.append({
            "merchant": str(it.get("merchant") or it.get("source_platform") or "精選情報").strip()[:28],
            "source_platform": str(it.get("source_platform") or "多平台情報").strip()[:30],
            "category": cat,
            "title": title[:68],
            "price_highlight": str(it.get("price_highlight") or "").strip()[:24],
            "original_price": str(it.get("original_price") or "").strip()[:28],
            "badge_type": badge,
            "expiry": str(it.get("expiry") or "效期未標示").strip()[:28] or "效期未標示",
            "conditions": str(it.get("conditions") or "").strip()[:140],
            "url": str(it.get("url") or "").strip(),
            "score": max(1, min(100, score)),
        })
    cleaned.sort(key=lambda x: x["score"], reverse=True)
    return cleaned


def analyze_with_rules(raw_items: list[dict], target_pick_count: int = 28) -> dict:
    """無 API Key 時的規則降級整理器（確保離線測試與首次預覽皆可運作）。"""
    _DATE_RE = re.compile(r"(\d{1,2}/\d{1,2}\s*[~～-]\s*\d{1,2}/\d{1,2}|至\s*\d{1,2}/\d{1,2}|限時[^\s，,。]{1,12})")
    _PRICE_RE = re.compile(r"(\$\s*[\d,]+|[\d,]+\s*元|買一送一|第[二2][杯件][^\s，,。]{1,6}|免費|[\d,]+\s*點|騎乘金\s*\d+)")
    _MERCHANT_HINTS = (
        "7-11", "全家", "萊爾富", "OK", "星巴克", "85度C", "麥當勞", "肯德基", "必勝客",
        "漢堡王", "摩斯", "三商巧福", "福勝亭", "吉野家", "酷澎", "全聯", "好市多",
        "新光三越", "GoShare", "LINE Point", "PChome", "momo", "Yahoo", "ETMall", "Shopee", "蝦皮", "熊貓", "Uber",
    )

    scored = []
    for it in raw_items:
        title = re.sub(r"^\[(?:情報|省錢|優惠)\]\s*", "", (it.get("title") or "").strip())
        if not title:
            continue
        raw = it.get("raw_text") or title
        src = it.get("source_platform") or ""

        merchant = it.get("merchant") or ""
        if not merchant:
            for m in _MERCHANT_HINTS:
                if m.lower() in raw.lower():
                    merchant = m
                    break
        if not merchant:
            merchant = src.split("（")[0] or "精選情報"

        price_hl = it.get("price_text") or ""
        if not price_hl:
            pm = _PRICE_RE.search(title) or _PRICE_RE.search(raw)
            price_hl = pm.group(1) if pm else ""

        expiry = it.get("expiry") or ""
        if not expiry:
            dm = _DATE_RE.search(title) or _DATE_RE.search(raw)
            expiry = dm.group(1) if dm else "效期未標示"

        # 依關鍵字分類
        low = (title + " " + raw[:120]).lower()
        if "歷史新低" in src or "跨平台比價" in src:
            cat, badge = "price_drop", "price"
        elif any(k in low for k in ("免費", "點數", "line point", "騎乘金", "領取", "招待")):
            cat, badge = "points", "points"
        elif any(k in low for k in ("優惠券", "代碼", "折價券", "買一送一", "截圖", "第二杯", "半價")):
            cat, badge = "coupon", "percent"
        else:
            cat, badge = "flash_sale", "price"

        base_score = 60 + min(30, int(it.get("popularity") or 0) // 2)
        if it.get("discount_pct"):
            base_score += min(15, int(it["discount_pct"] // 3))
        if "免費" in title or "爆" in str(it.get("popularity")):
            base_score += 12

        cond = ""
        if raw != title:
            lines = [ln.strip() for ln in raw.splitlines()[1:] if ln.strip() and not ln.strip().startswith("http")]
            cond = " ".join(lines)[:90]
        if not cond:
            cond = f"來源：{src}，實際價格與條件以原連結為準。"

        scored.append({
            "merchant": merchant,
            "source_platform": src,
            "category": cat,
            "title": title,
            "price_highlight": price_hl,
            "original_price": it.get("orig_price_text") or "",
            "badge_type": badge,
            "expiry": expiry,
            "conditions": cond,
            "url": it.get("url") or "",
            "score": min(99, base_score),
        })

    scored = _normalize_items(scored)
    # 每個來源平衡挑選，並把最高分的 6 則升格為「今日超值精選」
    picked = scored[:target_pick_count]
    for it in picked[:min(6, len(picked))]:
        it["category"] = "featured"

    return {
        "engine": "rules_fallback",
        "model": "rule-based-v1",
        "editor_note": "目前以規則引擎預覽排版；在 .env 填入 GEMINI_API_KEY 或 OPENAI_API_KEY 即可啟用 AI 深度去噪與條件摘要。",
        "items": picked,
    }


def analyze_deals(
    raw_items: list[dict],
    cfg: dict,
    provider_override: str | None = None,
    allow_fallback: bool = True,
) -> dict:
    """使用 Gemini API 或 OpenAI API 分析並結構化整理多平台優惠情報。"""
    ai_cfg = cfg.get("ai") or {}
    provider = (provider_override or ai_cfg.get("provider") or "auto").strip().lower()
    gemini_model = ai_cfg.get("gemini_model") or "gemini-2.5-flash"
    openai_model = ai_cfg.get("openai_model") or "gpt-4o-mini"
    max_input = int(ai_cfg.get("max_input_items", 150))
    target_pick = int(ai_cfg.get("target_pick_count", 28))

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    openai_base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip()

    trimmed = raw_items[:max_input]
    if not trimmed:
        return {"engine": "empty", "model": "", "editor_note": "今日無可用情報。", "items": []}

    user_prompt = _build_user_payload(trimmed, target_pick)

    chosen = provider
    if chosen == "auto":
        if gemini_key:
            chosen = "gemini"
        elif openai_key:
            chosen = "openai"
        else:
            chosen = "none"

    if chosen == "gemini":
        if not gemini_key:
            if not allow_fallback:
                raise RuntimeError("未設定 GEMINI_API_KEY，請在 .env 填入後重試。")
            return analyze_with_rules(trimmed, target_pick)
        print(f"  [AI] 呼叫 Gemini API ({gemini_model}) 分析 {len(trimmed)} 則情報...")
        parsed = _call_gemini(user_prompt, gemini_key, gemini_model)
        return {
            "engine": "gemini",
            "model": gemini_model,
            "editor_note": str(parsed.get("editor_note") or "").strip(),
            "items": _normalize_items(parsed.get("items") or []),
        }

    if chosen == "openai":
        if not openai_key:
            if not allow_fallback:
                raise RuntimeError("未設定 OPENAI_API_KEY，請在 .env 填入後重試。")
            return analyze_with_rules(trimmed, target_pick)
        print(f"  [AI] 呼叫 OpenAI API ({openai_model}) 分析 {len(trimmed)} 則情報...")
        parsed = _call_openai(user_prompt, openai_key, openai_model, openai_base)
        return {
            "engine": "openai",
            "model": openai_model,
            "editor_note": str(parsed.get("editor_note") or "").strip(),
            "items": _normalize_items(parsed.get("items") or []),
        }

    if chosen == "rules" or allow_fallback:
        print("  [AI] 未偵測到 GEMINI_API_KEY / OPENAI_API_KEY，改以規則引擎降級整理（填入 Key 即啟用 AI 編輯）。")
        return analyze_with_rules(trimmed, target_pick)

    raise RuntimeError("未設定 GEMINI_API_KEY 或 OPENAI_API_KEY，請複製 .env.example 為 .env 並填入其中一組金鑰。")
