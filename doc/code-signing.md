# Code signing policy

[Back to the README](../README.md)

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by
[SignPath Foundation](https://signpath.org).

## What is signed

The installer, the uninstaller and `DCS-Discord.exe` of the releases on
[GitHub](https://github.com/332fg-raven/dcs-discord/releases). They are built from this repository by
GitHub Actions. Third-party files inside the installer, such as the Python runtime, are not signed
with this certificate.

## Team roles

| Role | Does | Members |
|---|---|---|
| Authors | Change the source code and build scripts | [332fg-raven](https://github.com/332fg-raven) |
| Reviewers | Review changes from anyone else before they are merged | [332fg-raven](https://github.com/332fg-raven) |
| Approvers | Approve each signing request | [332fg-raven](https://github.com/332fg-raven) |

Every member uses multi-factor authentication for GitHub and SignPath.

## Privacy statement

This program will not transfer any information to other networked systems unless specifically
requested by the user or the person installing or operating it.

In detail:

- **Discord login:** when you click **Authorize** in Discord the first time, or again after the saved
  login stops working, the app sends the one-time code from Discord to `streamkit.discord.com` and
  receives a login token. The token is stored on your computer, in
  `%APPDATA%\DCS-Discord\token.json`.
- **Voice channels:** the app reads who is in your channel and who is speaking from the Discord
  desktop app on your computer, and asks it to switch channels when you press a key. What Discord
  does with that is covered by [Discord's privacy policy](https://discord.com/privacy).
- **DCS:** the app and the overlay talk only over your computer's loopback address (`127.0.0.1`).
- **Updates:** if you leave **Check GitHub for a newer version** ticked in setup, the app asks
  `api.github.com` for the latest release when it starts. It also does when you choose **Check for
  updates**, and it downloads from GitHub when you choose **Install version X**. GitHub receives your
  IP address and the program's name, nothing else, as covered by
  [GitHub's privacy statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement).
  To stop the check at start, untick **Check for updates at start** in the tray menu.
- **No telemetry:** there are no usage statistics or crash reports.
- **Logs:** they stay on your computer. Who speaks, joins or leaves is never written to them.
