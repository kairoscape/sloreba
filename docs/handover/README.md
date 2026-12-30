# Set up outside this repository

- GitHub: repository `kairoscape/sloreba`, public since 23 December 2026. No secrets, no cloud accounts, no server.
- Private vulnerability reporting is on (Settings > Code security). SECURITY.md points to it.
- GitHub shows the account behind every push and build here, so use the company account for both.
- The Windows downloads are not code-signed yet. SignPath Foundation signs open source projects for
  free, but wants proof that a program is used and trusted (https://signpath.org/apply). See docs/code-signing.md.
- The name was checked on GitHub, PyPI and the web (December 2026), not in trademark registers.
- Android (`android/`): `store.sh` makes the upload key for the Play Store in `~/keys/sloreba/upload.jks`, and writes
  its password to `android/keystore.properties`, which Git ignores. Whoever takes over needs both, or asks Google for a new
  upload key: Google keeps the real signing key (Play App Signing). Steps: `android/store/play-console.md`.
- The app and its store page link to `docs/privacy.md` on GitHub. If the repository moves, change the address in
  `ui/About.kt` and in the Play Console.
