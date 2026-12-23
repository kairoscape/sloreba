<p align="center"><img src="assets/sloreba.svg" width="96" alt=""></p>
<h1 align="center">Sloreba</h1>
<p align="center"><b>Hear the songs you already have in a new way.</b><br>
A free music player for Windows and Linux that slows songs down, adds reverb and deepens the bass while you listen.</p>

<p align="center">
<a href="https://github.com/kairoscape/sloreba/releases/latest"><b>Download</b></a> ·
<a href="#what-you-can-do">What you can do</a> ·
<a href="#themes">Themes</a> ·
<a href="#questions">Questions</a>
</p>

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/light.png">
  <img src="docs/dark.png" alt="Sloreba playing an album with the Slowed + Reverb sound">
</picture>

## Why Sloreba

Slow a song down a little, let it echo, and it can feel like a different song: calmer, deeper, better for a late
night, a long drive, studying or winding down. That is what people love about "slowed + reverb".

Usually you have to hope somebody has already made that version, or make it yourself in an audio editor, one song at
a time. Sloreba does it as the song plays. Choose a sound once and your whole music folder plays that way.

The name says what it does: **slo**w, **re**verb, **ba**ss.

## What you can do

- **Listen your way.** Start with Slowed + Reverb, Deep Slowed, Nightcore, 8D Slowed or Underwater, or set the
  speed, reverb, bass and pitch yourself. You hear every change straight away.
- **Play whole albums.** Open a folder and the sound you chose carries on from song to song.
- **Shape one moment.** Put Underwater, Telephone or 8D on just the chorus, or any other part.
- **Keep the ones you like.** Save your version as an MP3. Your original file is never changed.
- **Make it yours.** Six themes, light or dark, or your own colours.
- **Let it run in the background.** It closes to the system tray, has a small floating player, and answers to the
  media keys on your keyboard (Windows).
- **Keep it private.** It works offline, with no account, no ads and no tracking.

<p align="center"><img src="docs/mini.png" width="380" alt="The floating player"></p>

## Download

| | |
|---|---|
| **Windows 10 or 11** | `Sloreba-Setup-….exe` installs it for you, no admin rights needed. Or use the portable zip. |
| **Linux** (64-bit Intel or AMD, Ubuntu 22.04 or newer and similar) | `Sloreba-….AppImage`: make it executable and open it. Or unpack the `.tar.gz` and run `./install.sh` to add it to your app menu. |

Everything is on the [Releases page](https://github.com/kairoscape/sloreba/releases/latest).

**Windows may say "Windows protected your PC".** That's because Sloreba is new and not yet signed with a paid
certificate. Choose *More info*, then *Run anyway*. To be sure you have the real file, compare it with
`SHA256SUMS.txt` on the same page.

## Themes

Open Settings (the cog, or Ctrl+,) to choose a theme or make your own from three colours.

![The six themes that come with Sloreba](docs/themes.png)

A theme is a small text file, so you can share yours or use someone else's: put it in the *Themes folder* that
Settings opens. Only `accent` is needed; Sloreba works out the rest and keeps text readable.

```json
{
  "name": "Ocean",
  "accent": "#2DD4BF",
  "accent2": "#38BDF8",
  "background": "#0B1220"
}
```

For more control, add `"dark": {…}` or `"light": {…}` with any of the colours in
[ice.json](assets/themes/ice.json). Made a good one? [Send it in](CONTRIBUTING.md#adding-a-theme) and it can come
with the app.

## Good to know

- Plays MP3, FLAC, WAV, OGG, M4A, AAC, OPUS, WMA and AIFF. It can't open protected files from streaming apps.
- Saves 320 kbps MP3 to `Music/Sloreba` on your own computer. You can choose another folder.
- On Linux, some desktops (GNOME) show no tray icon without an extension; closing the window then quits. On
  Wayland, the floating player may not stay on top.

| Key | |
|---|---|
| Space | Play or pause |
| ← → | Back or forward 5 seconds |
| N, P | Next or previous song |
| Ctrl+O, Ctrl+Shift+O | Open a song, open a folder |
| Ctrl+S | Save |
| Ctrl+M | Floating player |
| Ctrl+, | Settings |
| Ctrl+Q | Quit |

## Questions

**Does it come with music?** No. It plays files you already have, and it doesn't download any.

**Can I post a version I made?** A slowed version is still the artist's song. Before you post or sell one, you need
permission from whoever owns the rights, or a song whose licence allows it.

**Is it really free?** Yes. Sloreba is free software under the [GNU GPL, version 3 or later](LICENSE). You can use it
for anything, look at the code, change it and share it. If you share your own version, it has to stay under the same
licence, with its code available.

**Something doesn't work, or you have an idea?**
[Open an issue](https://github.com/kairoscape/sloreba/issues). For a security problem, see [SECURITY.md](SECURITY.md).

## For developers

Sloreba is written in Python, with [Qt](https://www.qt.io) for the window,
[Rubber Band](https://breakfastquay.com/rubberband/) for speed and pitch, and
[pedalboard](https://github.com/spotify/pedalboard) for the reverb. Each download includes the licences of everything
it uses.

- [CONTRIBUTING.md](CONTRIBUTING.md): run it from source, how the sound works, and how to add a theme or an effect.
- [CHANGELOG.md](CHANGELOG.md): what changed in each version.

Made by Kairoscape.
