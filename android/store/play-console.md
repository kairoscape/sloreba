# Putting Sloreba on Google Play, step by step

Checked against Google's help pages on 30 December 2026. The rules change: if the Play Console says something else, it is right.

## Where it stands (30 December 2026)

Done in the Play Console: the app, its texts and pictures (draft), every declaration but one, category and contact.
1.0.0 (version code 1) is in **internal testing**, for the owner only. Nothing has been sent to Google for review.

Still open:
- Store listing, step 2: Google asks whether pictures are to be labelled as made or edited with AI. Then *Save*.
- Foreground service: needs a link to the video (`background-playback.mp4`, unlisted on YouTube).
- Then the closed test: all countries, at least 12 testers for 14 days.
- *Automatic protection* is on, Google's default for new apps.

## 1. Before the upload

1. The privacy policy must be online: `docs/privacy.md` has to be on the `main` branch. Open
   https://github.com/kairoscape/sloreba/blob/main/docs/privacy.md in a private window to check.
2. `./store.sh` makes the upload key (the first time) and the file to upload:
   `app/build/outputs/bundle/release/app-release.aab`.
3. Copy `~/keys/sloreba/upload.jks` to a second safe place and keep its password in a password manager.

## 2. Create the app

Name and texts from `listing.md`. Language English, type **App**, **Free**.
Free is for ever: Google does not let a free app become a paid one.
Leave **Play App Signing** on: Google then keeps the real key, and a lost upload key can be replaced.

## 3. App content: what to answer

| Question | Answer |
|---|---|
| Privacy policy | the address above |
| Ads | No |
| App access | Everything is available without signing in |
| Content rating | Category: all other app types. Violence, sexuality, language, drugs, gambling: no. Users talk to each other, share where they are, buy things: no |
| Target audience | 13 and older. Younger brings in Google's rules for families |
| Data safety | Does the app collect or share any of the required user data types? **No** |
| Foreground service | **Media playback.** "The user starts a song. It goes on with the screen off or in another app, and can be paused from the notification, the lock screen or headphones." Google wants a link to a video: upload `background-playback.mp4` (unlisted on YouTube works) |
| Government, financial, health, news app | No |
| Advertising ID | No |

Store settings: category **Music & Audio**, contact dev@kairoscapeinnovations.com.

## 4. The test Google demands

Personal accounts made after 13 November 2023 must first run a **closed test: at least 12 people, signed up for
14 days without a break**. Ask 15 to 20, because one who leaves can break the count.

1. **Internal testing** first, with only yourself: install from Play, play a song, lock the phone.
2. **Closed testing:** upload the same file, add the testers' Google addresses, send them the link.
   Each must press *Become a tester* and install the app from Play.
3. Read the pre-launch report, and *Android vitals* for crashes.
4. After 14 days: **Apply for production**. Google asks what the testers said and what changed, so note it down.

A phone with a test build made here must delete it first: the Play version is signed with another key.

## 5. Every update

Raise `versionCode` by one in `app/build.gradle.kts` (and `versionName` as you like), run `./store.sh`, upload, and
release to a part of the users first (*staged rollout*, 20 %).

## If something goes wrong out there

*Android vitals* shows crashes and freezes with readable names: the upload carries the lists for that. The app has no
crash reporter of its own, because it cannot go online.
