# AI Video Editor

Raw video တစ်ခု ပို့လိုက်ရုံနဲ့ တည်းဖြတ်ပြီးသား video ပြန်ရပါတယ်။ အခမဲ့ tools တွေပဲ သုံးထားပြီး API key၊ password မလိုပါ။

## အသုံးပြုပုံ
1. ဒီ folder ကို Claude Code မှာ ဖွင့်ပါ။
2. Video raw file ကို `raw/` ထဲထည့်ပါ (သို့) chat ထဲ ပို့ပါ။
3. "ဒီ video ကို တည်းဖြတ်ပေး" လို့ ပြောပါ။
4. ပြီးတဲ့ video ကို `output/` ထဲမှာ ယူပါ။

နောက်ခံတေးဂီတ ထည့်ချင်ရင် ကိုယ်ပိုင်ခွင့်ရှိတဲ့ သီချင်းဖိုင်ကို `music/` ထဲ ထည့်ပါ။

Browser နဲ့ သုံးမယ့် ကိုယ်ပိုင် website အကြောင်း: [WEBSITE.md](WEBSITE.md) (အင်တာနက်ပေါ် မတင်ရသေးပါ)။ ကိုယ့် MacBook မှာ ဖွင့်ရန်: `ai-video-editor-mac-v5-merged-reviewed.zip` ထဲက `Guide.html` ကို ဖတ်ပါ။

## ပထမဆုံးအကြိမ် တပ်ဆင်ခြင်း
Mac သုံးရင် [MACOS_SETUP.md](MACOS_SETUP.md) ကို အရင်ဖတ်ပါ။ Mac မှာ တကယ် မစမ်းရသေးပါ။

Linux (Debian/Ubuntu):
```bash
./setup.sh
```

အားလုံး အဆင်သင့်ဖြစ်မဖြစ် စစ်ဖို့:
```bash
python3 editor.py doctor
```
အောက်ဆုံးမှာ `READY` ပေါ်ရင် သုံးလို့ရပါပြီ။ `NOT READY` ဆိုရင် ဘာလုပ်ရမလဲ အဲဒီမှာပဲ ရေးပြထားပါတယ်။ ပြဿနာရှိရင် [TROUBLESHOOTING.md](TROUBLESHOOTING.md) ကို ကြည့်ပါ။

## Commands (English)

| Command | What it does |
|---|---|
| `./setup.sh` | Installs what is missing. Safe to repeat |
| `python3 editor.py doctor` | Checks the whole installation. `--full` also checks every byte of the downloaded models |
| `python3 editor.py analyze raw/clip.mp4 --lang my` | Finds speech, writes captions and the editing plan |
| `python3 editor.py captions work/clip` | Lists the captions a person should check, and why |
| `python3 editor.py render work/clip` | Makes the finished video from the plan |
| `python3 editor.py auto raw/clip.mp4 --lang my` | Analyze and render without review. Burmese spelling will have mistakes |
| `python3 -m unittest discover tests` | Runs the automatic tests in a temporary copy |

The first Burmese video downloads a speech model once (about 790 MB). Other languages use Whisper (about 1.6 GB, once).

## Free software and data included
- Noto fonts, SIL Open Font License 1.1: `fonts/OFL.txt`
- Burmese word list made from myWord by Ye Kyaw Thu, MIT License: `data/LICENSE-myWord.txt`
