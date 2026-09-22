# Slowed + Reverb + Bass Boost Maker

A free, local, open-source Linux audio editor for making **slowed + reverb**,
**nightcore**, and **bass-boosted** remixes — built
with Python + Qt. Load a track, drag the sliders, hear the change, export the result.

## Features

- 🎚 **Speed / slowed** (0.5×–2×) with true time-stretch (pitch preserved)
- 🌊 **Reverb** (wet amount 0–100%)
- 🎵 **Pitch shift** (±12 semitones, independent of speed)
- 🔊 **Bass boost** (low-shelf, 0–100%)
- ⭐ **Presets**: *Slowed + Reverb*, *Nightcore*
- 🎭 **Character effects** (stackable toggles): *Underwater* (low-pass), *Telephone*
  (band-pass + grit), *8D Audio* (rotating auto-pan)
- 📈 **Waveform** with click-to-seek and a moving playhead
- ▶️ **Preview** — re-renders when you release a slider (see *Live preview* below)
- 💾 **Export** to WAV / MP3 / FLAC

## Stack

| Concern | Library |
|---|---|
| GUI | [PySide6](https://doc.qt.io/qtforpython/) (Qt) |
| Effects (reverb, filters, time-stretch, pitch) | [`pedalboard`](https://github.com/spotify/pedalboard) |
| Real-time playback | [`sounddevice`](https://python-sounddevice.readthedocs.io/) |
| Waveform | [`pyqtgraph`](https://www.pyqtgraph.org/) + `numpy` |

## Quick start

```bash
./run.sh
```

This creates a `.venv`, installs dependencies, and launches the app. Or manually:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m src.main
```

### System notes (Linux)

- **PortAudio** is required for sound output (sounddevice wraps it):
  ```bash
  sudo apt install libportaudio2        # Debian/Ubuntu
  ```
- If `pedalboard` has no wheel for your Python version yet, use Python **3.11 / 3.12**
  in the venv (the newest interpreters sometimes lag behind on binary wheels).

## Project layout

```
src/
  main.py          # entry point (python -m src.main)
  main_window.py   # Qt UI: file bar, waveform, sliders, transport, export
  player.py        # seekable sounddevice playback engine
  processing.py    # load_audio / effect chain / export + presets
```

## How "live preview" works here

This starter uses the **re-render-on-release** approach: while you drag a slider the
label updates instantly, and when you *release* it the effect chain re-renders in a
background thread, then swaps into the player at the same playback position. It is
simple and glitch-free.

**Next upgrade**: move the cheap effects
(reverb, bass, volume) onto a true real-time streaming chain via
`pedalboard.io.AudioStream` so they update while a slider moves, and keep the
expensive time-stretch on the re-render path.

## License

Note: `pedalboard` is **GPLv3**. If you distribute this app, it must be GPL-compatible.
To relicense/close-source later, swap `pedalboard` for LGPL/permissive components
(SoundTouch, Signalsmith Stretch).
