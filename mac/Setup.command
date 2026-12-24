#!/bin/bash
# Sets up the private AI Video Editor website on this Mac. Needed once; safe to open again.
#  - It asks before it installs anything.
#  - Everything goes into one folder, VideoEditorWebsite, in your home folder, plus one small app in ~/Applications.
#  - It never asks for the Mac password and changes no security setting.
#  - Every download is checked against a known fingerprint (sha256; the caption packages: sha512) before it is used.
#  - If it was interrupted, just open it again.
# Must work with the old bash 3.2 of macOS: write ${NAME}, not $NAME, directly before Burmese or other non-English letters.
TITLE="My Video Editor"
HERE=$(cd "$(dirname "$0")" 2>/dev/null && pwd) || HERE=
NEED_GB=8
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
  box "$1" "OK" stop >/dev/null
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
SRC="$HERE/editor"; LOCK="$SRC/mac/$CHIP"; MARK="$BASE/.made-by-video-editor-setup"; LOG="$BASE/logs/setup.log"
if [ -L "$BASE" ] || { [ -e "$BASE" ] && [ ! -f "$MARK" ] && [ -n "$(ls -A "$BASE" 2>&1)" ]; }; then   # an empty folder is fine
  stop "VideoEditorWebsite ဆိုတဲ့ folder တစ်ခု ရှိနှင့်နေပါတယ်။ ဒီ Setup က လုပ်ထားတာ မဟုတ်လို့ မထိပါ။

အဲဒီ folder ကို နာမည်ပြောင်းပြီး Setup ကို ပြန်ဖွင့်ပါ။" "$BASE exists and was not made by this setup. It was not touched."
fi
APPDIR="$HOME/Applications"; APPFILE="$APPDIR/$TITLE.app"
# An app is replaced only when its own program text shows that this setup made it
ours() { [ ! -L "$1" ] && osadecompile "$1" 2>/dev/null | grep -F "VideoEditorWebsite/app/mac/site.sh" >/dev/null; }
if { [ -e "$APPFILE" ] || [ -L "$APPFILE" ]; } && ! ours "$APPFILE"; then
  stop "“${TITLE}” ဆိုတဲ့ app တစ်ခု ရှိနှင့်နေပါတယ်။ ဒီ Setup က လုပ်ထားတာ မဟုတ်လို့ မထိပါ။

အဲဒီ app ကို နာမည်ပြောင်းပြီး Setup ကို ပြန်ဖွင့်ပါ။" "$APPFILE exists and was not made by this setup. It was not touched."
fi

STAMP="$BASE/tools/.done"; WANT=$(cat "$LOCK"/* "$SRC/mac/package-lock.json" | shasum -a 256 | cut -d' ' -f1)
read -r BURL BSHA BDIR <"$LOCK/browser.txt"
installed() { # everything of this version is there
  [ "$(cat "$STAMP" 2>/dev/null)" = "$WANT" ] && [ -x "$ENV/bin/python" ] && [ -x "$ENV/bin/node" ] && [ -x "$BASE/bin/ffmpeg" ] &&
    [ -f "$BASE/node_modules/playwright/package.json" ] && [ -f "$BASE/browsers/$BDIR/INSTALLATION_COMPLETE" ]
}
if installed; then
  Q="Program တွေက တပ်ပြီးသားပါ။ ဖိုင်တွေကို ပြန်စစ်ပြီး app ကို ပြန်လုပ်ပေးပါမယ်။

သင့် video တွေနဲ့ password ကို မထိပါ။"
else
  FREE=$(df -Pk "$HOME" | awk 'NR==2 {print int($4 / 1048576)}')
  [ "${FREE:-0}" -ge "$NEED_GB" ] || stop "Mac ထဲမှာ နေရာလွတ် ${FREE:-0} GB ပဲ ရှိပါတယ်။ ${NEED_GB} GB လိုပါတယ်။

မလိုတဲ့ ဖိုင်တွေ ဖျက်ပြီး ပြန်ဖွင့်ပါ။ ဘာမှ မပြောင်းရသေးပါ။" "${NEED_GB} GB of free space is needed; there is ${FREE:-0} GB. Nothing was changed."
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
[ "$(box "$Q" "Cancel|Install" note)" = Install ] || { say "Cancelled. Nothing was changed."; exit 0; }

# ---- from here on something is written, and only inside $BASE until the app is made
mkdir -p "$BASE" && : >"$MARK" && mkdir -p "$BASE/logs" "$BASE/tools" "$BASE/bin" "$BASE/models" "$BASE/data" && chmod 700 "$BASE" "$BASE/data" || stop "Folder လုပ်လို့ မရပါ။" "Could not make $BASE"
OTHER=$(cat "$BASE/.setup-pid" 2>/dev/null)
if [ -n "$OTHER" ] && ps -p "$OTHER" -o command= 2>/dev/null | grep -q "Setup.command"; then
  stop "Setup က တခြား window မှာ လုပ်နေပါတယ်။ အဲဒါ ပြီးအောင် စောင့်ပါ။" "Setup is already running in another window."
fi
echo $$ >"$BASE/.setup-pid"; trap 'rm -f "$BASE/.setup-pid"' EXIT
echo "== $(date) macOS $MACOS $CHIP" >>"$LOG"
if command -v caffeinate >/dev/null; then caffeinate -i -w $$ & fi
net() { stop "$1 ကို မတပ်နိုင်ခဲ့ပါ။ အင်တာနက်ကို စစ်ပြီး Setup ကို ပြန်ဖွင့်ပါ။

ခဏခဏ ဖြစ်နေရင် ဒီဖိုင်ကို ပို့ပေးပါ: VideoEditorWebsite > logs > setup.log" "Failed: $1. Details: $LOG"; }

same() { [ "$(shasum -a 256 "$2" 2>/dev/null | cut -d' ' -f1)" = "$1" ]; }
get() { curl -fL --retry 3 --connect-timeout 20 --speed-limit 1000 --speed-time 60 --proto '=https' --progress-bar "$@"; }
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
say "[1/6] Copying the editor"
mkdir -p "$BASE/app" && cp -R "$SRC/." "$BASE/app/" >>"$LOG" 2>&1 || stop "ဖိုင်တွေ ကူးလို့ မရပါ။ Mac က Downloads folder ကို ဖတ်ခွင့် မေးရင် Allow ကို နှိပ်ပါ။" "Copying failed. Details: $LOG"
LOCK="$BASE/app/mac/$CHIP"

if ! installed; then
  T="${BASE:?}/tools"; PACK="$T/installer.tar.bz2"
  rm -f "$STAMP"
  say "[2/6] Python, Node.js and video tools (about 140 MB)"
  read -r URL SHA <"$LOCK/installer.txt"
  fetch "$URL" "$SHA" "$PACK" || net "Python"
  tar -xjf "$PACK" -C "$T" bin/micromamba >>"$LOG" 2>&1 || net "Python"
  rm -rf "${BASE:?}/tools/env"                 # only an older or half-made copy of these tools
  # It gets a home of its own, so that it writes nothing outside this folder
  HOME="$T/pack-home" MAMBA_ROOT_PREFIX="$T/pack-cache" "$T/bin/micromamba" create -y --no-rc -p "$ENV" -f "$LOCK/tools.lock" >>"$LOG" 2>&1 || net "Python"

  say "[3/6] Editing and website packages (a few minutes)"
  packs() { PIP_CONFIG_FILE=/dev/null python -m pip install --disable-pip-version-check --cache-dir "$T/pack-pip" --no-input --require-hashes --progress-bar off "$@" >>"$LOG" 2>&1; }
  packs --only-binary :all: -r "$LOCK/python.lock" || net "AI packages"
  # Whisper exists only as source text. It is packed here with the setuptools that was checked above, not with a freshly fetched one
  [ ! -f "$LOCK/whisper.lock" ] || packs --no-deps --no-build-isolation -r "$LOCK/whisper.lock" || net "Whisper"
  # This FFmpeg can also convert the HDR colours of iPhone videos
  FF=$(python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())' 2>>"$LOG") && [ -x "$FF" ] && ln -sf "$FF" "$BASE/bin/ffmpeg" || net "FFmpeg"

  say "[4/6] Caption drawing browser (about 100 MB)"
  cp "$BASE/app/mac/package.json" "$BASE/app/mac/package-lock.json" "$BASE/" &&
    (cd "$BASE" && npm_config_cache="$T/pack-npm" npm_config_userconfig=/dev/null npm ci --ignore-scripts --no-audit --no-fund >>"$LOG" 2>&1) || net "စာတန်းဆွဲတဲ့ browser"
  fetch "$BURL" "$BSHA" "$T/browser.zip" || net "စာတန်းဆွဲတဲ့ browser"
  rm -rf "${BASE:?}/browsers"                  # only an older or half-made copy of the browser
  mkdir -p "$BASE/browsers/new" && unzip -q "$T/browser.zip" -d "$BASE/browsers/new" >>"$LOG" 2>&1 &&
    : >"$BASE/browsers/new/INSTALLATION_COMPLETE" && mv "$BASE/browsers/new" "$BASE/browsers/$BDIR" || net "စာတန်းဆွဲတဲ့ browser"
  rm -rf "${BASE:?}/tools/pack-cache" "${BASE:?}/tools/pack-npm" "${BASE:?}/tools/pack-pip" "${BASE:?}/tools/pack-home" \
    "${BASE:?}/tools/installer.tar.bz2" "${BASE:?}/tools/browser.zip"          # used-up downloads
  echo "$WANT" >"$STAMP"
else
  say "[2-4/6] Programs: already here"
fi

say "[5/6] Speech and picture AI (about 800 MB). Unpacking it can take several minutes with nothing moving here. That is normal."
cd "$BASE/app" || exit 1
python mac/models.py 2>&1 | tee -a "$LOG"
[ "${PIPESTATUS[0]}" = 0 ] || net "မြန်မာစကား နားထောင်တဲ့ AI"

say "[6/6] Checking everything"
python editor.py doctor 2>&1 | tee -a "$LOG"
[ "${PIPESTATUS[0]}" = 0 ] || { rm -f "$STAMP"; false; } || stop "တပ်ပြီးပေမယ့် စစ်ဆေးမှု မအောင်ပါ။

Setup ကို ပြန်ဖွင့်ပါ၊ program တွေကို အသစ် ပြန်တပ်ပေးပါမယ်။ ထပ်ဖြစ်ရင် Terminal window ကို ဓာတ်ပုံရိုက်ပြီး ပို့ပေးပါ။" "The check found a problem. See 'How to fix' above. Details: $LOG"

# ---- the website password. It is passed on through a pipe: never on a command line, in a file or in the log
NEWPW=1
if [ -f "$BASE/data/password.json" ]; then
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
      [ ! -f "$BASE/data/password.json" ] || break          # the old one stays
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

# ---- the app, made here on this Mac from the readable text in app.applescript
APPNEW=$(mktemp -d "$BASE/app-new.XXXXXX") && mkdir -p "$APPDIR" &&
  osacompile -s -o "$APPNEW/$TITLE.app" "$BASE/app/mac/app.applescript" >>"$LOG" 2>&1 ||
  stop "App လုပ်လို့ မရပါ။ ဒီဖိုင်ကို ပို့ပေးပါ: VideoEditorWebsite > logs > setup.log" "The app could not be made. Details: $LOG"
# The old app is moved aside first and comes back when the new one cannot take its place
if [ -e "$APPFILE" ]; then ours "$APPFILE" && mv "$APPFILE" "$APPNEW/old.app" || stop "App အဟောင်းကို အစားထိုးလို့ မရပါ။ App ကို ပိတ်ပြီး Setup ကို ပြန်ဖွင့်ပါ။" "$APPFILE could not be replaced."; fi
mv "$APPNEW/$TITLE.app" "$APPFILE" || { [ ! -e "$APPNEW/old.app" ] || mv "$APPNEW/old.app" "$APPFILE"
  stop "App ကို Applications ထဲ ထည့်လို့ မရပါ။ Setup ကို ပြန်ဖွင့်ပါ။" "The app could not be put into $APPDIR"; }
rm -rf "${BASE:?}"/app-new.??????              # the old app and leftovers of an interrupted setup
echo "== done $(date)" >>"$LOG"
say "✓ Finished. You can close this window."
open -R "$APPFILE"
box "ပြီးပါပြီ! 🎉

နောက်ဆို “${TITLE}” app ကိုပဲ နှိပ်ပါ။ Terminal မလိုတော့ပါ။

OK နှိပ်ရင် website ပွင့်ပါမယ်။ အောက်ဆုံး Dock ထဲက app ပုံကို right-click နှိပ်ပြီး Options > Keep in Dock ရွေးထားပါ။" "OK" note >/dev/null
open "$APPFILE"
