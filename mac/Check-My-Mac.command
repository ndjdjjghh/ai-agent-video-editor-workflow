#!/bin/bash
# Looks at this Mac and reports PASS / WARNING / FAIL. It only LOOKS:
#  - installs nothing, downloads no program, creates, changes or deletes no file
#  - never asks for the Mac password, changes no security setting
#  - never starts Setup.command
# The internet check only asks each address "are you there?" (a request for the headers, not for the file).
# Kept free of here-documents: old bash would write those to a temporary file. Must work with bash 3.2.
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
HERE=$(cd "$(dirname "$0")" 2>/dev/null && pwd) || HERE=
TITLE="My Video Editor"; NEED_GB=8; VERSION=v5
BASE="$HOME/VideoEditorWebsite"; APPDIR="$HOME/Applications"; APPFILE="$APPDIR/$TITLE.app"
P=0; W=0; F=0; NOTES=
result() { # level, English for this window, Burmese for the final window (only for WARNING and FAIL)
  printf '  %-8s %s\n' "$1" "$2"
  case "$1" in
    PASS) P=$((P + 1));;
    WARNING) W=$((W + 1)); NOTES="${NOTES}⚠️ $3
";;
    *) F=$((F + 1)); NOTES="${NOTES}❌ $3
";;
  esac
}
number() { case "$1" in ''|*[!0-9]*) echo 0;; *) echo "$1";; esac; }

echo "AI Video Editor - check this Mac (looks only, changes nothing)"
[ "$(uname -s)" = Darwin ] || { echo "  FAIL     This file is for a Mac."; exit 1; }

echo; echo "VERIFIED: really checked on this Mac just now"
# ---- the Mac
V=$(sw_vers -productVersion 2>/dev/null); MAJOR=$(number "${V%%.*}")
if [ "$MAJOR" -ge 14 ]; then result PASS "macOS $V (14 or newer is needed)"
else result FAIL "macOS ${V:-unknown}: 14 or newer is needed" "macOS 14 သို့မဟုတ် အသစ် လိုပါတယ်။"; fi
if [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ]; then
  result PASS "Apple chip: $(sysctl -n machdep.cpu.brand_string 2>/dev/null)"
else result WARNING "Intel chip: Burmese should work, other spoken languages do not" "Intel Mac ဖြစ်ပါတယ်။ မြန်မာစကားအတွက်ပဲ သုံးလို့ရနိုင်ပါတယ်။"; fi
MEM=$(($(number "$(sysctl -n hw.memsize 2>/dev/null)") / 1073741824))
if [ "$MEM" -ge 8 ]; then result PASS "Memory: $MEM GB"
else result WARNING "Memory: $MEM GB. 8 GB or more is better" "Memory နည်းလို့ နှေးနိုင်ပါတယ်။"; fi
if [ "$(id -u)" != 0 ]; then result PASS "Opened normally, without administrator rights"
else result FAIL "Opened with sudo. Open it by double-clicking" "sudo နဲ့ မဖွင့်ပါနဲ့။ ၂ ချက်နှိပ်ပြီး ဖွင့်ပါ။"; fi
MISSING=
for t in curl tar unzip shasum osascript osacompile osadecompile df awk ps mktemp; do command -v $t >/dev/null || MISSING="$MISSING $t"; done
if [ -z "$MISSING" ]; then result PASS "The macOS tools that Setup uses are there"
else result FAIL "macOS tools are missing:$MISSING" "Mac ရဲ့ လိုအပ်တဲ့ tool တချို့ မရှိပါ။"; fi

# ---- free space
FREE=$(number "$(df -Pk "$HOME" 2>/dev/null | awk 'NR==2 {print int($4 / 1048576)}')")
if [ "$FREE" -ge 15 ]; then result PASS "Free space: $FREE GB ($NEED_GB GB is needed)"
elif [ "$FREE" -ge "$NEED_GB" ]; then result WARNING "Free space: $FREE GB. Enough for Setup, little for videos" "နေရာလွတ် ${FREE} GB ပဲ ရှိပါတယ်။ တပ်လို့ရပေမယ့် video တွေအတွက် နည်းပါတယ်။"
else result FAIL "Free space: $FREE GB. $NEED_GB GB is needed" "နေရာလွတ် ${NEED_GB} GB လိုပါတယ်။ ${FREE} GB ပဲ ရှိပါတယ်။"; fi

# ---- the unpacked folder: complete, and exactly the files that were packed. Setup copies the whole editor folder, so nothing else may be in it
MORE=
more() { # links, and files that are not in the list (listed names come up twice or more)
  cd "$HERE" && find editor -type l && { cut -c67- SHA256SUMS; cut -c67- SHA256SUMS; find editor ! -type d ! -name .DS_Store; } | sort | uniq -u
}
if [ -z "$HERE" ] || [ ! -r "$HERE/SHA256SUMS" ] || [ ! -r "$HERE/Setup.command" ] || [ ! -r "$HERE/editor/mac/env.sh" ]; then
  result FAIL "Files next to this one are missing or cannot be read. Unpack the whole ZIP first" "ဖိုင်တွေ မစုံပါ။ ZIP ကို အရင်ဖြည်ပြီး၊ folder ထဲကနေ ဖွင့်ပါ။ Mac က ခွင့်မေးရင် Allow နှိပ်ပါ။"
elif (cd "$HERE" && shasum -a 256 -c SHA256SUMS >/dev/null 2>&1) && MORE=$(more) && [ -z "$MORE" ]; then
  result PASS "All $(awk 'END {print NR}' "$HERE/SHA256SUMS") files of the package are complete and undamaged"
elif [ -n "$MORE" ]; then result FAIL "The editor folder holds something that was not packed: $(echo "$MORE" | head -1). Unpack the ZIP again" "Editor folder ထဲမှာ မူရင်း ZIP ထဲ မပါတဲ့ ဖိုင် ရှိနေပါတယ်။ ZIP ကို ပြန်ဖြည်ပါ။"
else result FAIL "Some files of the package are damaged or were changed. Unpack the ZIP again" "ဖိုင်တချို့ ပျက်နေတာ (သို့) ပြောင်းသွားတာ ဖြစ်နိုင်ပါတယ်။ ZIP ကို ပြန်ဖြည်ပါ။"; fi

# ---- the places that Setup would use
case "$HOME" in
  ""|/|*[[:space:]]*) result FAIL "The home folder name is empty or has a space in it" "Home folder နာမည်မှာ space ပါနေလို့ မရပါ။";;
  *) if [ -d "$HOME" ] && [ -w "$HOME" ]; then result PASS "Your home folder allows new files"
     else result FAIL "Your home folder does not allow new files" "Home folder ထဲ ဖိုင်ထည့်ခွင့် မရှိပါ။"; fi;;
esac
if [ -L "$APPDIR" ] || { [ -e "$APPDIR" ] && { [ ! -d "$APPDIR" ] || [ ! -w "$APPDIR" ]; }; }; then
  result FAIL "$APPDIR is a link, not a folder, or allows no new files" "Home ထဲက Applications folder ကို သုံးလို့ မရပါ။"
else result PASS "The Applications folder in your home folder can be used"; fi
if [ -L "$BASE" ]; then result FAIL "$BASE is a link to another place" "VideoEditorWebsite က တခြားနေရာကို ညွှန်ထားတဲ့ link ဖြစ်နေပါတယ်။"
elif [ ! -e "$BASE" ]; then result PASS "No VideoEditorWebsite folder yet: nothing can be overwritten"
elif [ ! -d "$BASE" ] || [ ! -r "$BASE" ]; then result FAIL "$BASE exists and cannot be read" "VideoEditorWebsite ကို ဖတ်လို့ မရပါ။"
elif [ -z "$(ls -A "$BASE" 2>&1)" ]; then result PASS "The VideoEditorWebsite folder is empty"
elif [ "$(cat "$BASE/.made-by-video-editor-setup" 2>/dev/null)" != "$VERSION" ]; then
  result FAIL "$BASE exists and was not made by this version. Setup will not touch it" "VideoEditorWebsite folder ရှိနှင့်နေပါတယ်။ Setup က အဲဒါကို မထိပါ၊ ရှေ့လည်း မဆက်ပါ။ RECOVERY ကို ဖတ်ပါ။"
elif [ -f "$BASE/.finished" ]; then result WARNING "The editor is already installed. Setup will not replace it" "Editor တပ်ပြီးသားပါ။ ထပ်တပ်စရာ မလိုပါ။"
else result WARNING "A setup was started and not finished. Opening Setup again continues it" "အရင်က တပ်တာ မပြီးသေးပါ။ Setup ကို ပြန်ဖွင့်ရင် ဆက်လုပ်ပါမယ်။"; fi
if [ ! -e "$APPFILE" ] && [ ! -L "$APPFILE" ]; then result PASS "No app called \"$TITLE\" yet"
elif [ ! -L "$APPFILE" ] && osadecompile "$APPFILE" 2>/dev/null | grep -F "VideoEditorWebsite/app/mac/site.sh" >/dev/null; then
  result WARNING "The app \"$TITLE\" is already there. Setup keeps it as it is" "“${TITLE}” app ရှိပြီးသားပါ။ Setup က အစားမထိုးပါ။"
else result FAIL "Another app called \"$TITLE\" is there. Setup will not touch it" "တခြား “${TITLE}” app တစ်ခု ရှိနေပါတယ်။ Setup က မထိပါ။"; fi

# ---- internet: headers only
there() { curl -q -sI --proto '=https' --connect-timeout 10 --max-time 20 -o /dev/null -w '%{http_code}' "$1" 2>/dev/null; }
OFF=
for u in $(cut -d' ' -f1 "$HERE/editor/mac/arm64/installer.txt" "$HERE/editor/mac/arm64/browser.txt" 2>/dev/null) https://pypi.org/simple/pip/ \
  https://files.pythonhosted.org/ https://registry.npmjs.org/playwright https://github.com/ https://release-assets.githubusercontent.com/; do
  case "$(there "$u")" in ''|000) u=${u#https://}; OFF="$OFF ${u%%/*}";; esac
done
if [ -z "$OFF" ]; then result PASS "The download addresses answer (nothing was downloaded)"
else result FAIL "No answer from:$OFF" "အင်တာနက် မရသေးပါ (သို့) လိုအပ်တဲ့ website တချို့ကို မရောက်ပါ။ Wi-Fi ကို စစ်ပါ။"; fi
case "$(pmset -g batt 2>/dev/null)" in
  *"'Battery Power'"*) result WARNING "Running on battery. Connect the charger before Setup" "အားသွင်းကြိုး တပ်ထားပါ။";;
  *"'AC Power'"*) result PASS "The charger is connected";;
esac

echo; echo "NOT VERIFIED: only assumed, this check cannot know it"
echo "  - That the programs work on this Mac. Their makers say macOS 14 or newer; nobody has run this package on a real Mac yet."
echo "  - That the package or the downloads are free of malware. Matching fingerprints prove \"same file\", not \"harmless file\"."
echo "  - That the internet stays connected and the space stays free during about 1.5 GB of downloads."
echo "  - That macOS allows every step. Some permissions are only asked for when they are needed."
echo
if [ $F -gt 0 ]; then ALL=FAIL; SAY="❌ FAIL: Setup ကို မဖွင့်ပါနဲ့ဦး။"
elif [ $W -gt 0 ]; then ALL=WARNING; SAY="⚠️ WARNING: အောက်ကစာကို အရင်ဖတ်ပါ။"
else ALL=PASS; SAY="✅ PASS: စစ်ထားတာတွေ အားလုံး အဆင်ပြေပါတယ်။"; fi
echo "RESULT: $ALL   ($P PASS, $W WARNING, $F FAIL). Nothing was installed or changed."

if [ "$1" != --from-setup ]; then
  osascript -e 'on run argv' -e 'display dialog (item 1 of argv) with title (item 2 of argv) buttons {"OK"} default button 1 with icon note' -e 'end run' \
    "$SAY

PASS ${P} ခု၊ WARNING ${W} ခု၊ FAIL ${F} ခု
${NOTES}
ဘာမှ မတပ်ရသေးပါ၊ ဘာမှ မပြောင်းရသေးပါ။ ဒါက virus မရှိဘူးလို့ အာမခံတာ မဟုတ်ပါ။

ဒီ window နဲ့ နောက်က Terminal window ကို ဓာတ်ပုံရိုက်ပြီး chat မှာ ပို့ပါ။ Setup ကို မဖွင့်ပါနဲ့ဦး။" "$TITLE" >/dev/null 2>&1
fi
[ $F -eq 0 ]
