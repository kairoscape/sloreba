# Code signing policy

The Windows downloads are not signed yet. We are applying to SignPath Foundation. Once accepted: free code signing
provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org).

- **What is signed:** only files that GitHub Actions builds from the source code in this repository.
- **Committers, reviewers and approvers:** [kairoscapedev](https://github.com/kairoscapedev). Changes from anyone else
  are reviewed first, and every release is approved by hand.
- **Privacy:** once a day this program asks GitHub for the newest version. That can be turned off in Settings, and
  nothing about you or your music is sent (see the [guide](guide.md#new-versions)). It will not transfer any other
  information to other networked systems unless specifically requested by the user or the person installing or
  operating it.
