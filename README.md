<p align="center"><img src="assets/sloreba.svg" width="96" alt=""></p>
<h1 align="center">Sloreba</h1>
<p align="center">Slowed, reverb and bass for the songs you already have.<br>
A music player for Windows and Linux that changes the sound while you listen.</p>

<p align="center"><a href="https://github.com/kairoscape/sloreba/releases/latest"><b>Download</b></a></p>

![Sloreba playing an album with the Slowed + Reverb sound](docs/dark.png)

Open a song or a whole folder, pick a sound, and keep listening: every next song gets the same sound.
When you like one, save it as an MP3.

- **Sounds:** Slowed + Reverb, Deep Slowed, Nightcore, 8D Slowed, Underwater, or your own mix of speed,
  reverb, bass and pitch. Everything changes live.
- **Effects on part of a song:** drop Underwater, Telephone or 8D on just the chorus.
- **Looks the way you like:** six themes, light or dark, or make your own.
- **Stays out of the way:** closes to the system tray, has a small floating player, and answers to the media
  keys on your keyboard (Windows).
- **Private:** works offline, has no account, no ads and no tracking.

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

## Your music

Sloreba comes with no songs and downloads none. It plays files you already have. A slowed version is still the
artist's song: before you post or sell one, you need permission from whoever owns the rights, or a song whose
licence allows it.

## For developers

How to run it from source, how the sound engine works and how releases are made: [CONTRIBUTING.md](CONTRIBUTING.md).
What changed: [CHANGELOG.md](CHANGELOG.md).

Free software under the [GNU GPL, version 3 or later](LICENSE). Built with
[Qt](https://www.qt.io), [Rubber Band](https://breakfastquay.com/rubberband/),
[pedalboard](https://github.com/spotify/pedalboard) and others; each download includes their licences.

Made by Kairoscape.
