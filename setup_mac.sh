#!/bin/bash
# 一次性安装：建立 Python 环境 + 设置每天自动抓取（macOS launchd）
# 用法：bash setup_mac.sh            （默认每天 10:17 执行）
#       bash setup_mac.sh 21 43      （改成每天 21:43）
set -e
cd "$(dirname "$0")"
DIR="$(pwd)"
HOUR="${1:-10}"; MIN="${2:-17}"
LABEL="tw.pricecompare.daily"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

case "$DIR" in
  "$HOME/Documents"*|"$HOME/Desktop"*|"$HOME/Downloads"*)
    echo "⚠ 目前放在 $DIR"
    echo "  macOS 会限制背景任务读写 文稿/桌面/下载，自动执行可能失败。"
    echo "  建议移到 ~/tw-price-compare 再执行本脚本。"; exit 1;;
esac

echo "1) 建立 Python 虚拟环境并安装套件"
python3 -m venv .venv
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt
chmod +x run_daily.sh

echo "2) 设置每天 ${HOUR}:${MIN} 自动抓取"
mkdir -p "$HOME/Library/LaunchAgents" logs
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$DIR/run_daily.sh</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>$HOUR</integer><key>Minute</key><integer>$MIN</integer></dict>
  <key>StandardOutPath</key><string>$DIR/logs/launchd.out</string>
  <key>StandardErrorPath</key><string>$DIR/logs/launchd.err</string>
</dict></plist>
PL
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"

echo "3) 先执行第一次抓取"
./run_daily.sh || echo "⚠ 第一次抓取失败，请看下面的日志"
tail -n 20 "logs/run_$(date +%Y%m).log"

echo
echo "完成。打开看板：  source .venv/bin/activate && streamlit run dashboard.py"
echo "立即手动抓一次：  launchctl kickstart gui/$(id -u)/$LABEL"
echo "取消自动执行：    launchctl bootout gui/$(id -u)/$LABEL && rm $PLIST"
echo "（Mac 睡眠时错过的排程，会在唤醒后补跑一次）"
