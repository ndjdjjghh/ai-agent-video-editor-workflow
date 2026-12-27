# ကိုယ်ပိုင် Video Editor Website

**အခြေအနေ:** ဆောက်ပြီး၊ Linux မှာ စမ်းပြီးပါပြီ။ Mac အစစ်မှာ **မစမ်းရသေးပါ**။ အင်တာနက်ပေါ် **မတင်ရသေးပါ** (Modal ကို ခဏ ရပ်ထားပါတယ်)။

## MacBook မှာ ဖွင့်ပုံ (အခမဲ့)

`ai-video-editor-mac-v5-merged-reviewed.zip` ကို သုံးပါ။ ZIP ထဲက `Guide.html` ကို ၂ ချက်နှိပ်ပြီး အဆင့်လိုက် လုပ်ပါ။ Command ရိုက်စရာ မလိုပါ။
macOS 14 သို့မဟုတ် အသစ် လိုပါတယ်။ Password မေ့ရင် Setup ကို ပြန်ဖွင့်ပြီး `New password` ကို ရွေးပါ။

ဒီနည်းက MacBook ထဲမှာပဲ ပွင့်ပါတယ်။ iPhone ကနေ ဖွင့်လို့ မရသေးပါ။

## အသုံးပြုပုံ

1. Password နဲ့ ဝင်ပါ။
2. "Video ရွေးမယ်" ကိုနှိပ်ပြီး video ရွေးပါ။ အင်တာနက် ပြတ်သွားရင် အဲဒီ video ကိုပဲ ပြန်ရွေးပါ၊ ကျန်တဲ့နေရာက ဆက်တင်ပါမယ်။
3. ပုံစံ ရွေးပါ (လှုပ်ရှား / အေးဆေး / ရိုးရှင်း)။ "AI နဲ့ တည်းဖြတ်မယ်" ကို နှိပ်ပါ။
4. စာတန်းကို စစ်ပါ။ အဝါရောင်လိုင်းတွေက AI မသေချာတာတွေပါ။ ကျန်တဲ့လိုင်းတွေလည်း ဖတ်ကြည့်ပါ။
5. "Video ထုတ်မယ်" ကို နှိပ်ပါ။ စောင့်နေတုန်း စာမျက်နှာကို ပိတ်ထားလို့ရပါတယ်။
6. ကြည့်ပြီး "Video ယူမယ်" ကို နှိပ်ပါ။ iPhone မှာ Files > Share > Save Video လုပ်ရင် Photos ထဲ ရောက်ပါတယ်။

7 ရက် မဖွင့်တဲ့ video ကို website က အလိုလို ဖျက်ပါတယ်။ ကိုယ်တိုင်ထည့်ထားတဲ့ `raw/`, `work/`, `output/` ထဲက ဖိုင်တွေကို မထိပါ။

## Technical notes (English)

- `web/server.py` serves pages and checks the login; `web/jobs.py` runs the unchanged `editor.py analyze` and `render`; `web/static/` holds the pages.
- Run on this computer only: `bash start-website.command`, or by hand: `pip install -r requirements-web.txt`, `python3 web/server.py password` (typed hidden, 12+ characters), then `python3 web/server.py` and open http://127.0.0.1:8000. It listens on this computer only and will not start without a password.
- Only a one-way scrypt hash of the password is stored, in `web_data/` (not in git; never put it in a ZIP). Five wrong tries lock the login for 15 minutes. The cookie cannot be read by scripts.
- Limits: 10 minutes, 2 GB, one job at a time (others wait). Change with `EDITOR_MAX_MINUTES`, `EDITOR_MAX_GB`, `EDITOR_KEEP_DAYS`.
- Tests: `python3 -m unittest tests.test_web`. They use a temporary copy, a made-up password and a stand-in for the slow engine.
- Not done: hosting. On a host that stops idle web servers, the editing job must run as its own function with shared storage.
