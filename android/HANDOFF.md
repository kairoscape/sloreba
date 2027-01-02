# Sloreba for Android: where it stands

Updated 1 January 2027. How to build it: [README.md](README.md).

## Done
- Sound engine in C++ (`app/src/main/cpp`), the same sound as on the computer. Media3 plays, Compose draws.
- Song list with covers, search, sleep timer, lock screen, headphone buttons, all ten themes.
- Favourites and playlists (`library/Lists.kt`, in `files/lists.json`): each song by Android's number and by its name.
  When the list is read the numbers are put right (`Kept.healed`), so a moved song or a new phone loses nothing.
- Places (`Place.kt`): all, favourites, newest, playlists, artists, albums, folders, each with its order.
- What is up next (`QueueSheet`), rows that can be dragged (`ui/Reorder.kt`), a fast scroller (`ui/Rail.kt`).
- Own sounds (`Sound.mine`), kept with the sound settings.
- The service is a `MediaLibraryService`: Android offers to go on after a restart. It has no list to look through, and
  turns away other apps (`onConnect`), so none can learn which songs there are. Android 8 doesn't say who asks: such a
  caller may use the buttons and nothing else.
- A widget (`play/Widget.kt`), a heart on the lock screen, "open with" for songs (`content:` addresses only).
- Motion (`ui/Motion.kt`): `brisk()`, at most 300 ms for what answers a tap; a new title comes with echoes, the play
  button sends out rings. Android's "remove animations" turns all of it off.
- Phones that close apps to save power: `play/Cut.kt` notices at the next start and says where to change it, at most
  every two weeks.
- The logo is drawn by `tools/draw_logo.py`, for the computer too.
- The player: everything in the middle of the screen, the wave as a ring (`Ring` in `ui/Parts.kt`) that is dragged to
  jump. Six seconds after the last touch only the song is there; a tap brings the controls back. It stays awake while
  paused, under an open sheet and for screen readers.
- The song's picture fills the screen (`Picture` in `ui/Art.kt`, drawn by `ui/Backdrop.kt` between the theme's still
  picture and its rain or snow), darker around the ring, which tells it where it is (`Show.lens`). How much of it is
  seen behind words depends on how bright it is (`share`). Without a picture there is the snail (`Shell`,
  `res/drawable-nodpi/snail_shell.webp`, made with an image generator, only its light kept, so it takes any colour).
- Lyrics (`library/Lyrics.kt`, `ui/LyricsView.kt`): from a file or pasted, each song's in `files/lyrics/`, found by the
  song's name like the lists, and in Android's backup. Nothing is looked up online. Not read: words inside the song file.
- Mono is black and white and the default on the phone: `Look.plain` draws lines where other themes have areas. The
  computer still starts with Ice.
- A folder of pictures for songs without a cover (`library/Pictures.kt`): chosen in the settings, no new permission.
  A song keeps its picture, worked out from the two names, so nothing is stored. Never on the lock screen: they may be
  private. "Change while playing" brings another one every minute.
- Ready for the Play Store: `store/play-console.md` has the steps, `store/listing.md` the texts, `./store.sh` builds
  the signed file. The first release is called 1.0.0.
- When something goes wrong: a song that can't be played is named on the screen and skipped (`play/Trouble.kt`); without
  the C++ engine songs play as they are; after three bad starts in a row the queue, the theme and the pictures are
  forgotten (`Start.kt`); if Android closes the player, the app connects to it again; "play" on headphones wakes the app
  only if there is something to go on with (`play/HeadphoneButton.kt`), because Android closes it by force otherwise.
- Android's backup has the theme, the sounds, favourites and playlists. The queue and the picture folder stay out: their
  numbers mean something else on another phone.
- Once all music was distorted: `SoundProcessor` handed the player its whole buffer instead of only the new sound, so
  half of what was heard was left over from before. Fixed;
  `SoundProcessorTest` fails without the fix (3 s of song became 6 s of sound).
- 1.2.0, after two audits: the app's own screens use the service's `ExoPlayer` (`PlaybackService.player`); the
  `MediaController` only keeps the service alive. Outside the app nobody sees the queue (`SpeedPlayer` takes
  `COMMAND_GET_TIMELINE` away), because Media3 otherwise works through all of it with every change. `Backdrop` draws
  nothing while the music is paused. `Modifier.wipes` in `ui/Parts.kt` has the gestures.
- Songs that are converted or trimmed first (floats, many MP3 and AAC files) pass two sound steps, and then Media3 says
  "end of stream" again and again. `SoundProcessor` let the reverb ring out each time, so the last song never ended.
  `SongPlayerTest` fails without the fix.
- After 1.2.0, not in a version yet: the presets are louder (variant B of three, agreed with the owner). `LIVE_ROOM` in `src/dsp.py` and
  `kLiveRoom` in `effects.cpp` are the same number and change together. Loud recordings now meet the limiter, by up to
  about 5 dB. The engines were compared on the PC and are the same; not yet heard on a phone.

## Not done
- An hour on the phone with the screen off and no gaps: `python android/tools/gaps.py 62 gaps.log`.
- The folder of pictures on the computer (`src/cover.py` draws covers there).
- Saving songs, own themes, changing a song's details, fading from one song into the next, Android Auto (Google
  checks car apps separately), seamless change between songs of different sample rates.
- Google Play: 1.2.0 (version code 3) is in internal testing, so the next upload needs version code 4. The name
  `com.kairoscape.sloreba` is final. What is still open is at the top of `store/play-console.md`.
- Test builds use the debug key, so a phone with one of them must delete it before it can install the app from Play.
- 1.0.0 was tried on emulators with Android 17 and 8.0 (permission, list, player, notification, headphone button and
  widget all work on both), and opens on a phone with Android 16. Not tried: 9 to 15. Emulators with Android 8 need
  `hw.mainKeys=no`, or Android's own System UI falls over.
- A release here must **not** be marked "latest": the computer version looks there for its own updates.

## Tests
`JAVA_HOME` is the `jbr` folder of Android Studio. From `android/`:

    ./gradlew assembleRelease testDebugUnitTest
    ./gradlew assembleDebug assembleDebugAndroidTest        # then install both on an emulator, and:
    adb shell am instrument -w com.kairoscape.sloreba.debug.test/androidx.test.runner.AndroidJUnitRunner

Test sound on an emulator, not on a phone someone is listening to: the load alone breaks up Bluetooth sound.

## Full quality at the price of the light mode
Rubber Band runs with its full window in double precision, exactly as on the computer; the light mode is gone.
Its slowest parts are replaced by `app/src/main/cpp/fast.h`, put in place by `tools/rubberband.patch` when
`tools/fetch_rubberband.py` fetches the source (run it again after changing the patch; the build checks).

| Slowed in its own key, on the emulator | One core |
|---|---|
| Rubber Band as it comes | 9.7 % |
| what the app had until now: light mode | 3.6 % |
| now: full quality | 3.4 % |

- Medians, peaks and phases give the same bits as the original (ten minutes of music and four kinds of settings).
- With the transform, angles and resampler, ten minutes differ by -117 dB at most and -150 dB on average, same length.
- `python android/tools/stretch_test.py SONG.raw` proves both again. Run it after every change to fast.h or the patch.
- Not measured on the phone yet. There the original took 21.8 % and the light mode 7.9 %; about 8 % is expected.
- With KISS FFT (single precision) as it was, the sound drifts away from the computer's within seconds: equally good, but
  impossible to prove. Double precision is what makes the comparison above possible.
- Left to try: profile-guided optimisation (same bits), keeping finished sound for repeat-one (replays for nothing).
- Turned down, because they change the sound: fast-math, approximate `atan2`, longer steps, fewer FFT sizes,
  `OptionPitchHighSpeed`, skipping silence inside Rubber Band.
