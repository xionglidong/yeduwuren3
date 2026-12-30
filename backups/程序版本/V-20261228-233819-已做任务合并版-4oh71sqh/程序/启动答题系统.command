#!/bin/bash
set -eu
cd "/Users/yeduwuren/Desktop/yeduwuren_nest-main_副本"
base=http://127.0.0.1:18002
ready() {
  [[ "$(/usr/bin/curl --noproxy '*' -fs --max-time 2 "$base/local-ready")" == "yeduwuren-local" ]]
}
if ! ready; then
  echo "正在连接原答题系统，请稍候…"
  "/Users/yeduwuren/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node" .local-start/local.cjs &
  service=$!
  for attempt in {1..60}; do
    if ready; then break; fi
    if ! kill -0 "$service" 2>/dev/null; then break; fi
    sleep 0.25
  done
fi
if ! ready; then
  echo "启动失败，请将此窗口截图发给我。"
  exit 1
fi
if [[ "${1:-}" != "--test" ]]; then
  /usr/bin/open -a "Google Chrome" "$base/"
fi
if [[ -n "${service:-}" ]]; then
  trap 'kill "$service" 2>/dev/null || true' HUP INT TERM
  wait "$service"
fi
