#!/bin/zsh
set -euo pipefail

APP_NAME="Receipt Printer"
APP_ID="receipt-printer"
START_PORT="${PORT:-4317}"
PORT_SPAN=40
PORT="$START_PORT"
URL=""
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
RUN_DIR="$APP_DIR/.run"
PID_FILE="$RUN_DIR/${APP_ID}.pid"
LOG_FILE="$RUN_DIR/${APP_ID}.log"
PORT_FILE="$RUN_DIR/${APP_ID}.port"

mkdir -p "$RUN_DIR"

alert() {
  osascript -e "display alert \"$APP_NAME\" message \"$1\""
}

process_details() {
  local pid="$1"
  ps eww -p "$pid" -o command= 2>/dev/null || ps -p "$pid" -o command= 2>/dev/null || true
}

matches_app_process() {
  local pid="$1"
  local details
  details="$(process_details "$pid")"
  [[ -n "$details" ]] || return 1
  [[ "$details" == *"ADE_APPS_LAUNCHER_ID=$APP_ID"* ]] && return 0
  [[ "$details" == *"server.py"* ]] && [[ "$details" == *"$APP_DIR"* ]]
}

stop_pid_if_matches() {
  local pid="$1"
  if [[ -n "${pid:-}" ]] && kill -0 "$pid" 2>/dev/null && matches_app_process "$pid"; then
    kill "$pid" 2>/dev/null || true
    sleep 0.8
    kill -9 "$pid" 2>/dev/null || true
  fi
}

stop_previous_app() {
  if [[ -f "$PID_FILE" ]]; then
    stop_pid_if_matches "$(cat "$PID_FILE" 2>/dev/null || true)"
    rm -f "$PID_FILE"
  fi
}

port_owner_pid() {
  local port="$1"
  lsof -nP -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true
}

choose_port() {
  local candidate limit pids pid
  limit=$((START_PORT + PORT_SPAN - 1))

  for (( candidate = START_PORT; candidate <= limit; candidate++ )); do
    pids="$(port_owner_pid "$candidate")"
    if [[ -z "${pids:-}" ]]; then
      PORT="$candidate"
      URL="http://127.0.0.1:${PORT}/"
      echo "$PORT" > "$PORT_FILE"
      return 0
    fi

    for pid in ${(f)pids}; do
      [[ -n "${pid:-}" ]] || continue
      if matches_app_process "$pid"; then
        stop_pid_if_matches "$pid"
      fi
    done

    pids="$(port_owner_pid "$candidate")"
    if [[ -z "${pids:-}" ]]; then
      PORT="$candidate"
      URL="http://127.0.0.1:${PORT}/"
      echo "$PORT" > "$PORT_FILE"
      return 0
    fi
  done

  alert "No free port found from $START_PORT through $limit."
  exit 1
}

find_python() {
  if [[ -x "$APP_DIR/.venv/bin/python" ]]; then
    echo "$APP_DIR/.venv/bin/python"
    return 0
  fi
  if command -v python3 >/dev/null 2>&1; then
    echo "$(command -v python3)"
    return 0
  fi
  return 1
}

ensure_environment() {
  cd "$APP_DIR"
  if [[ ! -x "$APP_DIR/.venv/bin/python" ]]; then
    if ! command -v python3 >/dev/null 2>&1; then
      alert "No usable Python interpreter was found."
      exit 1
    fi
    python3 -m venv .venv >> "$LOG_FILE" 2>&1 || {
      open -a "TextEdit" "$LOG_FILE" >/dev/null 2>&1 || true
      alert "Could not create the Receipt Printer Python environment. A log file has been opened."
      exit 1
    }
  fi

  if ! "$APP_DIR/.venv/bin/python" -c "import bleak, PIL, usb.core" >/dev/null 2>&1; then
    "$APP_DIR/.venv/bin/python" -m pip install -r "$APP_DIR/requirements.txt" >> "$LOG_FILE" 2>&1 || {
      open -a "TextEdit" "$LOG_FILE" >/dev/null 2>&1 || true
      alert "Could not install Receipt Printer dependencies. A log file has been opened."
      exit 1
    }
  fi
}

start_server() {
  local python_bin
  python_bin="$(find_python)" || {
    alert "No usable Python interpreter was found."
    exit 1
  }

  cd "$APP_DIR"
  : > "$LOG_FILE"

  nohup env ADE_APPS_LAUNCHER_ID="$APP_ID" PORT="$PORT" "$python_bin" server.py >> "$LOG_FILE" 2>&1 &
  local new_pid=$!
  echo "$new_pid" > "$PID_FILE"
}

wait_until_ready() {
  for _ in {1..30}; do
    if curl -s "$URL" >/dev/null 2>&1; then
      return 0
    fi
    sleep 0.2
  done
  return 1
}

main() {
  : > "$LOG_FILE"
  ensure_environment
  stop_previous_app
  choose_port
  start_server

  if wait_until_ready; then
    open "$URL"
    exit 0
  fi

  open -a "TextEdit" "$LOG_FILE" >/dev/null 2>&1 || true
  alert "The receipt printer server did not start. A log file has been opened."
  exit 1
}

main "$@"
