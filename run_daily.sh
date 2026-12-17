#!/bin/bash
# 每日自動化流程：
# 1) 抓 keywords.txt 裡的關鍵字（5 家電商比價），寫入 data/prices.db
# 2) 蒐集多平台優惠情報 + AI 編輯整理，產出 docs/index.html 懶人包與 LINE/Threads 文案
cd "$(dirname "$0")"
mkdir -p logs
source .venv/bin/activate
LOG="logs/run_$(date +%Y%m).log"
python compare.py --keywords-file keywords.txt --pages 2 >> "$LOG" 2>&1
python daily_digest.py >> "$LOG" 2>&1
