#!/bin/zsh
set -eu
cd "${0:A:h}"
py="../.venv/bin/python"
if [[ ! -x "$py" ]]; then
  python3 -m venv ../.venv
fi
if ! "$py" -c 'import fastapi, langgraph, langchain_core, faiss, pypdf, httpx, pymysql, redis, uvicorn' 2>/dev/null; then
  "$py" -m pip install -r requirements.txt
fi
print '请在浏览器打开 http://127.0.0.1:8766 ，按 Ctrl+C 停止服务。'
if [[ "${1:-}" == "--online" ]]; then
  shift
  export CABIN_ONLINE=1
  exec "$py" model_client.py "$@"
fi
export CABIN_ONLINE=0
exec "$py" server.py
