# Builds dist\DCS-Discord-Setup-<version>.exe.
# Needs Python (py) and Inno Setup 6 (https://jrsoftware.org/isdl.php). PyInstaller is installed
# into .build\venv, not into your Python.
param([string]$Iscc)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$build = Join-Path $root '.build'

$version = (Get-Content "$root\VERSION" -Raw).Trim()
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw "VERSION must look like 1.2.3, not '$version'." }

# shown in the app's window title, with the commit when built from a git checkout
$commit = if (Get-Command git -ErrorAction SilentlyContinue) { git -C $root rev-parse --short HEAD }
New-Item -ItemType Directory -Force $build | Out-Null
[IO.File]::WriteAllText("$build\version.txt", (@($version, $commit) | Where-Object { $_ }) -join '-')

if (-not $Iscc) {
    $Iscc = @(
        "$build\inno\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    ) | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $Iscc) { throw 'Inno Setup not found. Install it, or pass -Iscc <path to ISCC.exe>.' }

$python = "$build\venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    py -m venv "$build\venv"
    & $python -m pip install --quiet pyinstaller
    if ($LASTEXITCODE) { throw 'Could not install PyInstaller.' }
}

& $python -m PyInstaller --noconfirm --clean --noconsole --log-level WARN `
    --name DCS-Discord --icon "$root\bridge\icon.ico" --paths "$root\bridge" `
    --add-data "$root\dcs;dcs" --add-data "$root\settings.example.ini;." --add-data "$root\bridge\icon.ico;." --add-data "$build\version.txt;." --add-data "$root\VERSION;." `
    --distpath "$build\dist" --workpath "$build\work" --specpath $build `
    "$root\bridge\app.py"
if ($LASTEXITCODE) { throw 'PyInstaller failed.' }

& $Iscc /Qp "$root\installer\DCS-Discord.iss"
if ($LASTEXITCODE) { throw 'Inno Setup failed.' }
Get-ChildItem "$root\dist\*.exe" | ForEach-Object { "Built $($_.FullName)" }
