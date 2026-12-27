# Setup on a Mac (Apple Silicon: M1 or newer)

> For the website, the easy way is `ai-video-editor-mac-v5-merged-reviewed.zip`: double-click `Check-My-Mac.command` (only looks), then `Setup.command`, no commands to type. See `mac/Guide.html`.
> This page is the older way with Terminal and Homebrew.

> **NOT TESTED on a real Mac.** This was built on Linux, where no Mac was available. The Mac steps in `setup.sh`
> were only run with stand-ins for the Mac commands. Every Python package was confirmed to have an Apple Silicon
> version. If a step fails, send Claude the message you see.

You need macOS 14 or newer, about 10 GB of free disk space, and internet for the first setup.
8 GB of memory works; 16 GB is more comfortable.

**1. Open Terminal.** Press `Cmd + Space`, type `Terminal`, press Return.

**2. Install Homebrew**, a free installer for Mac software. Skip this if you have it. Copy the command shown at
<https://brew.sh>, paste it into Terminal and press Return. It asks for your Mac password (nothing appears while you
type). When it ends, run the "Next steps" lines it prints, then close Terminal and open it again.

**3. Go to the project folder.** Type `cd ` with a space after it, drag the `ai-video-editor` folder into the Terminal
window, and press Return.

**4. Run setup.** This takes several minutes the first time.

```bash
bash setup.sh
```

It installs only what is missing: FFmpeg, Node.js, Python if yours is older than 3.10, the Python packages, and the small browser
that draws captions. The Python packages go into a private `.venv` folder, so the rest of your Mac is not changed.

**5. Check.**

```bash
python3 editor.py doctor
```

The last line should be `READY`. The first video also downloads the speech model once.

## Good to know
- **`ffmpeg-full`, not `ffmpeg`.** Homebrew's plain `ffmpeg` cannot draw the "simple" captions or convert iPhone HDR
  colours. The editor finds `ffmpeg-full` by itself, and an `ffmpeg` you already have is left alone.
- **You do not need to activate `.venv`.** The editor switches to it by itself.
- **Emoji look like Apple's emoji** on a Mac and like Google's on Linux. Text looks the same on both.
- **"Operation not permitted":** move the project out of Desktop, Documents or iCloud, for example into your home folder.
- **Intel Macs are not supported.** Burmese may work there; other languages will not, because PyTorch no longer supports Intel Macs.

## Remove everything
Delete the project folder and `~/.cache/omnilingual`. `~/.cache/rvm`, `~/.cache/whisper` and `~/Library/Caches/ms-playwright`
hold the other downloads; other programs may use the last two.
