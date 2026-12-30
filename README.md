# Sloreba for Android: music in the background

What the video shows:

1. The user presses play in Sloreba.
2. The user goes to the home screen: the song goes on.
3. The user pauses and resumes it from the notification.
4. The phone is locked: the song goes on, with its controls on the lock screen.

![The recording: play, home screen, notification, lock screen](background-playback.gif)

**[The video as mp4](https://github.com/kairoscape/sloreba/raw/store-video/background-playback.mp4)** (32 seconds, 1.3 MB, a
screen recording without sound)

This is why the app uses Android's `FOREGROUND_SERVICE_MEDIA_PLAYBACK` permission. The app itself is on
[main](https://github.com/kairoscape/sloreba). Google's reviewers open this page, so this branch has to stay.
