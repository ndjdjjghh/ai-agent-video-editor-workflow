#!/bin/bash
# Used by "My Video Editor.app": site.sh start | stop | busy. The website listens on this computer only.
. "$(dirname "$0")/env.sh"
APP="$BASE/app"; RUN="$BASE/run"; LOG="$BASE/logs/website.log"
mkdir -p "$RUN" "$BASE/logs"
fail() { echo "$*" >&2; exit 1; }
PID=$(cat "$RUN/pid" 2>/dev/null); PORT=$(cat "$RUN/port" 2>/dev/null)
# After a restart of the Mac the old number can belong to another program: check that it is ours
running() { case "$PID" in ''|*[!0-9]*) return 1;; esac; ps -p "$PID" -o command= 2>/dev/null | grep -qF "$APP/web/server.py"; }
answers() { curl -q -s --noproxy '*' -m 5 "http://127.0.0.1:$PORT/" 2>/dev/null | grep -q 'src="/app.js"'; }

case "$1" in
start)
  if ! running; then
    [ -f "$BASE/data/password.json" ] || fail "တပ်ဆင်တာ မပြီးသေးပါ။ Setup ဖိုင်ကို ပြန်ဖွင့်ပါ။"
    cd "$APP" && PORT=$(python mac/port.py) && [ -n "$PORT" ] || fail "Website ကို ဖွင့်လို့ မရပါ။ RECOVERY ဖိုင်ထဲက “တပ်ပြီးသား editor ပျက်သွားရင်” ကို ဖတ်ပါ။"
    PORT=$PORT nohup python "$APP/web/server.py" >"$LOG" 2>&1 </dev/null &
    PID=$!
    echo "$PID" >"$RUN/pid"; echo "$PORT" >"$RUN/port"
    # Keep the Mac from falling asleep by itself in the middle of a video. Ends together with the website.
    if command -v caffeinate >/dev/null; then nohup caffeinate -i -w "$PID" >/dev/null 2>&1 </dev/null & fi
  fi
  n=0
  until answers; do
    n=$((n + 1))
    [ $n -lt 60 ] && kill -0 "$PID" 2>/dev/null || fail "Website မပွင့်ပါ။ App ကို ပိတ်ပြီး ပြန်ဖွင့်ကြည့်ပါ။ မရသေးရင် Mac ကို restart လုပ်ပါ။ ($LOG)"
    sleep 1
  done
  open "http://127.0.0.1:$PORT/"
  ;;
busy)
  if running && pgrep -P "$PID" >/dev/null; then
    echo "Video လုပ်နေတုန်း ဖြစ်ပါတယ်။ အခု ပိတ်ရင် ဒီ video ကို အစက ပြန်လုပ်ရပါမယ်။"
    printf '\n%s\n' "Keep working = ဆက်လုပ်မယ်၊ Stop = ပိတ်မယ်"
  fi
  ;;
stop)
  if running; then
    kids=$(pgrep -P "$PID"); kill "$PID" 2>/dev/null
    n=0; while running && [ $n -lt 12 ]; do sleep 1; n=$((n + 1)); done
    if running; then kill -9 "$PID" 2>/dev/null; fi
    for k in $kids; do kill -9 -- "-$k" 2>/dev/null; done      # an editing job is the leader of its own group
  fi
  rm -f "$RUN/pid"
  ;;
*) fail "site.sh start | stop | busy";;
esac
exit 0
