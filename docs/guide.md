# Guide

## Files

- Plays MP3, FLAC, WAV, OGG, M4A, AAC, OPUS, WMA and AIFF. It can't open protected files from streaming apps.
- Saves 320 kbps MP3 to `Music/Sloreba`. You can choose another folder.

## Keys

| Key | |
|---|---|
| Space | Play or pause |
| ← → | Back or forward 5 seconds |
| N, P | Next or previous song |
| F | Add the song to your favourites, or take it out |
| Ctrl+O, Ctrl+Shift+O | Open a song, open a folder |
| Ctrl+S | Save |
| Ctrl+M | Floating player |
| Ctrl+, | Settings |
| Ctrl+Q | Quit |

The media keys on your keyboard work too. On Linux the song is also in the desktop's notification area and on the lock
screen, and the buttons on headphones work.

## Folders and favourites

- Sloreba opens with the last folder, at the song and second where you stopped. Press play to go on.
- The folder button, or the arrow beside the folder's name, lists your favourites and the last eight folders. Each
  one goes on where you left it.
- Press the heart to add a song to your favourites. They can come from any folder.
- Nothing is copied: Sloreba only notes where the songs are. A song that isn't there, for example on a disk that isn't
  connected, is shown faded and skipped, and works again when it is back.
- These notes stay on your computer, in `%APPDATA%\Kairoscape` (Windows) or `~/.config/Kairoscape` (Linux).
  `favourites.m3u8` is an ordinary playlist that other players can open.

## Your own theme

Make one in Settings, or write a small text file and put it in the *Themes folder* that Settings opens. Only `accent`
is needed.

```json
{
  "name": "Ocean",
  "accent": "#2DD4BF",
  "accent2": "#38BDF8",
  "background": "#0B1220"
}
```

For more control, add `"dark": {…}` or `"light": {…}` with any of the colours in
[ice.json](../assets/themes/ice.json).

Add `"scene": "rain"`, `"snow"`, `"fireflies"` or `"stars"` for a moving background in your colours. It rests when the
window is hidden, while the computer saves energy, and when animations are off (Windows: *Settings > Accessibility >
Visual effects*; Ubuntu: *Settings > Accessibility > Seeing*).

## Covers

If a song file has a cover inside (MP3, FLAC, M4A, OGG, OPUS, WMA, WAV, AIFF), it shows faintly in the player. Sloreba
doesn't look for covers online or in the folder.

## New versions

Sloreba asks GitHub once a day for the newest version, and shows a card when there is one. *What's new* lists the
changes. GitHub sees your internet address, as with any website; nothing about you or your music is sent. To turn it
off: *Settings > Look for new versions*. Sloreba then never goes online by itself.

- **Windows:** *Update* downloads the installer, compares it with the checksum GitHub lists, and installs it
  when you press *Restart Sloreba*.
- **Portable zip and Linux:** *Download* opens the download page.

## Downloads

- There is also a portable zip for Windows, and a `.tar.gz` for Linux: unpack it and run `./install.sh` to add
  Sloreba to your app menu.
- Linux needs a 64-bit Intel or AMD computer with Ubuntu 22.04 or something as new.
- `SHA256SUMS.txt` lets you check that a download is the real file.

## Linux desktops

- Some (GNOME) show no tray icon without an extension; closing the window then quits.
- On Wayland an app can't keep its own window on top. For the floating player, press Alt+Space and choose *Always on
  Top*. Or use the controls in the notification area.
- The glass shows your wallpaper on GNOME. Other desktops get the plain background.
