# Slowverb

Make **slowed + reverb**, **bass boosted**, **nightcore** and **8D** versions of your songs on
Linux and Windows. Pick a song, find the sound by ear while it plays, and save it.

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

Playback uses WASAPI for low delay. `assets\slowverb.ico` is made from the SVG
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
- **Play a whole folder (an album):** "or play a whole folder" on the start screen,
  **Open folder…** in the song list, Ctrl+Shift+O, drop a folder on the window, or right-click a
  folder in Explorer > **Play in Slowverb** (Windows 11: *Show more options* first).
  - Songs play one after another in track order (2 before 10, CD1 before CD2), the next one
    decoded ahead so it starts without a gap. Unreadable files are skipped.
  - ⏮ / ⏭ beside the play button (or P / N). ⏮ a few seconds into a song restarts it.
  - A sidebar lists the album you're in, with the playing song marked; click any song to play it.
    Opening a single song puts the songs from its folder in the sidebar too.
- **The sound carries on.** Whatever speed, reverb, bass, pitch and effects you set stays on for
  the next song and the one after, and is remembered when you close and reopen Slowverb. Change it
  any time; the new sound is what plays from then on. Moments are the exception: they belong to
  the song they were placed on.
- **Moments: effects on part of the song.** While the song plays, press **+ Add effect** to
  drop Underwater, Telephone or 8D at that point. Each moment can be adjusted:
  - Drag its bar to move it, or drag its ends to resize it.
  - Type exact times like `1:02.5` (↑/↓ nudges by 0.1 s, Shift by 1 s), or use **Now** to set
    the start or end to where the song is playing.
  - Set the fade length, and use **Preview** to hear it from just before it starts.
  - Times are shown as heard. Moments are pinned to the music itself, so they stay on the same
    part of the song when you change the speed.
- **Saving:** 320 kbps MP3, brought up to full loudness (-1 dBFS peak) without distortion.
  - Saves to `Music/Slowverb` on this computer by default. If Windows moved Music into
    OneDrive, the default is the local `%USERPROFILE%\Music\Slowverb` instead, so nothing is
    uploaded unless you choose a synced folder (the app then says "uploads to OneDrive").
  - **Change** under the Save button picks any folder; it is remembered in
    `%APPDATA%\Kairoscape\Slowverb.ini` (`~/.config/Kairoscape/Slowverb.ini` on Linux).
- **Song list:** finds music in Music, Downloads and the folder around your save folder
  (save to `D:\My Music\Music\Slowverb` and `D:\My Music\Music` is listed too). Songs that are
  only in OneDrive are listed by name without being downloaded. You can also browse to any file,
  drag a file onto the window, or open one from the file manager.
- **Light and dark mode:** follows Windows' setting until you pick one with the link at the bottom
  of the sidebar; the choice is remembered.
- **Keys:** Space play/pause · ←/→ jump 5 s · Ctrl+O choose song · Ctrl+Shift+O play a folder · N/P next/previous song · Ctrl+S save ·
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
