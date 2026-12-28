#!/bin/bash
# Sets up the private AI Video Editor website on this Mac. Needed once. V5.
#  - It asks before it installs anything.
#  - Everything goes into one folder, VideoEditorWebsite, in your home folder, plus one small app in ~/Applications.
#  - It never asks for the Mac password and changes no security setting.
#  - Every download is checked against a known fingerprint (sha256; the caption packages: sha512) before it is used.
#  - A finished installation is never replaced, and a folder or app that this version did not make is never touched.
#  - If it was interrupted, open it again: it goes on from there. It deletes only its own unfinished downloads.
# Must work with the old bash 3.2 of macOS: write ${NAME}, not $NAME, directly before Burmese or other non-English letters.
TITLE="My Video Editor"
HERE=$(cd "$(dirname "$0")" 2>/dev/null && pwd) || HERE=
VERSION=v5
say() { printf '\n%s\n' "$*"; }

# ---- windows. Text goes in as an argument, never as program code
box() { # text, buttons joined with |, icon  ->  the chosen button, or nothing when cancelled
  osascript - "$1" "$2" "$3" "$TITLE" 2>/dev/null <<'A'
on run argv
	set AppleScript's text item delimiters to "|"
	set b to text items of (item 2 of argv)
	set AppleScript's text item delimiters to ""
	try
		activate
	end try
	if item 3 of argv is "stop" then
		set r to display dialog (item 1 of argv) with title (item 4 of argv) buttons b default button (count of b) with icon stop
	else
		set r to display dialog (item 1 of argv) with title (item 4 of argv) buttons b default button (count of b) with icon note
	end if
	return button returned of r
end run
A
}
hidden() { # text  ->  what was typed; it is shown only as dots
  osascript - "$1" "$TITLE" 2>/dev/null <<'A'
on run argv
	try
		activate
	end try
	set r to display dialog (item 1 of argv) with title (item 2 of argv) default answer "" buttons {"Cancel", "OK"} default button 2 cancel button 1 with hidden answer
	return text returned of r
end run
A
}
stop() { # Burmese for the window, English for this one
  printf '\n✗ %s\n' "$2"
  box "$1

ဘာလုပ်ရမလဲ မသိရင် RECOVERY ဆိုတဲ့ ဖိုင်ကို ဖတ်ပါ။ ဒါမှမဟုတ် ဒီ window ကို ဓာတ်ပုံရိုက်ပြီး ပို့ပါ။" "OK" stop >/dev/null
  exit 1
}

echo "AI Video Editor - setup"
echo "Windows with Burmese text will guide you. You do not have to type anything here."

# ---- is this Mac suitable? Nothing is changed up to the question below
[ "$(uname -s)" = Darwin ] || { echo "✗ This file is for a Mac."; exit 1; }
[ "$(id -u)" != 0 ] || { echo "✗ Do not use sudo. Open the file by double-clicking it."; exit 1; }
[ -n "$HERE" ] && [ -r "$HERE/editor/mac/env.sh" ] || stop "လိုအပ်တဲ့ ဖိုင်တွေကို မဖတ်နိုင်ပါ။

ZIP ကို အရင် ဖြည်ပြီး၊ ဖြည်လို့ရလာတဲ့ folder ထဲက Setup ကို ဖွင့်ပါ။ Mac က Downloads folder ကို ဖတ်ခွင့် မေးရင် Allow ကို နှိပ်ပါ။" "The editor folder next to this file cannot be read."
MACOS=$(sw_vers -productVersion)
if [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ]; then CHIP=arm64; else CHIP=x86_64; fi
[ "${MACOS%%.*}" -ge 14 ] 2>/dev/null || stop "ဒီ Mac ရဲ့ macOS က ${MACOS} ဖြစ်ပါတယ်။ macOS 14 (Sonoma) သို့မဟုတ် အသစ် လိုပါတယ်။

ဘာမှ မတပ်ရသေးပါ၊ ဘာမှ မပြောင်းရသေးပါ။" "macOS 14 or newer is needed. This Mac has ${MACOS}. Nothing was changed."
case "$HOME" in ""|/|*[[:space:]]*) stop "Home folder ရဲ့ နာမည်မှာ space ပါနေလို့ ဆက်မလုပ်နိုင်ပါ။ ဘာမှ မပြောင်းရသေးပါ။" "The home folder has a space in its name. Nothing was changed.";; esac
. "$HERE/editor/mac/env.sh"
SRC="$HERE/editor"; LOCK="$SRC/mac/$CHIP"; T="$BASE/tools"
MARK="$BASE/.made-by-video-editor-setup"; DONE="$BASE/.finished"; STAMP="$T/.done"; HALF="$T/.env-unfinished"
LOGFILE="setup-$(date +%Y%m%d-%H%M%S).log"; LOG="$BASE/logs/$LOGFILE"
[ ! -L "$BASE" ] || stop "VideoEditorWebsite က တခြားနေရာကို ညွှန်ထားတဲ့ link ဖြစ်နေလို့ ဆက်မလုပ်ပါ။ ဘာမှ မပြောင်းရသေးပါ။" "$BASE is a link. Nothing was changed."
if [ -e "$BASE" ] && [ -n "$(ls -A "$BASE" 2>&1)" ] && [ "$(cat "$MARK" 2>/dev/null)" != "$VERSION" ]; then      # an empty folder is fine
  stop "VideoEditorWebsite ဆိုတဲ့ folder တစ်ခု ရှိနှင့်နေပါတယ်။ ဒီ Setup က လုပ်ထားတာ မဟုတ်လို့ မထိပါ။ ဘာမှ မပြောင်းရသေးပါ။" "$BASE exists and was not made by this version. It was not touched."
fi
for d in "$BASE"/* "$BASE"/.[a-z]* "$BASE"/tools/* "$BASE"/tools/.[a-z]* "$BASE"/logs/* "$BASE"/data/*; do
  [ ! -L "$d" ] || stop "VideoEditorWebsite ထဲမှာ link တစ်ခု ရှိနေလို့ ဆက်မလုပ်ပါ။" "$d is a link. Nothing was changed."
done
APPDIR="$HOME/Applications"; APPFILE="$APPDIR/$TITLE.app"
# An app is never replaced. One that shows, by its own program text, that this setup made it is kept and used
ours() { [ ! -L "$1" ] && osadecompile "$1" 2>/dev/null | grep -F "VideoEditorWebsite/app/mac/site.sh" >/dev/null; }
if { [ -e "$APPFILE" ] || [ -L "$APPFILE" ]; } && ! ours "$APPFILE"; then
  stop "“${TITLE}” ဆိုတဲ့ app တစ်ခု ရှိနှင့်နေပါတယ်။ ဒီ Setup က လုပ်ထားတာ မဟုတ်လို့ မထိပါ။ ဘာမှ မပြောင်းရသေးပါ။" "$APPFILE exists and was not made by this setup. It was not touched."
fi

WANT=$(cat "$LOCK"/* "$SRC/mac/package-lock.json" | shasum -a 256 | cut -d' ' -f1)
read -r BURL BSHA BDIR <"$LOCK/browser.txt"
have_env() { [ "$(cat "$STAMP" 2>/dev/null)" = "$WANT" ] && [ -x "$ENV/bin/python" ] && [ -x "$ENV/bin/node" ] && [ -x "$BASE/bin/ffmpeg" ]; }
have_node() { [ -f "$BASE/node_modules/playwright/package.json" ]; }
have_browser() { [ -f "$BASE/browsers/$BDIR/INSTALLATION_COMPLETE" ]; }

FIRST=1; YES=Install
if [ -f "$DONE" ]; then
  FIRST=; YES="New password"
  Q="Editor က တပ်ပြီးသားပါ။ Program တွေကို ပြန်မတပ်ပါ၊ မပြောင်းပါ။ သင့် video တွေကို မထိပါ။

Website password ကို အသစ်ပြောင်းချင်ရင် New password ကို နှိပ်ပါ။ မပြောင်းချင်ရင် Cancel နှိပ်ပါ။"
else
  # The same look-only check that can be opened by itself, once more right before anything is written
  /bin/bash "$HERE/Check-My-Mac.command" --from-setup || stop "Mac ကို စစ်ကြည့်တာ FAIL ပါနေပါတယ်။ Terminal window ထဲက FAIL ဆိုတဲ့ စာကြောင်းကို ကြည့်ပါ။

ဘာမှ မတပ်ရသေးပါ၊ ဘာမှ မပြောင်းရသေးပါ။" "The check above found a FAIL. Nothing was changed."
  Q="အောက်ပါ အခမဲ့ program တွေကို တပ်ပါမယ်။

• Python, Node.js (website အတွက်)
• FFmpeg (video ဖြတ်ဖို့)
• စာတန်းဆွဲတဲ့ browser
• မြန်မာစကား နားထောင်တဲ့ AI

အင်တာနက် သုံးမယ့်ပမာဏ: 1.5 GB လောက်
Mac ထဲက နေရာ: 4 GB လောက်

အားလုံးကို VideoEditorWebsite ဆိုတဲ့ folder တစ်ခုထဲမှာပဲ ထားပါမယ်။ Mac password မတောင်းပါ။ Mac ရဲ့ လုံခြုံရေး setting တွေကို မပြောင်းပါ။ သင့် backup ZIP တွေကို မထိပါ။

တပ်မလား?"
fi
[ "$(box "$Q" "Cancel|$YES" note)" = "$YES" ] || { say "Cancelled. Nothing was changed."; exit 0; }

# ---- from here on something is written, and only inside $BASE until the app is made
mkdir -p "$BASE" && echo "$VERSION" >"$MARK" && mkdir -p "$BASE/logs" "$T" "$BASE/bin" "$BASE/models" "$BASE/data" && chmod 700 "$BASE" "$BASE/data" || stop "Folder လုပ်လို့ မရပါ။" "Could not make $BASE"
OTHER=$(cat "$BASE/.setup-pid" 2>/dev/null)
if [ -n "$OTHER" ] && ps -p "$OTHER" -o command= 2>/dev/null | grep -q "Setup.command"; then
  stop "Setup က တခြား window မှာ လုပ်နေပါတယ်။ အဲဒါ ပြီးအောင် စောင့်ပါ။" "Setup is already running in another window."
fi
echo $$ >"$BASE/.setup-pid"
ended() { # also when the window is closed in the middle
  RC=$?; rm -f "$BASE/.setup-pid"
  [ "$RC" = 0 ] && return
  echo "== stopped with $RC $(date)" >>"$LOG"
  printf '\nSetup stopped before the end. Your own files were not touched.\nWhat to do: read RECOVERY.html (next to Setup). Usually: check the internet, then open Setup again; it goes on from here.\nDetails: %s\n' "$LOG"
}
trap ended EXIT; trap 'exit 129' HUP; trap 'exit 130' INT; trap 'exit 143' TERM
echo "== $(date) macOS $MACOS $CHIP" >>"$LOG"
if command -v caffeinate >/dev/null; then caffeinate -i -w $$ & fi
net() { stop "$1 ကို မတပ်နိုင်ခဲ့ပါ။ အင်တာနက်ကို စစ်ပြီး Setup ကို ပြန်ဖွင့်ပါ။

ခဏခဏ ဖြစ်နေရင် ဒီဖိုင်ကို ပို့ပေးပါ: VideoEditorWebsite > logs > ${LOGFILE}" "Failed: $1. Details: $LOG"; }

same() { [ "$(shasum -a 256 "$2" 2>/dev/null | cut -d' ' -f1)" = "$1" ]; }
get() { curl -q -fL --retry 3 --connect-timeout 20 --speed-limit 1000 --speed-time 60 --proto '=https' --progress-bar "$@"; }
fetch() { # address, fingerprint, file. Continues a broken download; only the exact known file gets its real name
  same "$2" "$3" && return
  if ! same "$2" "$3.part"; then
    get -C - -o "$3.part" "$1"
    case $? in
      0) ;;
      22|33|36) rm -f "$3.part"; get -o "$3.part" "$1" || return 1;;      # it cannot be continued: start again
      *) return 1;;
    esac
  fi
  same "$2" "$3.part" || { rm -f "$3.part"; echo "$1 is not the expected file" >>"$LOG"; return 1; }
  mv -f "$3.part" "$3"
}

if [ -f "$BASE/app/mac/site.sh" ]; then
  [ -z "$(/bin/bash "$BASE/app/mac/site.sh" busy)" ] || stop "Video တစ်ခု လုပ်နေတုန်းပါ။ ပြီးမှ Setup ကို ပြန်ဖွင့်ပါ။" "A video is being made. Try again when it is finished."
  /bin/bash "$BASE/app/mac/site.sh" stop
fi
if [ -n "$FIRST" ]; then
# When an earlier Setup was ended by force, the download that it had started can still be running and writing into the same folders
if pgrep -f "$BASE/" >/dev/null; then
  stop "အရင်က ရပ်သွားတဲ့ Setup ရဲ့ download တစ်ခု နောက်ကွယ်မှာ လုပ်နေတုန်းပါ။ ၁၀ မိနစ်လောက် စောင့်ပြီး Setup ကို ပြန်ဖွင့်ပါ။ ဒီစာ ထပ်ပေါ်ရင် Mac ကို restart လုပ်ပြီးမှ ပြန်ဖွင့်ပါ။" "A program of an earlier, interrupted Setup is still running. Wait 10 minutes, or restart the Mac, then open Setup again."
fi
say "[1/6] Copying the editor"
same_app() { # the copy is there and every file in it is the same as in the package
  [ -d "$BASE/app" ] && (cd "$SRC" && find . -type f ! -name .DS_Store ! -path '*/__pycache__/*' | while IFS= read -r f; do cmp -s "$f" "$BASE/app/$f" || exit 1; done)
}
if ! same_app; then
  # Copied beside it first, then moved to its place. A different older copy is kept, not deleted
  rm -rf "${BASE:?}/app.new"
  mkdir "$BASE/app.new" && cp -R "$SRC/." "$BASE/app.new/" >>"$LOG" 2>&1 || stop "ဖိုင်တွေ ကူးလို့ မရပါ။ Mac က Downloads folder ကို ဖတ်ခွင့် မေးရင် Allow ကို နှိပ်ပါ။" "Copying failed. Details: $LOG"
  if [ -e "$BASE/app" ]; then mv "$BASE/app" "$BASE/app-before-$(date +%Y%m%d-%H%M%S)" || stop "ဖိုင်တွေ ကူးလို့ မရပါ။" "The older copy could not be moved aside."; fi
  mv "$BASE/app.new" "$BASE/app" || stop "ဖိုင်တွေ ကူးလို့ မရပါ။" "Copying failed. Details: $LOG"
fi
LOCK="$BASE/app/mac/$CHIP"
mkdir -p "$T/pack-home"

if ! have_env; then
  PACK="$T/installer.tar.bz2"
  # Python cannot be moved after it was made, so an unfinished one is known by the file .env-unfinished. Only that is deleted
  if [ -e "$ENV" ]; then
    [ -f "$HALF" ] || stop "tools ဆိုတဲ့ folder ထဲမှာ မသိတဲ့ ဖိုင်တွေ ရှိနေလို့ မဖျက်ဘဲ ရပ်လိုက်ပါတယ်။" "$ENV exists and is not marked as unfinished. It was not touched."
    rm -rf "${BASE:?}/tools/env"
  fi
  rm -f "$STAMP"; : >"$HALF"
  say "[2/6] Python, Node.js and video tools (about 140 MB)"
  read -r URL SHA <"$LOCK/installer.txt"
  fetch "$URL" "$SHA" "$PACK" || net "Python"
  tar -xjf "$PACK" -C "$T" bin/micromamba >>"$LOG" 2>&1 || net "Python"
  # The three installers get an empty home of their own: they write nothing outside this folder and read no personal settings or logins
  HOME="$T/pack-home" MAMBA_ROOT_PREFIX="$T/pack-cache" "$T/bin/micromamba" create -y --no-rc -p "$ENV" -f "$LOCK/tools.lock" >>"$LOG" 2>&1 || net "Python"

  say "[3/6] Editing and website packages (a few minutes)"
  packs() { HOME="$T/pack-home" PIP_CONFIG_FILE=/dev/null python -m pip install --disable-pip-version-check --cache-dir "$T/pack-pip" --no-input --require-hashes --progress-bar off "$@" >>"$LOG" 2>&1; }
  packs --only-binary :all: -r "$LOCK/python.lock" || net "AI packages"
  # Whisper exists only as source text. It is packed here with the setuptools that was checked above, not with a freshly fetched one
  [ ! -f "$LOCK/whisper.lock" ] || packs --no-deps --no-build-isolation -r "$LOCK/whisper.lock" || net "Whisper"
  # This FFmpeg can also convert the HDR colours of iPhone videos
  FF=$(python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())' 2>>"$LOG") && [ -x "$FF" ] && ln -sf "$FF" "$BASE/bin/ffmpeg" || net "FFmpeg"
  echo "$WANT" >"$STAMP"
else
  say "[2-3/6] Programs: already here"
fi
rm -f "$HALF"

say "[4/6] Caption drawing browser (about 100 MB)"
if ! have_node; then
  rm -rf "${BASE:?}/tools/node.new"
  mkdir "$T/node.new" && cp "$BASE/app/mac/package.json" "$BASE/app/mac/package-lock.json" "$T/node.new/" &&
    (cd "$T/node.new" && HOME="$T/pack-home" npm_config_cache="$T/pack-npm" npm_config_userconfig=/dev/null npm ci --ignore-scripts --no-audit --no-fund >>"$LOG" 2>&1) &&
    [ ! -e "$BASE/node_modules" ] && mv "$T/node.new/node_modules" "$BASE/node_modules" || net "စာတန်းဆွဲတဲ့ browser"
fi
if ! have_browser; then
  fetch "$BURL" "$BSHA" "$T/browser.zip" || net "စာတန်းဆွဲတဲ့ browser"
  rm -rf "${BASE:?}/browsers.new"
  mkdir -p "$BASE/browsers.new" "$BASE/browsers" && unzip -q "$T/browser.zip" -d "$BASE/browsers.new" >>"$LOG" 2>&1 && : >"$BASE/browsers.new/INSTALLATION_COMPLETE" &&
    [ ! -e "$BASE/browsers/$BDIR" ] && mv "$BASE/browsers.new" "$BASE/browsers/$BDIR" || net "စာတန်းဆွဲတဲ့ browser"
fi
rm -rf "${BASE:?}/tools/pack-cache" "${BASE:?}/tools/pack-npm" "${BASE:?}/tools/pack-pip" "${BASE:?}/tools/pack-home" \
  "${BASE:?}/tools/node.new" "${BASE:?}/tools/installer.tar.bz2" "${BASE:?}/tools/browser.zip"          # used-up downloads

say "[5/6] Speech and picture AI (about 800 MB). Unpacking it can take several minutes with nothing moving here. That is normal."
cd "$BASE/app" || exit 1
python "$BASE/app/mac/models.py" 2>&1 | tee -a "$LOG"
[ "${PIPESTATUS[0]}" = 0 ] || net "မြန်မာစကား နားထောင်တဲ့ AI"

say "[6/6] Checking everything"
again() { # marks the programs as unfinished, so that the next try makes them new. Always answers "no"
  rm -f "$STAMP"; : >"$HALF"; rm -rf "${BASE:?}/browsers.new" "${BASE:?}/tools/node.new"
  mv "$BASE/browsers/$BDIR" "$BASE/browsers.new"; mkdir "$T/node.new" && mv "$BASE/node_modules" "$T/node.new/"
  return 1
}
python editor.py doctor 2>&1 | tee -a "$LOG"
[ "${PIPESTATUS[0]}" = 0 ] || again || stop "တပ်ပြီးပေမယ့် စစ်ဆေးမှု မအောင်ပါ။

Setup ကို ပြန်ဖွင့်ပါ၊ program တွေကို အသစ် ပြန်တပ်ပေးပါမယ်။ ထပ်ဖြစ်ရင် Terminal window ကို ဓာတ်ပုံရိုက်ပြီး ပို့ပေးပါ။" "The check found a problem. See 'How to fix' above. Details: $LOG"
fi
cd "$BASE/app" || exit 1

# ---- the website password. It is passed on through a pipe: never on a command line, in a file or in the log
NEWPW=1
if [ -n "$FIRST" ] && [ -f "$BASE/data/password.json" ]; then
  [ "$(box "Website password ရှိပြီးသားပါ။ အဟောင်းကို ဆက်သုံးမလား၊ အသစ် ပြောင်းမလား?

Keep = အဟောင်း၊ New password = အသစ်" "New password|Keep" note)" = "New password" ] || NEWPW=
fi
if [ -n "$NEWPW" ]; then
  NOTE=""; TRY=0
  while :; do
    TRY=$((TRY + 1))
    if [ "$TRY" -gt 8 ] || ! A=$(hidden "${NOTE}Website အတွက် password အသစ် ရိုက်ပါ။

• အနည်းဆုံး ၁၂ လုံး
• Mac password နဲ့ မတူပါစေနဲ့
• စာရွက်မှာ ရေးမှတ်ထားပါ"); then
      [ ! -f "$BASE/data/password.json" ] || { NEWPW=; break; }          # the old one stays
      stop "Password မရွေးရသေးပါ။ Setup ကို ပြန်ဖွင့်ပြီး password ရွေးပါ။ တပ်ပြီးသားတွေကို ပြန်မတပ်ပါ။" "No password was chosen. Open this file again to choose one."
    fi
    [ "${#A}" -ge 12 ] || { NOTE="⚠️ တိုလွန်းပါတယ်။

"; continue; }
    B=$(hidden "အဲဒီ password ကိုပဲ နောက်တစ်ခါ ရိုက်ပါ။") || { NOTE=""; continue; }
    [ "$A" = "$B" ] || { NOTE="⚠️ ၂ ခါ ရိုက်တာ မတူပါ။

"; continue; }
    printf '%s\n' "$A" | python web/server.py password - >>"$LOG" 2>&1 && break
    NOTE="⚠️ သိမ်းလို့ မရပါ။ ပြန်ရိုက်ပါ။

"
  done
  unset A B
fi

# ---- the app, made here on this Mac from the readable text in app.applescript. An app that is already there stays
if [ ! -e "$APPFILE" ] && [ ! -L "$APPFILE" ]; then
  APPNEW=$(mktemp -d "$BASE/app-new.XXXXXX") && mkdir -p "$APPDIR" &&
    osacompile -s -o "$APPNEW/$TITLE.app" "$BASE/app/mac/app.applescript" >>"$LOG" 2>&1 ||
    stop "App လုပ်လို့ မရပါ။ ဒီဖိုင်ကို ပို့ပေးပါ: VideoEditorWebsite > logs > ${LOGFILE}" "The app could not be made. Details: $LOG"
  mv -n "$APPNEW/$TITLE.app" "$APPDIR/" && [ ! -e "$APPNEW/$TITLE.app" ] || stop "App ကို Applications ထဲ ထည့်လို့ မရပါ။ Setup ကို ပြန်ဖွင့်ပါ။" "The app could not be put into $APPDIR"
  rm -rf "${BASE:?}"/app-new.??????            # leftovers of this and an interrupted setup
fi
if [ -z "$FIRST" ]; then
  if [ -n "$NEWPW" ]; then say "✓ The new password is saved."; R="Password အသစ် သိမ်းပြီးပါပြီ။"; else say "The old password stays."; R="Password အဟောင်းပဲ ဆက်ရှိပါတယ်။"; fi
  box "$R “${TITLE}” app ကို ဖွင့်ပြီး သုံးပါ။" "OK" note >/dev/null; exit 0
fi
date >"$DONE"
echo "== done $(date)" >>"$LOG"
say "✓ Finished. You can close this window."
open -R "$APPFILE"
box "ပြီးပါပြီ! 🎉

နောက်ဆို “${TITLE}” app ကိုပဲ နှိပ်ပါ။ Terminal မလိုတော့ပါ။

OK နှိပ်ရင် website ပွင့်ပါမယ်။ အောက်ဆုံး Dock ထဲက app ပုံကို right-click နှိပ်ပြီး Options > Keep in Dock ရွေးထားပါ။" "OK" note >/dev/null
open "$APPFILE"
