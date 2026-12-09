#!/usr/bin/env bash
# 三分钟跑通：先自测，再测真站。
set -e
PORT=${PORT:-8811}

echo "== 1. 启动对照服务器（良性）"
python mockrelay.py --port "$PORT" &
MOCK=$!
sleep 2

echo "== 2. 用 quick 模式检测对照服务器"
python run_cli.py --base "http://127.0.0.1:$PORT" --model gpt-6-sol \
  --mode quick --out out_selftest --quiet

echo "== 3. 报告：out_selftest/report.html"
kill $MOCK 2>/dev/null || true

cat <<'TIP'

对照服务器应该拿到 95 分以上、0 项致命。
如果你看到这两个数字对不上，说明环境有问题，先别拿去测真站。

测真站：
  python run_cli.py --base https://your-relay.example/v1 --key sk-xxx \
      --model gpt-6-sol --mode quick --out out_site
TIP
