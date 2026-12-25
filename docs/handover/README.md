# Set up outside this repository

- GitHub: repository `kairoscape/sloreba`, public since 23 December 2026. No secrets, no cloud accounts, no server.
- Private vulnerability reporting is on (Settings > Code security). SECURITY.md points to it.
- GitHub shows the account behind every push and build here, so use the company account for both.
- The Windows downloads are not code-signed yet. SignPath Foundation signs open source projects for
  free, but wants proof that a program is used and trusted (https://signpath.org/apply). See docs/code-signing.md.
- The name was checked on GitHub, PyPI and the web (December 2026), not in trademark registers.
- Android (`android/`): no signing key exists yet, test builds use Android Studio's debug key. The release key must be
  kept outside this repository; whoever takes over needs it, and its passwords, to update the app.
