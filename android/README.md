# Sloreba for Android

The same sound and themes as on the computer, for the music on your phone. Android 8 or newer.
There is no download yet: you build the app yourself.

## Build it

You need [Android Studio](https://developer.android.com/studio), Python 3.11 or newer and Git. Then, in this folder:

    .\build.ps1      Windows
    ./build.sh       Linux and macOS

The first time, it downloads the rest: the Android tools and the source of the
[Rubber Band Library](https://breakfastquay.com/rubberband/), checked against a fixed checksum. If it says that a
licence is not accepted, open this folder in Android Studio once and accept it there.

The app is then `app/build/outputs/apk/release/app-release.apk`. Copy it to your phone and open it, or, with USB
debugging on: `adb install -r app/build/outputs/apk/release/app-release.apk`

It is signed with the test key Android Studio made on your computer. Only an app built with the same key can
replace it; to change to another one, uninstall it first.

## For the Play Store

`./store.sh` builds the file to upload, and the first time it makes the key for it, outside this repository.
[store/play-console.md](store/play-console.md) has all the steps.

## Working on it

[HANDOFF.md](HANDOFF.md) says what is done, what isn't, and how to test.
