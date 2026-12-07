#!/usr/bin/env sh
# W-CONNECT DEMO MODE 실행 (Linux/macOS)
#   ./start-demo.sh            실행
#   ./start-demo.sh --reset    데모 데이터 초기화 후 실행
# 사전 준비: python3.12 + python3.12-venv (Rocky Linux 9: dnf install python3.12)
set -e
cd "$(dirname "$0")"
PY=$(command -v python3.12 || command -v python3 || true)
[ -z "$PY" ] && { echo "Python 3.12가 필요합니다"; exit 1; }
exec "$PY" scripts/demo.py "$@"
