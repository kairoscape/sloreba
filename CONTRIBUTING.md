# Working on Sloreba

Bug reports and ideas are welcome as issues. For anything bigger than a fix, please open an issue first.
Sloreba is meant to stay simple: one main thing per screen, and only a few settings.

## Run from source

You need Python 3.11 or newer (we test with 3.13) and a C++ compiler, which builds the
[Rubber Band Library](https://breakfastquay.com/rubberband/) from its official source once:
Visual Studio Build Tools on Windows, `g++` on Linux. Linux also needs
`sudo apt install python3-venv libportaudio2 libxcb-cursor0`, and `libfftw3-dev` to build the faster version.

```
.\run.ps1 [song or folder]      Windows
./run.sh [song or folder]       Linux
```

The first run downloads about 150 MB of Python packages into `.venv`.

## Tests

```
.venv\Scripts\python -m unittest discover -s tests -t .      Windows
.venv/bin/python -m unittest discover -s tests -t .          Linux
```

They need no speakers: `tests/fakes.py` has a pretend sound card. Please add a test with a fix.
Use generated tones in tests, never real songs.

## Adding a theme

Make one in the app (Settings, *Make your own*), or write the file by hand: [the guide](docs/guide.md#your-own-theme) shows how. To offer it to
everyone, copy it from your themes folder to `assets/themes/` as `your-theme.json` and open a pull request. The
tests check that text stays readable on it, dark and light.

## Adding a new effect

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
  - The input is first turned down by about two thirds of what the bass and reverb will add
    (`LIVE_ROOM`). The lookahead limiter takes care of the rest, up to about 5 dB on a loud
    master, without chopping the bass, which was the source of the "distortion on Bluetooth" problem.
  - Saved songs leave room for all of it, so the limiter has nothing to do there.
- **Playback** (`src/player.py`):
  - A render thread works about 90 ms ahead, and the sound-card callback only copies data.
  - Play/pause fades in and out, and seeks and mode switches crossfade, so nothing clicks.
- **Export** (`src/audio_io.py`) runs exactly the same chain offline. Live playback and the
  saved file therefore sound the same.

## Making a release

1. Set the version in `src/__init__.py` and describe it in `CHANGELOG.md`.
2. Update the packages if needed:
   `uv pip compile requirements-build.in --universal --python-version 3.13 --generate-hashes --no-header -o requirements.lock`
3. Push a tag such as `v1.2.3`. GitHub builds the installer, zip, AppImage and tar.gz, tests them, and makes a
   **draft** release.
4. Try the downloads, then press Publish.

## Licence

GPL-3.0-or-later. By contributing you agree that your work is under it too. Every library in the
downloads must be compatible with it; `tools/collect_licenses.py` lists them.
