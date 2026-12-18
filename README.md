# LOQ Keyboard RGB (`loq-screen-rgb`)

Open-source (MIT), zero-dependency Python lighting studio for **Lenovo LOQ**, **Lenovo Legion**, and **IdeaPad Gaming** 4-zone RGB keyboards (`VID_048D`, ITE 8295 USB HID controller).

> Support this free open-source project:
>
> [![Support on Buy Me a Chai](https://img.shields.io/badge/Support%20Me-Buy%20Me%20a%20Chai-FFB300?style=for-the-badge&logo=buymeacoffee&logoColor=1F1500)](https://www.buymeachai.in/ryper)

## Supported Laptops & How It Works

`loq-screen-rgb` talks directly to the keyboard's **ITE 8295 USB HID** interface (`UsagePage = 0xFF89`, `Usage = 0x00CC`, 33-byte Feature Reports) with **no Administrator rights** and **no external pip packages**. It auto-detects any of these `VID_048D` Product IDs:

| Laptop Series | USB PID | Zones | Notes |
| --- | --- | --- | --- |
| **Lenovo LOQ (2024–2025)** — 15IRX9, 15ARP9, 16IRX9 | `0xC993` | 4 Zones | Verified on LOQ 15IRX9 (`83DV`) |
| **Lenovo LOQ (2024)** — 15IAX9, 15AHP9 | `0xC994`, `0xC995` | 4 Zones | Auto-detected |
| **Lenovo LOQ (2023)** — 15IRH8, 15APH8, 16IRH8 | `0xC985`, `0xC984` | 4 Zones | Auto-detected |
| **Lenovo Legion Slim 5 / Legion 5** (2020–2024 4-zone) | `0xC985`, `0xC975`, `0xC965`, `0xC955` | 4 Zones | Auto-detected |
| **Lenovo IdeaPad Gaming 3** (4-zone RGB models) | `0xC975`, `0xC965`, `0xC955` | 4 Zones | Auto-detected |

> **4-Zone vs Single-Key Hardware:** Lenovo LOQ and 4-zone Legion/IdeaPad keyboards physically have **4 horizontal RGB LED zones** (4 groups of keys left-to-right), not individual per-key LEDs. Keys inside the same zone always share one LED. If your laptop has a different `VID_048D` PID, pass `--pid 0xYOURPID` to test it.

## Features (32 Modes + 12 Presets + 8 Smart Combos)

- **Screen-Sync Modes:**
  - `vibrant`, `dominant`, `average`, `ambient` (glare-damped screen halo), and `movie` (auto-crops 21:9 letterbox/4:3 pillarbox bars, ignores bottom-center subtitles, scene-cut adaptive smoothing)
- **Live Reactive Modes:**
  - `music` — WASAPI loopback beat-reactive pulse (turns off between beats & follows earphones/Bluetooth hot-swaps)
  - `typing` — strict single-zone key flash (`GetAsyncKeyState`, modifier-filtered, no neighbor bleed) + `Ctrl+C/V/S/Z/X/A/F/Y` shortcut flashes + red `Backspace` + optional continuous color shifting (`--typing-color-shift` / **Shift Color on Typing**)
  - `key-wave` — **Key Shockwave**: crisp burst on the pressed zone that ripples outward across all 4 zones (speed adjustable via `--wave-speed` / **Wave Speed**)
  - `click-wave` — **Wave on Click**: smooth flowing rainbow ribbon sweeping across the entire keyboard on key/mouse click (speed adjustable via `--wave-speed` / **Wave Speed**, steady or color-shifting with **Shift Color on Typing**)
  - `combo` — typing streak / WPM heat mode (shifts cyan → gold → crimson as your combo climbs)
  - `typewriter` — crisp ivory key flash + `Enter` carriage-return sweep + red `Backspace` flash
  - `heatmap` — 4-zone live typing heatmap (cool blue → emerald → gold → hot red on your busiest zones)
  - `locks` — live hardware-style status LEDs (`Z1` Caps Lock, `Z2` Ctrl/Shift/Alt, `Z3` Num Lock, `Z4` Scroll Lock)
  - `gaming` — FPS zone map (bright cyan WASD Zone 1, magenta Arrows/Numpad Zone 4, amber action flash)
  - `cpu` — live CPU load meter (`GetSystemTimes`, emerald → gold → crimson)
  - `battery` — live 4-zone battery & AC charging gauge
- **Software Animations & Hardware Effects:**
  - `ambient-drift`, `rainbow`, `fire`, `matrix`, `police`, `circadian` (time-of-day warmth), `scanner` (KITT bounce), `radar` (sonar sweep), `aurora-wave`, `heartbeat`, `storm` (lightning), `zen` (guided 4-4-4 breathing), `breath-cycle`
  - `static`, `hw-wave`, `hw-breath`, `hw-smooth` (zero CPU, speed `1–4`, left/right)
  - **12 Quick Presets:** `cyberpunk`, `sunset`, `ocean`, `emerald`, `crimson`, `ice`, `aurora`, `synthwave`, `forest`, `gold`, `lavender`, `neon-lime`
  - **8 Smart Combos (`--combo` & GUI):** `movie-night`, `focus-coding`, `speed-typing`, `fps-gaming`, `party-audio`, `late-night`, `zen-break`, `cyber-show`
- **4-Tab Dark-Mode Control Panel (`--gui`) + Categorized System Tray (`--tray`):**
  - **Keyboard Studio Tab:** Interactive full 100-key Lenovo LOQ QWERTY + Inverted-T Arrow + Numpad deck with live Zone Header Strips (`Z1–Z4` hex readout), 1-click & drag-to-paint swatches, Recent custom colors, **Eyedropper**, right-click Zone Off/Color Picker, **Gradient Z1→Z4 Builder**, **Flip Zones**, **Random Neon**, all **12 Studio Presets**, **Wave Speed** slider (`0.4x–2.5x`), **Shift Color on Typing** toggle, and **`Test ▶`** live ripple preview
  - **Smart Switch (`--smart-switch`, GUI & Tray):** Automatically detects **Movies**, **Background Music / System Audio**, **Typing**, and **Gaming**, and smoothly returns to your base mode when idle
  - **Pomodoro Focus Timer**, **Auto App Profiles**, **Night Comfort Mode**, **Auto Battery Saver**, **Idle Auto-Off**, **Global Hotkeys** (`Ctrl+Alt+F11` Next Mode, `Ctrl+Alt+F12` Pause), **Start with Windows**, and `--flash COLOR` alerts

## Open Source & License

Released under the **MIT License** ([`LICENSE`](LICENSE)). Contributions and new `VID_048D` PID reports for other Lenovo LOQ / Legion / IdeaPad laptops are welcome!

## Simple Step-by-Step Installation (Windows 10 / 11)

No `pip install` or extra dependencies required — everything uses Python's built-in standard library and Windows APIs.

### Step 1 — Install Python 3.11+
1. Download Python from [python.org/downloads](https://www.python.org/downloads/).
2. Run the installer and make sure **"Add python.exe to PATH"** is checked.

### Step 2 — Download `loq-screen-rgb`
- **Option A (Git):**
  ```powershell
  git clone https://github.com/anuraaag23/loq-screen-rgb.git
  cd loq-screen-rgb
  ```
- **Option B (ZIP):** Click **Code → Download ZIP** on GitHub and extract it anywhere (for example `Downloads\loq-screen-rgb`).

### Step 3 — Run It
Inside the `loq-screen-rgb` folder:
- **Full 4-Tab Control Panel + System Tray:** double-click **`run_ui.bat`**
- **Background System Tray Only:** double-click **`run_tray.bat`**
- **Terminal Live Preview + Tray:** double-click **`run_sync.bat`**

### Step 4 — Optional Controls & Auto-Start
- Right-click the **System Tray icon** to switch between categorized sections (**Screen Sync**, **Reactive Modes**, **Animations**, **Hardware Effects**, **Settings & Toggles**).
- Enable **Start with Windows** in the tray menu or **Automation & Timer** tab so it starts automatically on login.
- Use global hotkeys anytime: **`Ctrl + Alt + F11`** (Next Mode) and **`Ctrl + Alt + F12`** (Pause/Resume).

### CLI Examples

```powershell
$env:PYTHONPATH = "src"

python -m loq_screen_rgb --gui --tray
python -m loq_screen_rgb --smart-switch --preview
python -m loq_screen_rgb --mode key-wave --preview
python -m loq_screen_rgb --mode click-wave --wave-speed 1.5 --typing-color-shift --preview
python -m loq_screen_rgb --mode typing --preview
python -m loq_screen_rgb --mode combo --preview
python -m loq_screen_rgb --mode gaming --preview
python -m loq_screen_rgb --combo fps-gaming --preview
python -m loq_screen_rgb --mode scanner --preview
python -m loq_screen_rgb --preset aurora
python -m loq_screen_rgb --flash "#00ff88"
python -m loq_screen_rgb --list-presets
```

## Support

If this made your Lenovo LOQ keyboard cooler, you can support the project here:

[![Support on Buy Me a Chai](https://img.shields.io/badge/Support%20Me-Buy%20Me%20a%20Chai-FFB300?style=for-the-badge&logo=buymeacoffee&logoColor=1F1500)](https://www.buymeachai.in/ryper)
