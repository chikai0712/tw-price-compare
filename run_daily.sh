#!/bin/bash
# 每天由 launchd 执行：抓 keywords.txt 里的关键字，写入 data/prices.db
cd "$(dirname "$0")"
mkdir -p logs
source .venv/bin/activate
python compare.py --keywords-file keywords.txt --pages 2 >> "logs/run_$(date +%Y%m).log" 2>&1
