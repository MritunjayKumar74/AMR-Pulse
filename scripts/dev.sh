#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
BACKEND_DIR="$REPO_ROOT/backend"
FRONTEND_DIR="$REPO_ROOT/frontend"

HOST="127.0.0.1"
BACKEND_PORT="8000"
FRONTEND_PORT="5173"
RUN_BACKEND=1
RUN_FRONTEND=1

usage() {
  cat <<'EOF'
Usage: scripts/dev.sh [OPTIONS]

Start AMR Pulse local backend (FastAPI/uvicorn) and frontend (Vite) dev servers.

Options:
  --backend-only          Start only the FastAPI backend
  --frontend-only         Start only the Vite frontend
  --host <ip>             Bind host for backend and frontend (default: 127.0.0.1)
  --backend-port <port>   Backend port (default: 8000)
  --frontend-port <port>  Frontend port (default: 5173)
  -h, --help              Show this help message and exit

Environment:
  AMR_PYTHON              Optional Python interpreter override
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --backend-only)
      RUN_FRONTEND=0
      shift
      ;;
    --frontend-only)
      RUN_BACKEND=0
      shift
      ;;
    --host)
      [[ $# -ge 2 ]] || { echo "Error: --host requires an argument" >&2; exit 1; }
      HOST="$2"
      shift 2
      ;;
    --backend-port)
      [[ $# -ge 2 ]] || { echo "Error: --backend-port requires an argument" >&2; exit 1; }
      BACKEND_PORT="$2"
      shift 2
      ;;
    --frontend-port)
      [[ $# -ge 2 ]] || { echo "Error: --frontend-port requires an argument" >&2; exit 1; }
      FRONTEND_PORT="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Error: Unknown option '$1'" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ "$RUN_BACKEND" -eq 0 && "$RUN_FRONTEND" -eq 0 ]]; then
  echo "Error: --backend-only and --frontend-only cannot be used together." >&2
  exit 1
fi

select_python() {
  if [[ -n "${AMR_PYTHON:-}" ]]; then
    echo "$AMR_PYTHON"
    return
  fi
  if [[ -x "/home/prtyksh/tools/.venv/bin/python" ]]; then
    echo "/home/prtyksh/tools/.venv/bin/python"
    return
  fi
  if [[ -x "$BACKEND_DIR/.venv/bin/python" ]]; then
    echo "$BACKEND_DIR/.venv/bin/python"
    return
  fi
  command -v python3 || true
}

PYTHON_BIN=""
if [[ "$RUN_BACKEND" -eq 1 ]]; then
  PYTHON_BIN="$(select_python)"
  if [[ -z "$PYTHON_BIN" || ! -x "$PYTHON_BIN" ]]; then
    echo "Error: No usable Python interpreter found. Set AMR_PYTHON or create backend/.venv." >&2
    exit 1
  fi
  if ! "$PYTHON_BIN" -c "import uvicorn" >/dev/null 2>&1; then
    echo "Error: uvicorn is not installed in $PYTHON_BIN" >&2
    exit 1
  fi
fi

if [[ "$RUN_FRONTEND" -eq 1 ]]; then
  if ! command -v npm >/dev/null 2>&1; then
    echo "Error: npm not found in PATH." >&2
    exit 1
  fi
fi

PIDS=()
CLEANED_UP=0

cleanup() {
  if [[ "$CLEANED_UP" -eq 1 ]]; then
    return
  fi
  CLEANED_UP=1

  for pid in "${PIDS[@]:-}"; do
    if kill -0 "$pid" 2>/dev/null; then
      kill -TERM "$pid" 2>/dev/null || true
      pkill -TERM -P "$pid" 2>/dev/null || true
    fi
  done

  sleep 0.5

  for pid in "${PIDS[@]:-}"; do
    if kill -0 "$pid" 2>/dev/null; then
      kill -KILL "$pid" 2>/dev/null || true
      pkill -KILL -P "$pid" 2>/dev/null || true
    fi
    wait "$pid" 2>/dev/null || true
  done
}

trap cleanup INT TERM EXIT

if [[ "$RUN_BACKEND" -eq 1 ]]; then
  echo "Starting AMR Pulse backend at http://$HOST:$BACKEND_PORT (Python: $PYTHON_BIN)"
  (
    cd "$BACKEND_DIR"
    exec "$PYTHON_BIN" -m uvicorn app.main:app --host "$HOST" --port "$BACKEND_PORT"
  ) &
  PIDS+=("$!")
fi

if [[ "$RUN_FRONTEND" -eq 1 ]]; then
  echo "Starting AMR Pulse frontend at http://$HOST:$FRONTEND_PORT"
  (
    cd "$FRONTEND_DIR"
    exec npm run dev -- --host "$HOST" --port "$FRONTEND_PORT"
  ) &
  PIDS+=("$!")
fi

EXIT_CODE=0
if [[ "${#PIDS[@]}" -eq 1 ]]; then
  wait "${PIDS[0]}" || EXIT_CODE=$?
else
  wait -n "${PIDS[@]}" || EXIT_CODE=$?
fi

exit "$EXIT_CODE"
