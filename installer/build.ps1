# Builds dist\DCS-Discord-Setup-<version>.exe.
# Needs Python (py) and Inno Setup 6 (https://jrsoftware.org/isdl.php). PyInstaller is installed
# into .build\venv, not into your Python.
# The release workflow builds in stages, to sign the files in between.
param(
    [string]$Iscc,
    [ValidateSet('all', 'app', 'uninstaller', 'installer')][string]$Stage = 'all',
    [switch]$Signed # use the signed uninstaller in .build\uninstaller
)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$build = Join-Path $root '.build'

$version = (Get-Content "$root\VERSION" -Raw).Trim()
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw "VERSION must look like 1.2.3, not '$version'." }

# shown in the app's window title, with the commit when built from a git checkout
$commit = if (Get-Command git -ErrorAction SilentlyContinue) { git -C $root rev-parse --short HEAD }
New-Item -ItemType Directory -Force $build | Out-Null
[IO.File]::WriteAllText("$build\version.txt", (@($version, $commit) | Where-Object { $_ }) -join '-')

function Build-App {
    $python = "$build\venv\Scripts\python.exe"
    if (-not (Test-Path $python)) {
        py -m venv "$build\venv"
        & $python -m pip install --quiet pyinstaller
        if ($LASTEXITCODE) { throw 'Could not install PyInstaller.' }
    }

    # signing requires the product name and version in the file's properties
    $numbers = $version.Replace('.', ', ')
    [IO.File]::WriteAllText("$build\version_info.txt", @"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($numbers, 0), prodvers=($numbers, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('FileDescription', 'DCS-Discord'),
      StringStruct('FileVersion', '$version'),
      StringStruct('ProductName', 'DCS-Discord'),
      StringStruct('ProductVersion', '$version')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@)

    & $python -m PyInstaller --noconfirm --clean --noconsole --log-level WARN `
        --name DCS-Discord --icon "$root\bridge\icon.ico" --paths "$root\bridge" `
        --version-file "$build\version_info.txt" `
        --add-data "$root\dcs;dcs" --add-data "$root\settings.example.ini;." --add-data "$root\bridge\icon.ico;." --add-data "$build\version.txt;." --add-data "$root\VERSION;." `
        --distpath "$build\dist" --workpath "$build\work" --specpath $build `
        "$root\bridge\app.py"
    if ($LASTEXITCODE) { throw 'PyInstaller failed.' }
}

function Find-Iscc {
    $found = @(
        $Iscc,
        "$build\inno\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    ) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    if (-not $found) { throw 'Inno Setup not found. Install it, or pass -Iscc <path to ISCC.exe>.' }
    $found
}

$uninstallers = "$build\uninstaller"

# Inno Setup writes the unsigned uninstaller, then stops because it has no signature
function Build-Uninstaller {
    if (Test-Path $uninstallers) { Remove-Item $uninstallers -Recurse -Force }
    New-Item -ItemType Directory -Force $uninstallers | Out-Null
    & (Find-Iscc) /Qp "/DSignedUninstallerDir=$uninstallers" "$root\installer\DCS-Discord.iss"
    if (-not (Test-Path "$uninstallers\*.e32")) { throw 'Inno Setup did not write the uninstaller.' }
    $global:LASTEXITCODE = 0 # the failure was expected
}

function Build-Installer {
    $define = @(if ($Signed) { "/DSignedUninstallerDir=$uninstallers" })
    & (Find-Iscc) /Qp @define "$root\installer\DCS-Discord.iss"
    if ($LASTEXITCODE) { throw 'Inno Setup failed.' }
    Get-ChildItem "$root\dist\*.exe" | ForEach-Object { "Built $($_.FullName)" }
}

if ($Stage -in 'all', 'app') { Build-App }
if ($Stage -eq 'uninstaller') { Build-Uninstaller }
if ($Stage -in 'all', 'installer') { Build-Installer }
