# Development

[Back to the README](../README.md)

## Running from source

Needs Python 3.9 or later.

1. `py install.py` installs the DCS module into the most recently used DCS folder under Saved Games.
   Use `py install.py --dcs "C:\Users\you\Saved Games\DCS"` to choose another, and add `--uninstall`
   to remove it.
2. Run `dev-tools\start-bridge.bat` for the console bridge, or `py bridge\app.py` for the tray app.

`dev-tools\install-dev.bat` does both steps with the console bridge. Exit the installed app first:
only one tray app can run at a time.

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

## Secrets

A fork copies the whole repository, so never commit a secret, not even one that is later
removed: it stays in the history. CI runs code from pull requests and has no secrets. If a release
job ever needs one, such as a signing certificate, put it in a separate workflow that does not run
for pull requests, and store it in a GitHub environment that only `main` may use.

## Layout

| Folder | Contents |
|---|---|
| `bridge` | The Python app: Discord connection, tray and settings |
| `dcs` | The DCS module and hook |
| `installer` | Inno Setup script and build script |
| `dev-tools` | Batch files for running from source |
| `doc` | This documentation |
