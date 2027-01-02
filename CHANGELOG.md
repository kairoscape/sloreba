# Changelog

## 0.14.2 (not released yet)

- **The sounds are louder:** up to about 4 dB closer to the original song. Saved songs are as they were.
- **The first time, songs play slowed,** with *Slowed + Reverb*. *Original* is one click away. If you already use
  Sloreba, your sound stays as it is.
- **The sleep timer waits** while the music is paused.
- **Moving themes rest** while the music is paused.

## Android, next version (not released yet)

- **The sounds are louder,** as on the computer.

## 0.14.1 (2026-12-31)

- **Linux updates itself.** From this version on, *Update* fetches the new version, checks it and puts it in place, as on
  Windows. That goes for an installed Sloreba and for the AppImage.
- **After an update the music goes on by itself** if it was playing, on Windows too.
- **The window with what is new** opens in the middle of Sloreba again. On GNOME it opened too low, with its buttons
  below the screen.
- **Lyrics you add while a song is just opening** stay on the screen.
- **The small windows** are as large as what is in them, and can no longer be blown up to the whole screen.

## Android 1.2.0 (not released yet)

- **Songs end.** With many files the player never noticed that the last song was over: it went on playing silence and
  kept the phone awake.
- **New phones start slowed:** the first song plays with *Slowed + Reverb*. *Original* is one tap away.
- **The sleep timer** shows when it stops, waits while the music is paused, and can stop at the end of the song.
- **Gestures:** swipe sideways for the next or previous song, down to close the player, up for what is next. A tap inside
  the ring plays and pauses. Two taps on a slider put it back.
- **Paused, the player uses no power:** the picture stands still. While music plays it is drawn less often, and looks the same.
- **A tap in a list of thousands of songs** answers sooner.
- **Searching** starts at the first result, and the list is where you left it afterwards.
- **The widget** shows the song and its cover at once, also when nothing plays.
- **Songs opened from another app** have their cover, lyrics and wave, if they are on the phone.
- **Voice messages and recorded calls** are no longer among the songs.
- **Screen readers** can read and change the place in the song.
- **Back** leaves the licences, not the whole page.

## Android 1.1.0 (not released yet)

- **Lyrics:** give a song its words, from a file or by pasting them. With an .lrc file each line lights up when it is
  sung, and a tap on a line goes there.
- **The song's picture fills the screen.** The wave is a ring around a clear window in the middle; drag along it to
  jump. When you leave the phone alone, the whole picture lights up.
- **Everything in the player is in the middle of the screen.**
- **Songs without a cover** get a large snail.
- **Mono is black and white,** without grey, and it is the first theme you see.
- **Quicker:** screens, panels and buttons take less than half as long as before.

## Android 1.0.0 (not released yet)

- **The first Sloreba for the Play Store.**
- **A new logo:** a snail whose shell is the groove of a record around a play sign. Some moments need a slower song.
- **Your own playlists,** and artists, albums, sorting, and what is up next, all in the order you like.
- **Your own sounds:** give a mix a name and keep it.
- **On the lock screen, in the notification and on the home screen:** a heart, a widget, and Android offers to go on
  with your song after a restart.
- **Everything in the middle,** and it moves as slowly as the song plays, with an echo.
- **The cover is part of the player:** it melts into the theme, behind the rain and snow.
- **Your own pictures** for songs without a cover.
- **Easier to find:** a real button for the sound, and an arrow where the player opens.
- **Larger text fits,** and the app no longer starts in white.
- **When something goes wrong,** it says so and goes on: with broken songs, and when the app couldn't start.

## 0.14.0 (2026-12-31)

The player looks new, and does what the phone version does.

- **The song's cover fills the window.** The wave is a ring around a clear window in the middle; drag along it to jump.
- **Everything is in the middle,** and the sound buttons and sliders lie on the picture instead of in boxes.
- **Lyrics:** give a song its words, from a file, by pasting them or by dropping a file on the window. With an .lrc file
  each line lights up when it is sung, and a click on a line goes there. Words inside the song's file, or beside it with
  the same name, are found by themselves.
- **Your own playlists.** Right-click a song in the list, or use the three dots beside the volume. Sloreba also opens
  .m3u and .m3u8 playlists of other players.
- **Your own sounds:** press *Save this sound* and give it a name.
- **Songs without a cover** get a large snail, or pictures from a folder you choose in Settings.
- **A sleep timer,** behind the three dots: after 15, 30 or 60 minutes, or after this song.
- **Play next,** and searching a long list of songs (Ctrl+F).
- **Black and white is the first theme you see.** If you chose a theme yourself, it stays.
- **A new logo:** a snail whose shell is the groove of a record around a play sign.

Linux catches up with Windows:

- **About a third less work for the processor** while a slowed song plays, with the same sound.
- **Media controls.** The song, its cover and the buttons are in the notification area and on the lock screen. Media
  keys and the buttons on headphones work.
- **Glass on GNOME,** Ubuntu's desktop: the window takes on the colours of your wallpaper, as on Windows.
- **No gaps when the computer is busy.** The song's work now really goes first; on most Linux computers it didn't.
- **Moving themes rest** in power saver mode and when animations are turned off.
- **Opening a song from the file manager** brings Sloreba to the front on Wayland.
- **The file dialogs are your desktop's own,** and light or dark follows it on every desktop. The download no longer
  brings a whole GTK along, which didn't get on with newer systems.
- The volume settings call it Sloreba, not "ALSA plug-in".

## 0.13.0 (2026-12-23)

- **Moving themes: Rain, Snow, Fireflies and Night sky.** Rain runs down a window at night, snow falls, stars twinkle.
  They move only around the cards, never behind text, and stop when the window is hidden, when the computer saves
  energy or when animations are turned off in Windows. Your own themes can have them too: `"scene": "rain"`.
- **The song's cover in the player.** If a song file has its own cover, it shows faint and greyed at the right of the
  player and fades out towards the title. Nothing is looked up online. A song without one looks as before.
- **New versions are hard to miss.** A card with what is new and an *Update* button, instead of a line of small text.
- **What's new.** A page with the release notes, for the new version and, in Settings, for the one you have.
- **Looks for new versions by itself.** Once a day, without asking first. You can turn it off in Settings.
- **Settings says where you stand:** the newest version, a new one, or no answer from GitHub.
- **After an update** Sloreba says once that it worked.

## 0.12.0 (2026-12-23)

- **Goes on where you stopped.** Sloreba opens with your last folder, at the same song and second. It waits for you to
  press play.
- **Your last folders.** The folder button lists the last eight, and each one goes on where you left it.
- **Favourites.** Press the heart, or F. Songs from any folder come together in one list.
- **Songs and folders can come and go.** A song that isn't there is faded and skipped, never a reason to stop, and
  works again when its disk is back. New songs in the open folder show up by themselves.
- **Half the memory for songs.** A 16-bit song is kept exactly; an MP3 or M4A to within 90 dB below the music, far
  under what can be heard. Files with more than 16 bits are kept as they are.
- **The effects need about half the processor time**, with the same result to the last bit.
- **Steadier sound.** On a very busy computer Sloreba now works further ahead after a gap, and an error in one moment
  of a song no longer silences the player.
- A smaller download on Windows.

## 0.11.1 (2026-12-23)

Lighter and faster. The sound is the same.

- **Big folders open at once.** A folder with 1,000 songs froze the window for seconds.
- **Jumping within a song costs nothing extra.** Until now, playing at normal speed took more of the processor after a
  jump, until the song ended, and the very highest tones came out a little quieter.
- **Smooth sliders.** Dragging one no longer redraws the whole waveform at every step.
- **Quicker from one song to the next.** The waveform is prepared while the song loads.
- **Slowing down without *Keep original pitch*** takes about a quarter of the processor time it did.
- **Saving a song** needs about a third of the memory.
- **At the start** Sloreba sets aside about 240 MB less memory.

## 0.11.0 (2026-12-23)

- **News of new versions.** Sloreba asks once whether you want it; you can change that in Settings, where there is
  also a *Check now*. It then asks GitHub once a day, and shows one quiet line when there is a new version.
- **Update from inside the app (Windows).** *Update* downloads the installer, checks that it arrived undamaged, and
  waits until you press *Restart Sloreba*. On Linux and in the portable version, *Download* opens the download page.
- Without your yes, Sloreba still never goes online.
- The installer can no longer be cancelled half way: that could leave a Sloreba that didn't start.

## 0.10.2 (2026-12-23)

- The copyright line now says Kairoscape. Nothing else changed in the app.

## 0.10.1 (2026-12-23)

The first version for everyone. (0.10.0 was not published.)

- New look: one soft window without a title bar. On Windows it takes on the colours of your wallpaper, like glass.
- Themes: six to choose from in the new Settings window, and a maker for your own. A theme is a small text file,
  so you can share it.
- Much lighter: while a song plays, the window itself needs about 1% of one processor core.
- The song's own work goes before other programs', so it keeps playing without gaps when your computer is busy.
- The window opens in the middle of the screen, and keeps the size you gave it.
- The reverb rings out at the end of a song, as it does in a saved one.
- After a minute of silence Sloreba lets go of the speakers, so a laptop can go to sleep.
- Opening a long M4A takes half the memory it did.
- The fade time of an effect can be read again.

## 0.9.1 (2026-12-22)

The first version with ready-made downloads. It was not published.

- New name: **Sloreba**, from SLOw, REverb and BAss. It was called Slowverb before.
- Keeps playing from the system tray when you close the window.
- Floating player: a small window that stays on top.
- Media keys on your keyboard work while you use another app (Windows).
- Shuffle, repeat the album or one song, and volume.
- If your headphones disconnect, the music moves to the next speaker.
- Plays .m4a, .aac and .opus without installing anything else.
- Saved songs keep their title and artist.
- Opens much faster than the first builds, and is a smaller download.
- Windows installer and portable zip, Linux AppImage and tar.gz.

## Before that

These versions were made for our own use and had no downloads. The code of each one is at its tag.

- **0.9.0** (2026-12-22): the first build with the new name. It opened too slowly, so it was never released.
- **0.5.0** (2026-12-19): play a whole folder, with the sound carried from song to song. Album sidebar and light mode.
- **0.4.0** (2026-12-12): Windows version.
- **0.3.0** (2026-10-09): rebuilt sound engine and window. Effects on part of a song.
- **0.2.0** (2026-09-22): Underwater, Telephone and 8D effects.
- **0.1.0** (2026-09-21): first prototype. Slow down, reverb and bass boost with live preview.
