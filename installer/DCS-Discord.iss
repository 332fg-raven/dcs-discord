; Inno Setup script. Build with installer\build.ps1.

#define AppName "DCS-Discord"
; the one place the version is set is the VERSION file
#define VersionFile FileOpen(SourcePath + "..\VERSION")
#define AppVersion Trim(FileRead(VersionFile))
#expr FileClose(VersionFile)
#define AppExe "DCS-Discord.exe"
; held by the running app, see MUTEX in bridge/app.py
#define AppMutexName "DCS-Discord-Bridge"

[Setup]
AppId={{7C1B7E52-4C0E-4B8B-9E6A-2D4F3A1C9B77}
AppName={#AppName}
AppVersion={#AppVersion}
; code signing requires the product name and version in the file's properties
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
VersionInfoProductTextVersion={#AppVersion}
; set by build.ps1 -Signed, for releases
#ifdef SignedUninstallerDir
SignedUninstaller=yes
SignedUninstallerDir={#SignedUninstallerDir}
#endif
; installing into Program Files needs administrator rights
PrivilegesRequired=admin
DefaultDirName={autopf}\{#AppName}
; the DCS folders under the user's Saved Games are deliberately used from an elevated setup
UsedUserAreasWarning=no
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE
SetupIconFile=..\bridge\icon.ico
WizardSmallImageFile=wizard-icon.png
UninstallDisplayIcon={app}\{#AppExe}
; tells Explorer at the end of setup that icons and file types may have changed
ChangesAssociations=yes
OutputDir=..\dist
OutputBaseFilename={#AppName}-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "startup"; Description: "Start {#AppName} when Windows starts"; Flags: unchecked
Name: "checkforupdates"; Description: "Check GitHub for a newer version when {#AppName} starts"

[Files]
Source: "..\.build\dist\{#AppName}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"
Source: "..\README.md"; DestDir: "{app}"
; written by the release workflow
Source: "..\CHANGES.md"; DestDir: "{app}"; Flags: skipifsourcedoesntexist
Source: "..\doc\*"; DestDir: "{app}\doc"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "DCS-Discord.Bridge"

[Registry]
Root: HKLM; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#AppName}"; ValueData: """{app}\{#AppExe}"""; Tasks: startup; Flags: uninsdeletevalue
; the dcs-discord: link, which the DCS module opens to start the app
Root: HKLM; Subkey: "Software\Classes\dcs-discord"; ValueType: string; ValueData: "URL:DCS-Discord"; Flags: uninsdeletekey
Root: HKLM; Subkey: "Software\Classes\dcs-discord"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKLM; Subkey: "Software\Classes\dcs-discord\shell\open\command"; ValueType: string; ValueData: """{app}\{#AppExe}"" --autostart ""%1"""

; holds the update check chosen above, which is written in [Code] so that "no" is stored too
Root: HKLM; Subkey: "Software\DCS-Discord"; Flags: uninsdeletekey

[Run]
; redraws cached icons, which belong to the user rather than to the administrator running setup
Filename: "{sys}\ie4uinit.exe"; Parameters: "-show"; Flags: runhidden runasoriginaluser
Filename: "{app}\{#AppExe}"; Description: "Start {#AppName}"; Flags: nowait postinstall skipifsilent
; the app's own update is silent, and starts it again
Filename: "{app}\{#AppExe}"; Parameters: "--updated"; Flags: nowait runasoriginaluser; Check: IsUpdate

[UninstallDelete]
Type: files; Name: "{app}\dcs_folders.txt"

[Code]
const
  // Where Windows keeps the entry of an installed copy: the AppId above, plus _is1
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{7C1B7E52-4C0E-4B8B-9E6A-2D4F3A1C9B77}_is1';

var
  DcsPage: TInputOptionWizardPage;
  DcsFolders: TStringList;
  ManualPage: TInputDirWizardPage; // asks for the folder when none was found
  PreviousPage: TInputOptionWizardPage; // nil unless a previous version is installed

function PreviousValue(Name: String): String;
begin
  if not RegQueryStringValue(HKA, UninstallKey, Name, Result) then
    Result := '';
end;

// Offers to end a running app. True once none is running.
function CloseRunningApp: Boolean;
var
  I, ResultCode: Integer;
begin
  Result := not CheckForMutexes('{#AppMutexName}');
  if Result then
    exit;
  if SuppressibleMsgBox('{#AppName} is running. Close it and continue?', mbConfirmation,
      MB_YESNO, IDYES) <> IDYES then
    exit;
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM "{#AppExe}"', '', SW_HIDE,
    ewWaitUntilTerminated, ResultCode);
  for I := 1 to 20 do
  begin
    Result := not CheckForMutexes('{#AppMutexName}');
    if Result then
      exit;
    Sleep(500);
  end;
  // the bridge run from source is a Python process, which is left alone
  SuppressibleMsgBox('{#AppName} is still running. If you started it from source, close that ' +
    'window, then try again.', mbError, MB_OK, IDOK);
end;

function InitializeUninstall: Boolean;
begin
  Result := CloseRunningApp;
end;

// Picked on the wizard page, or with /CLEAN=yes for a silent setup
function CleanInstall: Boolean;
begin
  Result := (PreviousPage <> nil) and PreviousPage.Values[1];
end;

// Run by the app to update itself, which passes /UPDATE=yes
function IsUpdate: Boolean;
begin
  Result := CompareText(ExpandConstant('{param:UPDATE|no}'), 'yes') = 0;
end;

function SavedGames: String;
begin
  Result := ExpandConstant('{%USERPROFILE}') + '\Saved Games\';
end;

// Lists the DCS folders, and checks the most recently played one. A folder counts if it has
// settings or a log: one of the two can be missing, and other DCS* folders have neither.
procedure FindDcsFolders;
var
  Folder, DcsLog: TFindRec;
  Newest, Stamp: Int64;
  Best: Integer;
begin
  Newest := 0;
  Best := -1;
  if FindFirst(SavedGames + 'DCS*', Folder) then
  try
    repeat
      if (Folder.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0) and
         (DirExists(SavedGames + Folder.Name + '\Config') or
          FileExists(SavedGames + Folder.Name + '\Logs\dcs.log')) then
      begin
        Stamp := 0;
        if FindFirst(SavedGames + Folder.Name + '\Logs\dcs.log', DcsLog) then
        begin
          Stamp := DcsLog.LastWriteTime.dwHighDateTime;
          Stamp := Stamp * 4294967296 + DcsLog.LastWriteTime.dwLowDateTime;
          FindClose(DcsLog);
        end;
        DcsFolders.Add(SavedGames + Folder.Name);
        DcsPage.Add(Folder.Name);
        if Stamp > Newest then
        begin
          Newest := Stamp;
          Best := DcsFolders.Count - 1;
        end;
      end;
    until not FindNext(Folder);
  finally
    FindClose(Folder);
  end;
  if Best >= 0 then
    DcsPage.Values[Best] := True;
end;

// Checks the folders the previous version was installed into
procedure CheckPreviousFolders;
var
  Known: TArrayOfString;
  I, Index: Integer;
begin
  if (PreviousValue('InstallLocation') = '') or
     not LoadStringsFromFile(AddBackslash(PreviousValue('InstallLocation')) + 'dcs_folders.txt', Known) then
    exit;
  for I := 0 to GetArrayLength(Known) - 1 do
  begin
    Index := DcsFolders.IndexOf(Known[I]);
    if Index >= 0 then
      DcsPage.Values[Index] := True;
  end;
end;

// The folder typed on the manual page, without the quotes and backslash a pasted path may have.
// A trailing backslash would also escape the closing quote on the command line.
function ManualFolder: String;
begin
  Result := RemoveBackslashUnlessRoot(Trim(RemoveQuotes(Trim(ManualPage.Values[0]))));
end;

// The folders to install into: the checked ones, or the typed one when none was found. An update
// keeps to the folders that have the module, as no one is there to uncheck another.
function ChosenFolders: TStringList;
var
  Known: TArrayOfString;
  I: Integer;
begin
  Result := TStringList.Create;
  if IsUpdate then
  begin
    if LoadStringsFromFile(ExpandConstant('{app}\dcs_folders.txt'), Known) then
      for I := 0 to GetArrayLength(Known) - 1 do
        if DirExists(Known[I]) then
          Result.Add(Known[I]);
  end
  else if DcsFolders.Count = 0 then
  begin
    if ManualFolder <> '' then
      Result.Add(ManualFolder);
  end
  else
    for I := 0 to DcsFolders.Count - 1 do
      if DcsPage.Values[I] then
        Result.Add(DcsFolders[I]);
end;

// Fills in the folder typed for the previous version
procedure FillPreviousFolder;
var
  Known: TArrayOfString;
  I: Integer;
begin
  if (PreviousValue('InstallLocation') = '') or
     not LoadStringsFromFile(AddBackslash(PreviousValue('InstallLocation')) + 'dcs_folders.txt', Known) then
    exit;
  for I := 0 to GetArrayLength(Known) - 1 do
    if DirExists(Known[I]) then
      ManualPage.Values[0] := Known[I];
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := ((PageID = DcsPage.ID) and (DcsFolders.Count = 0)) or
    ((PageID = ManualPage.ID) and (DcsFolders.Count > 0));
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Folder: String;
begin
  Result := True;
  if CurPageID <> ManualPage.ID then
    exit;
  Folder := ManualFolder;
  if Folder = '' then // setup goes on without the overlay
    exit;
  // a drive root ends in a backslash, and a path without a drive depends on where setup runs
  if (ExtractFileDrive(Folder) = '') or (AddBackslash(Folder) = Folder) or not DirExists(Folder) then
  begin
    SuppressibleMsgBox('That folder does not exist. Enter the full path of your DCS folder, ' +
      'or leave the box empty to install without the overlay.', mbError, MB_OK, IDOK);
    Result := False;
  end
  else if not FileExists(Folder + '\Logs\dcs.log') and not DirExists(Folder + '\Config') then
    Result := SuppressibleMsgBox('This does not look like a DCS Saved Games folder: it has no ' +
      'Config folder or DCS log. Use it anyway?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2,
      IDYES) = IDYES;
end;

procedure InitializeWizard;
begin
  DcsFolders := TStringList.Create;
  DcsPage := CreateInputOptionPage(wpSelectDir, 'DCS World',
    'Where should the in-game overlay be installed?',
    'Check the DCS folders under Saved Games that should show the overlay. ' +
    'Restart DCS afterward if it is running.', False, False);
  FindDcsFolders;
  CheckPreviousFolders;

  ManualPage := CreateInputDirPage(DcsPage.ID, 'DCS World',
    'Where is your DCS Saved Games folder?',
    'Setup could not find it. Enter the path, for example D:\Saved Games\DCS, or leave the ' +
    'box empty to install without the in-game overlay.', False, '');
  ManualPage.Add('');
  FillPreviousFolder;

  if PreviousValue('UninstallString') <> '' then
  begin
    PreviousPage := CreateInputOptionPage(wpLicense, 'Previous version found',
      '{#AppName} ' + PreviousValue('DisplayVersion') + ' is installed in ' +
      PreviousValue('InstallLocation'),
      'Your settings and Discord login are kept in your user data folder either way.',
      True, False);
    PreviousPage.Add('Update in place: overwrite the program files where they are');
    PreviousPage.Add('Clean install: remove the previous program files and DCS module first');
    PreviousPage.Values[0] := True;
    if CompareText(ExpandConstant('{param:CLEAN|no}'), 'yes') = 0 then
      PreviousPage.Values[1] := True;
  end;
end;

// Runs just before files are copied, so canceling the wizard removes nothing
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  I, ResultCode: Integer;
  Uninstaller: String;
begin
  Result := '';
  // before a clean install too: the previous uninstaller refuses while the app runs
  if not CloseRunningApp then
  begin
    Result := '{#AppName} has to be closed before it can be installed.';
    exit;
  end;
  if not CleanInstall then
    exit;
  Uninstaller := RemoveQuotes(PreviousValue('UninstallString'));
  if not Exec(Uninstaller, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART',
      '', SW_HIDE, ewWaitUntilTerminated, ResultCode) or (ResultCode <> 0) then
  begin
    Result := 'The previous version could not be removed.';
    exit;
  end;
  // the uninstaller finishes in a copy of itself, so wait until its entry and file are gone
  for I := 1 to 120 do
  begin
    if (PreviousValue('UninstallString') = '') and not FileExists(Uninstaller) then
      exit;
    Sleep(500);
  end;
  Result := 'Removing the previous version did not finish.';
end;

// The folders that have the module, kept beside the app so that uninstalling finds them
// whichever administrator account runs it.
procedure RememberFolders;
var
  Known: TArrayOfString;
  All, Chosen: TStringList;
  I: Integer;
  ListFile: String;
begin
  ListFile := ExpandConstant('{app}\dcs_folders.txt');
  All := TStringList.Create;
  Chosen := ChosenFolders;
  try
    if LoadStringsFromFile(ListFile, Known) then
      for I := 0 to GetArrayLength(Known) - 1 do
        All.Add(Known[I]);
    for I := 0 to Chosen.Count - 1 do
      if All.IndexOf(Chosen[I]) < 0 then
        All.Add(Chosen[I]);
    SetArrayLength(Known, All.Count);
    for I := 0 to All.Count - 1 do
      Known[I] := All[I];
    SaveStringsToUTF8File(ListFile, Known, False);
  finally
    All.Free;
    Chosen.Free;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Known: TArrayOfString;
  I, ResultCode: Integer;
  Targets: String;
begin
  if (CurUninstallStep <> usUninstall) or
     not LoadStringsFromFile(ExpandConstant('{app}\dcs_folders.txt'), Known) then
    exit;
  Targets := '';
  for I := 0 to GetArrayLength(Known) - 1 do
    Targets := Targets + ' "' + Known[I] + '"';
  if Targets <> '' then
    Exec(ExpandConstant('{app}\{#AppExe}'), '--uninstall-dcs' + Targets, '', SW_HIDE,
      ewWaitUntilTerminated, ResultCode);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  I, ResultCode: Integer;
  Targets: String;
  Chosen: TStringList;
begin
  if CurStep <> ssPostInstall then
    exit;
  if not WizardIsTaskSelected('startup') then
    RegDeleteValue(HKLM, 'Software\Microsoft\Windows\CurrentVersion\Run', '{#AppName}');
  RegWriteDWordValue(HKLM, 'Software\DCS-Discord', 'CheckForUpdates',
    Ord(WizardIsTaskSelected('checkforupdates')));
  Targets := '';
  Chosen := ChosenFolders;
  try
    for I := 0 to Chosen.Count - 1 do
      Targets := Targets + ' "' + Chosen[I] + '"';
  finally
    Chosen.Free;
  end;

  RememberFolders;

  if (Targets = '') and not IsUpdate then
    SuppressibleMsgBox('No DCS folder was selected, so the in-game overlay was not installed. ' +
      'Run setup again to add it.', mbInformation, MB_OK, IDOK);
  if Targets = '' then
    exit;
  // as the normal user, so that the files in Saved Games belong to them
  if (not ExecAsOriginalUser(ExpandConstant('{app}\{#AppExe}'), '--install-dcs' + Targets, '', SW_HIDE,
      ewWaitUntilTerminated, ResultCode)) or (ResultCode <> 0) then
    SuppressibleMsgBox('The in-game overlay could not be copied into every DCS folder.',
      mbError, MB_OK, IDOK);
end;
