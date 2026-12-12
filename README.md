# Slowverb

Make **slowed + reverb**, **bass boosted**, **nightcore** and **8D** versions of your songs on
Linux and Windows. Pick a song, find the sound by ear while it plays, and save it to the
`Slowverb` folder in your Music folder.

## Install on Windows (adds it to the Start menu)

```powershell
.\install.ps1
```

This builds `Slowverb.exe` (PyInstaller, about 2 minutes), copies it to
`%LOCALAPPDATA%\Programs\Slowverb`, adds **Slowverb** to the Start menu, and adds it to
"Open with" for audio files (it never becomes the default player). No admin rights needed.
Run it again after changing the code to update, `.\install.ps1 -Remove` to uninstall (saved
songs are kept), or `.\install.ps1 -BuildOnly` to only build into `build\dist\Slowverb`.

For development, `.\run.ps1 [song]` runs straight from this folder. The first run of either
script sets up `.venv` (about 100 MB to download, mostly Qt).

Saved songs go to Windows' own Music folder (which may be `OneDrive\Music`, so OneDrive
uploads them). Playback uses WASAPI for low delay. `assets\slowverb.ico` is made from the SVG
with `python tools\make_icon.py`.

## Install on Linux (adds it to your app menu)

```bash
./install.sh
```

This copies the app to `~/.local/share/slowverb`, gives it its own Python environment, and
adds **Slowverb** with its icon to the app menu. It also appears under "Open With" for audio
files. Run `./install.sh` again after changing the code to update it, or
`./install.sh --remove` to uninstall it (saved songs are kept).

For development, `./run.sh [song]` runs straight from this folder.

## What it does

- **Presets:** Slowed + Reverb, Deep Slowed, Nightcore, 8D Slowed, Underwater.
- **Speed** (0.5×–2×), **Reverb**, **Bass** all change **live** while the song plays.
- **More:** pitch (±12 semitones), *Keep original pitch* on/off (off gives a vinyl-style
  slowdown with pure resampling and no stretching artifacts), and Underwater / Telephone /
  8D Audio.
- **Moments: effects on part of the song.** While the song plays, press **+ Add effect** to
  drop Underwater, Telephone or 8D at that point. Each moment can be adjusted:
  - Drag its bar to move it, or drag its ends to resize it.
  - Type exact times like `1:02.5` (↑/↓ nudges by 0.1 s, Shift by 1 s), or use **Now** to set
    the start or end to where the song is playing.
  - Set the fade length, and use **Preview** to hear it from just before it starts.
  - Times are shown as heard. Moments are pinned to the music itself, so they stay on the same
    part of the song when you change the speed.
- **Saving:** 320 kbps MP3 in `~/Music/Slowverb`, brought up to full loudness (-1 dBFS peak)
  without distortion.
- **Song list:** finds music in `~/Music` and `~/Downloads`. You can also browse to any file,
  drag a file onto the window, or open one from the file manager.
- **Keys:** Space play/pause · ←/→ jump 5 s · Ctrl+O choose song · Ctrl+S save ·
  Delete removes the selected moment · Esc deselects it.

### Adding a new effect

Register the effect in `EFFECTS` (`src/dsp.py`) with a name and a timeline colour, then mix it
into `FxChain.process` with `self._mix("<key>", ...)`. It then works both as a whole-song
toggle and as a droppable moment.

## How the sound works

```
song ─► speed/pitch ─► headroom ─► bass shelf ─► underwater ─► telephone ─► reverb ─► 8D ─► limiter ─► speakers / MP3
```

- **Speed/pitch** (`src/stream.py`):
  - With the original pitch kept, it uses Rubber Band's R3 engine in real-time mode, so speed
    changes are heard immediately.
  - In tape mode, a windowed-sinc resampler reads the song faster or slower.
- **Effects** (`src/dsp.py`): block-based, with state kept between blocks.
  - Filters are RBJ biquads, and the reverb is Freeverb (JUCE, through pedalboard).
  - The input is first turned down by about as much as the bass and reverb will add. The
    lookahead limiter therefore only acts as a safety net and never chops the bass, which was
    the source of the "distortion on Bluetooth" problem.
  - On a loud master song, every preset measures about 95 dB SDR.
- **Playback** (`src/player.py`):
  - A render thread works about 90 ms ahead, and the sound-card callback only copies data.
  - Play/pause fades in and out, and seeks and mode switches crossfade, so nothing clicks.
- **Export** (`src/audio_io.py`) runs exactly the same chain offline. Live playback and the
  saved file therefore sound the same.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests -t .        # Linux
.venv\Scripts\python -m unittest discover -s tests -t .    # Windows
```

These cover the effect chain (headroom, limiter, filters), pitch and length after a slowdown,
how clean the resampler is, moments (where they land, and that they fade without clicks), and
export loudness.

## Requirements

Python 3.11+, and optionally `ffmpeg` for .m4a/.opus files (on Windows:
`winget install ffmpeg`). On Linux also PortAudio (`sudo apt install libportaudio2`); the
Windows packages include it.

## License

`pedalboard` and Rubber Band are GPL, so if you distribute this app, it must be
GPL-compatible.
