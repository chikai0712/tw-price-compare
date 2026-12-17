# 台灣多平台電商比價 ＋ AI 省錢懶人包引擎

結合 **5 大電商跨平台比價（PChome / momo / Yahoo / ETMall / Shopee）** 與 **多平台省錢情報 AI 編輯（PTT 省錢・速食・超商板 ＋ PChome 限時瘋搶 ＋ 台灣媒體優惠快訊 ＋ 社群收件匣）**，自動透過 **Gemini API / OpenAI API** 去重篩選，產出高質感手機版「每日省錢懶人包」靜態特刊（可直接上 GitHub Pages）、聯盟自動轉鏈與每日 19:00 LINE / Threads 推播文案。

---

## 快速開始（Mac）

```bash
cd ~/tw-price-compare
cp .env.example .env         # 填入 GEMINI_API_KEY 或 OPENAI_API_KEY（擇一即可）
bash setup_mac.sh            # 安裝套件 + 設定每日排程 + 首次抓取
```

### 1. 產出今日「多平台 AI 省錢懶人包」
```bash
source .venv/bin/activate
python daily_digest.py                     # 自動偵測 Gemini / OpenAI API
python daily_digest.py --provider gemini   # 指定使用 Gemini API (gemini-2.5-flash)
python daily_digest.py --provider openai   # 指定使用 OpenAI API (gpt-4o-mini)
python daily_digest.py --notify            # 產出後同時推播至 LINE / Telegram
```

產出檔案：
- `docs/index.html`：最新一期手機版暖色報紙風懶人包（含分類 Tab、平台篩選、過往刊期切換、分潤宣告）
- `docs/archive/YYYY-MM-DD.html`：每日歷史刊期永久存檔
- `output/line_digest_YYYYMMDD.txt`：每日 19:00 LINE 社群推播文案
- `output/threads_post_YYYYMMDD.txt`：Threads 同步導流文案

> **免費發佈成公開網頁**：在 GitHub Repo 設定 **Settings → Pages → Source: Deploy from a branch (`main` / `/docs`)**，每天跑完 `daily_digest.py` 推上 GitHub 即自動更新公開網址！

---

### 2. 電商跨平台比價（5 大平台）
```bash
python compare.py 氣炸鍋                                     # 關鍵字請用繁體
python compare.py 氣炸鍋 "Dyson V12" 除濕機 --pages 2
python compare.py 氣炸鍋 --platforms pchome momo yahoo etmall
python compare.py --keywords-file keywords.txt --excel       # 寫入 data/prices.db + 輸出 Excel
streamlit run dashboard.py                                   # 開啟分析看板 http://localhost:8501
```

---

### 3. 支援的情報與比價平台

| 類型 | 平台 | 說明 |
|---|---|---|
| 電商比價 | **PChome 24h** | 官方搜尋 JSON API |
| 電商比價 | **momo 購物網** | 解析 Next.js `goodsInfoList` |
| 電商比價 | **Yahoo 購物中心** | 解析 `isoredux-data` JSON |
| 電商比價 | **ETMall 東森購物** | 官方搜尋 JSON API（新增） |
| 電商比價 | **Shopee 蝦皮** | 聯盟官方 GraphQL API（需 AppID/Secret） |
| 優惠情報 | **PTT Lifeismoney（省錢板）** | 抓 `[情報]` 並依推文熱度抓正文條件與原連結 |
| 優惠情報 | **PTT fastfood / CVS** | 速食優惠碼、超商買一送一情報 |
| 優惠情報 | **PChome 24h 限時瘋搶** | 官方 Onsale JSON API（含折數與截止時間） |
| 優惠情報 | **台灣媒體優惠快訊（RSS）** | 超商、速食、百貨點數、全聯／酷澎新聞優惠 |
| 優惠情報 | **電商比價低價庫** | 自動撈出本機追蹤的跨平台大價差與歷史新低 |
| 優惠情報 | **社群收件匣（`data/inbox.txt`）** | 手動貼入 Threads（脆）或 LINE 省錢群爆料，AI 一併整合 |

---

### 4. 設定檔說明
- **`.env`**（已被 `.gitignore` 排除，絕不進 Git）：填寫 `GEMINI_API_KEY`、`OPENAI_API_KEY`，以及選填的 `LINE_CHANNEL_ACCESS_TOKEN` / `TELEGRAM_BOT_TOKEN`。
- **`config.json`**：
  - `ai`：指定 `provider`（`auto` / `gemini` / `openai`）、模型名稱與收錄上限。
  - `deal_sources`：自由開關各情報平台與抓取頁數。
  - `affiliate`：填入聯盟追蹤深層連結模板（支援 `{url}` 與 `{url_encoded}`），產出懶人包時自動轉為分潤連結。
  - `commission_rates`：各平台實際分類佣金率。

---

### 5. 離線測試
```bash
python tests/test_offline.py   # 5 家電商解析與比價流程測試
python tests/test_digest.py    # 多平台情報蒐集、Gemini/OpenAI 呼叫、轉鏈與特刊網頁測試
```
