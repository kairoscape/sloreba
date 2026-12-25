# Sloreba for Android: where it stands

Updated 26 December 2026. Branch `android`, nothing pushed yet.

## Done
- Sound engine in C++ (`app/src/main/cpp`), the same sound as on the computer. Media3 plays, Compose draws.
- Song list, search, favourites, folders, queue, sleep timer, lock screen, headphone buttons, all ten themes.
- Flat player: the cover first; without one, the song's own shape.
- First evening on a Galaxy A26: the music was distorted in every mode. `SoundProcessor` handed the player its whole
  buffer instead of only the new sound, so half of what was heard was left over from before. Fixed;
  `SoundProcessorTest` fails without the fix (3 s of song became 6 s of sound).

## Not done
- An hour on the phone with the screen off and no gaps: `python android/tools/gaps.py 62 gaps.log`, the phone unplugged
  from everything else. Start sessions of it only while nobody needs the phone.
- Saving songs, own themes, fast scrolling, seamless change between songs of different sample rates.
- A signing key of its own (kept outside the repository) before any release: test builds use the debug key.
  The name `com.kairoscape.sloreba` is final once it is in the Play Store.
- A release here must **not** be marked "latest": the computer version looks there for its own updates.

## Commands
`JAVA_HOME` is the `jbr` folder of Android Studio. From `android/`:

    ./gradlew assembleRelease testDebugUnitTest
    ./gradlew assembleDebug assembleDebugAndroidTest        # then install both on an emulator, and:
    adb shell am instrument -w com.kairoscape.sloreba.debug.test/androidx.test.runner.AndroidJUnitRunner

Test sound on an emulator, not on a phone someone is listening to: the load alone breaks up Bluetooth sound.

## Faster without losing any quality (researched, nothing tried yet)
On the A26, slowing a song in its own key takes 7.9 % of one core with Rubber Band's short window, which the app uses,
and 21.8 % with the full one, which the computer uses and which sounds better. Everything else is below 1 %.
So the aim is a full window that is cheap enough to be the only one. Gains are estimates until measured.

| Order | Idea | Gain on the full window | Sound |
|---|---|---|---|
| 0 | Profile with simpleperf; keep renders of ten minutes to compare with | - | - |
| 1 | NEON versions of the double `atan2` and `sincos` (SLEEF, within 1 ULP) | 10-20 % | rounding |
| 2 | PFFFT instead of KISS FFT (same precision, BSD-like licence) | 10-15 % | rounding |
| 3 | Profile-guided and link-time optimisation | 10-25 % | the same |
| 4 | NEON for phase advance, medians and the resampler's filter | 15-30 % | rounding |
| 5 | Keep finished sound for repeat-one and jumping back | all of it, on replays | identical |

Together perhaps 10-13 % of a core. Passes only if ten minutes of music differ from before by at most -96 dB at the
highest and -120 dB on average, do not drift apart, and are exactly as long.
- Found on the way: R3 works in double precision, so the "vector sines" in `CMakeLists.txt` are not used by it, and that
  routine is broken in Rubber Band itself (three of four values). Never build with `PROCESS_SAMPLE_TYPE=float` as it is.
- Turned down, because they change the sound: fast-math, approximate `atan2`, longer steps, fewer FFT sizes,
  `OptionPitchHighSpeed`, skipping silence inside Rubber Band. Playing through the phone's own decoder chip saves power
  when no effect is on, but nobody could show that it is bit for bit the same.
