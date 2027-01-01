# Development

[Back to the README](../README.md)

## Running from source

Needs Python 3.9 or later.

1. `py install.py` installs the DCS module into the most recently used DCS folder under Saved Games.
   Use `py install.py --dcs "C:\Users\you\Saved Games\DCS"` to choose another, and add `--uninstall`
   to remove it.
2. Run `dev-tools\start-bridge.bat` for the console bridge, or `py bridge\app.py` for the tray app.

`dev-tools\install-dev.bat` does both steps with the console bridge. `start-bridge.bat` stops a running
`DCS-Discord.exe` first. Before `py bridge\app.py`, exit the installed app yourself: only one tray app can
run at a time.

`py dev-tools\uninstall.py` removes only the DCS module, from every DCS folder that has it, for example to
check whether it affects DCS's performance. The app and your settings stay. `--dcs <folder>` limits it to
one folder.

`dev-tools\start-bridge.bat --demo` sends made-up speakers, to check the overlay without Discord.

## Building the installer

Install [Inno Setup 6](https://jrsoftware.org/isdl.php), then run `build.bat`, or
`powershell -ExecutionPolicy Bypass -File installer\build.ps1`. The result is in `dist\`.

Set the version number in the `VERSION` file. The installer and the app take it from there, and
installing copies it into the DCS module, which reads it when DCS starts.

## Tests

Run `py -m unittest discover` on Windows. For a pull request against `main`, GitHub Actions runs the
tests, checks the Lua syntax and builds the installer.

## Releasing

Set a new number in `VERSION` and merge it into `main`. GitHub Actions then tests, builds the
installer, tags the commit and prepares a **draft** release. Read it over under Releases, then click
**Publish**. To throw a draft away, delete its tag too, or that version counts as released.

The list of changes comes from the pull requests merged since the previous tag: from their
"Release note" section, else their title. It is attached to the release as its description and
installed as `CHANGES.md`; it is not committed. The first release, without an earlier tag, only says
"First release".

## Code signing

Releases are signed through [SignPath Foundation](https://signpath.org), under the
[code signing policy](code-signing.md). Until the variable below is set, the release workflow builds
an unsigned installer and says so.

Set up once, after SignPath has accepted the project:

1. In SignPath, add the trusted build system "GitHub.com" and link it to the project `dcs-discord`.
2. Create the artifact configurations `app` and `installer` from the files in `.signpath`.
3. Create the signing policy `release-signing`, with manual approval, and an API token for a user who
   may submit to it.
4. In GitHub, create the environment `release` and limit it to the `main` branch. Give it the secret
   `SIGNPATH_API_TOKEN` and the variable `SIGNPATH_ORGANIZATION_ID`.

Each release then stops twice until a signing request is approved in SignPath: first for the app and
the uninstaller, then for the installer. It waits an hour for each.

## Secrets

A fork copies the whole repository, so never commit a secret, not even one that is later
removed: it stays in the history. CI runs code from pull requests and has no secrets. The only one,
the SignPath token, is used by the release workflow, which does not run for pull requests. Keep it in
the `release` environment, which only `main` may use, and never pass it to `ci.yml`.

## Layout

| Folder | Contents |
|---|---|
| `bridge` | The Python app: Discord connection, tray and settings |
| `dcs` | The DCS module and hook |
| `installer` | Inno Setup script and build script |
| `dev-tools` | Scripts for running from source |
| `doc` | This documentation |
