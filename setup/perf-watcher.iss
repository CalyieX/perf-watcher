; perf-watcher setup: the watcher with its own Python (python.org's embeddable package), so it needs no installed Python.
; Built by setup\build.ps1, which passes AppVersion (from perf_watcher.py) and PyVersion and prepares ..\build.
; Per user, no admin: the files go to %LOCALAPPDATA%\Programs\perf-watcher (the data folder %LOCALAPPDATA%\perf-watcher
; stays apart, so an uninstall keeps the logs and settings like uninstall.ps1 does).
#ifndef AppVersion
  #error Build with setup\build.ps1 (it passes /DAppVersion=...)
#endif

[Setup]
AppId={{5E0C7A2B-9D41-4C8E-A3F6-2B7D1E9C4A50}
AppName=perf-watcher
AppVersion={#AppVersion}
AppVerName=perf-watcher {#AppVersion}
AppPublisher=CalyieX
AppPublisherURL=https://github.com/CalyieX/perf-watcher
AppSupportURL=https://github.com/CalyieX/perf-watcher/issues
DefaultDirName={localappdata}\Programs\perf-watcher
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=perf-watcher-setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\build\perf-watcher.ico
UninstallDisplayIcon={app}\perf-watcher.ico
UninstallDisplayName=perf-watcher
VersionInfoVersion={#AppVersion}
ShowLanguageDialog=no
LanguageDetectionMethod=uilanguage

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[CustomMessages]
en.Autostart=Start perf-watcher with Windows
de.Autostart=perf-watcher mit Windows starten
en.DiagnoseName=Diagnose PC now
de.DiagnoseName=PC jetzt diagnostizieren
en.DiagnoseComment=One-off performance diagnosis
de.DiagnoseComment=Einmalige Leistungsdiagnose
en.WatcherName=Start perf-watcher monitor
de.WatcherName=perf-watcher optional starten
en.WatcherComment=Optional background monitoring
de.WatcherComment=Optionale Hintergrundueberwachung

[Tasks]
; offered on the first install only: an update keeps what the user chose since (the tray switch may have removed the
; shortcut, or it may carry options), so it neither makes the shortcut again nor overwrites it
Name: "autostart"; Description: "{cm:Autostart}"; Flags: unchecked; Check: IsFirstInstall

[InstallDelete]
; the single Start menu entry up to 1.1.3, replaced by the two below
Type: files; Name: "{userprograms}\perf-watcher.lnk"
; the bundled Python of an older setup (another version has other file names); the current one is installed right after
Type: files; Name: "{app}\python3*.dll"
Type: files; Name: "{app}\python3*.zip"
Type: files; Name: "{app}\python3*._pth"

[Files]
Source: "..\build\python\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs
Source: "..\perf_watcher.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\diagnose.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\tray.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\overlay.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\build\perf-watcher.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; The program runs on the bundled windowless Python as perf-watcher.exe (pythonw.exe with its own name, version strings
; and icon, made by build.ps1: Task Manager and Settings > Apps > Startup show a startup entry by those), script next to it (python314._pth puts that folder on sys.path, so
; "import tray" works). The Startup shortcut has the name and form tray.shortcut_path()/autostart_command() use, so the tray's
; "Start with Windows" switch sees it and makes the same one again.
Name: "{userprograms}\{cm:DiagnoseName}"; Filename: "{app}\perf-watcher.exe"; Parameters: """{app}\diagnose.py"""; WorkingDir: "{app}"; IconFilename: "{app}\perf-watcher.ico"; Comment: "{cm:DiagnoseComment}"
Name: "{userprograms}\{cm:WatcherName}"; Filename: "{app}\perf-watcher.exe"; Parameters: """{app}\perf_watcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\perf-watcher.ico"; Comment: "{cm:WatcherComment}"
Name: "{userstartup}\perf-watcher"; Filename: "{app}\perf-watcher.exe"; Parameters: """{app}\perf_watcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\perf-watcher.ico"; Comment: "perf-watcher"; Tasks: autostart

[Run]
; started hidden right away (it has no window; the tray icon appears)
Filename: "{app}\perf-watcher.exe"; Parameters: """{app}\perf_watcher.py"""; WorkingDir: "{app}"; Flags: nowait; Tasks: autostart
Filename: "{app}\perf-watcher.exe"; Parameters: "{code:RestartParameters}"; WorkingDir: "{app}"; Flags: nowait; Check: RestartAfterUpgrade

[UninstallDelete]
; the tray switch may have made the Startup shortcut itself; and Python's compiled files
Type: files; Name: "{userstartup}\perf-watcher.lnk"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: dirifempty; Name: "{app}"

[Code]
const
  EVENT_MODIFY_STATE = $0002;
  SYNCHRONIZE = $00100000;
  GENERIC_WRITE = $40000000;
  OPEN_EXISTING = 3;
  RUN_KEY = 'Software\Microsoft\Windows\CurrentVersion\Run';
  UNINSTALL_KEY = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{5E0C7A2B-9D41-4C8E-A3F6-2B7D1E9C4A50}_is1';

var
  FirstInstall: Boolean;
  WasRunning: Boolean;
  RunningOptions: String;

function RestartAfterUpgrade: Boolean;
begin
  Result := not FirstInstall and WasRunning;
end;

function RestartParameters(Param: String): String;
begin
  Result := '"' + ExpandConstant('{app}\perf_watcher.py') + '"';
  if RunningOptions <> '' then Result := Result + ' ' + RunningOptions;
end;

function GetCurrentProcessId: Cardinal;
  external 'GetCurrentProcessId@kernel32.dll stdcall';
function ProcessIdToSessionId(ProcessId: Cardinal; var SessionId: Cardinal): Boolean;
  external 'ProcessIdToSessionId@kernel32.dll stdcall';
function OpenEventW(Access: Cardinal; Inherit: Boolean; Name: String): THandle;
  external 'OpenEventW@kernel32.dll stdcall';
function OpenMutexW(Access: Cardinal; Inherit: Boolean; Name: String): THandle;
  external 'OpenMutexW@kernel32.dll stdcall';
function SetEvent(H: THandle): Boolean;
  external 'SetEvent@kernel32.dll stdcall';
function CloseHandle(H: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';
// returns INVALID_HANDLE_VALUE (-1) when the file is in use; declared with Integer so -1 compares as such
function CreateFileW(Name: String; Access, Share: Cardinal; Security: Integer; Disposition, Flags: Cardinal; Template: Integer): Integer;
  external 'CreateFileW@kernel32.dll stdcall';
function CloseFileHandle(H: Integer): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';

// an earlier version of this setup is installed (per user, so its uninstall entry is under HKCU)
function IsUpgrade: Boolean;
begin
  Result := RegKeyExists(HKCU, UNINSTALL_KEY);
end;

function IsRunning: Boolean;
var
  H: THandle;
begin
  H := OpenMutexW(SYNCHRONIZE, False, 'Local\perf-watcher-running');
  Result := H <> 0;
  if Result then CloseHandle(H);
end;

// Only consume the two known paths. Pass the original option text to the
// fixed script without reparsing its quoting or invoking a shell.
function RemoveCommandPath(var CommandLine: String; Path: String): Boolean;
var
  ArgLength: Integer;
begin
  CommandLine := Trim(CommandLine);
  if Copy(CommandLine, 1, 1) = '"' then Path := '"' + Path + '"';
  ArgLength := Length(Path);
  Result := CompareText(Copy(CommandLine, 1, ArgLength), Path) = 0;
  if Result and (Length(CommandLine) > ArgLength) then
    Result := (CommandLine[ArgLength + 1] = ' ') or (CommandLine[ArgLength + 1] = #9);
  if Result then Delete(CommandLine, 1, ArgLength);
end;

function ReadRunningOptions(var Options: String): Boolean;
var
  Locator, Services, Matches, Process: Variant;
  SessionId: Cardinal;
  ExePath, ScriptPath, ActualPath, CommandLine: String;
  I: Integer;
begin
  Result := False;
  if not ProcessIdToSessionId(GetCurrentProcessId, SessionId) then Exit;
  ExePath := ExpandConstant('{app}\perf-watcher.exe');
  ScriptPath := ExpandConstant('{app}\perf_watcher.py');
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Services := Locator.ConnectServer('.', 'root\CIMV2');
    Matches := Services.ExecQuery('SELECT ExecutablePath, CommandLine FROM Win32_Process ' +
      'WHERE Name = ''perf-watcher.exe'' AND SessionId = ' + IntToStr(SessionId));
    for I := 0 to Matches.Count - 1 do
    begin
      Process := Matches.ItemIndex(I);
      if VarIsNull(Process.ExecutablePath) or VarIsNull(Process.CommandLine) then Continue;
      ActualPath := Process.ExecutablePath;
      if CompareText(ActualPath, ExePath) <> 0 then Continue;
      CommandLine := Process.CommandLine;
      if not RemoveCommandPath(CommandLine, ExePath) then Continue;
      if not RemoveCommandPath(CommandLine, ScriptPath) then Continue;
      if Result then
      begin
        Result := False;
        Exit;
      end;
      Options := Trim(CommandLine);
      Result := True;
    end;
  except
    Log('Could not read the running watcher command line: ' + GetExceptionMessage);
    Result := False;
  end;
end;

// Wait beyond the 15 s deferred-summary lifetime. Abort the upgrade if still locked.
function WaitUntilFree(Exe: String): Boolean;
var
  F, I: Integer;
begin
  Result := True;
  if not FileExists(Exe) then Exit;
  for I := 1 to 100 do
  begin
    F := CreateFileW(Exe, GENERIC_WRITE, 0, 0, OPEN_EXISTING, 0, 0);
    if F <> -1 then
    begin
      CloseFileHandle(F);
      Exit;
    end;
    Sleep(200);
  end;
  Log(Exe + ' is still in use');
  Result := False;
end;

// Stop a running watcher (this setup's or one started by install.ps1) the way perf_watcher.py --stop does: set its stop
// event, close the handle at once (an open handle would keep the event set for the next start), wait until it is gone.
// A watcher that is just starting on a loaded PC holds its mutex for a while before it has the event or waits on it
// (and it clears the event at start), so ask again on every turn and give it up to 30 s.
// Then wait until our pythonw.exe is free: a deferred notice can run for 15 s.
// False if it is still running.
procedure SignalStop;
var
  H: THandle;
begin
  H := OpenEventW(EVENT_MODIFY_STATE, False, 'Local\perf-watcher-stop');
  if H <> 0 then
  begin
    SetEvent(H);
    CloseHandle(H);
  end;
end;

function StopRunning: Boolean;
var
  I: Integer;
begin
  for I := 1 to 150 do
  begin
    if not IsRunning then Break;
    SignalStop;
    Sleep(200);
  end;
  Result := not IsRunning;
  if not Result then
  begin
    Log('perf-watcher is still running after the stop signal');
    Exit;
  end;
  Result := WaitUntilFree(ExpandConstant('{app}\perf-watcher.exe'));
  if Result then Result := WaitUntilFree(ExpandConstant('{app}\pythonw.exe'));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  WasRunning := IsRunning;
  if RestartAfterUpgrade and not ReadRunningOptions(RunningOptions) then
  begin
    if IsRunning then
    begin
      Result := 'Setup could not read the running perf-watcher options. Quit perf-watcher and run setup again.';
      Exit;
    end;
    WasRunning := False;
  end;
  // its files (perf-watcher.exe, pythonw.exe, the scripts) are replaced; a copy that keeps running would keep the old version alive
  if StopRunning then Result := ''
  else Result := 'perf-watcher is still running and did not stop. End perf-watcher in Task Manager and run the setup again.';
end;

function InitializeSetup: Boolean;
begin
  FirstInstall := not IsUpgrade;  // read before this setup writes its own uninstall entry
  Result := True;
end;

function IsFirstInstall: Boolean;
begin
  Result := FirstInstall;
end;

// first install with autostart unticked: a Startup shortcut of an install.ps1 copy would start that old copy at the
// next sign-in (and the tray would show "Start with Windows" as on)
procedure RemoveOldShortcut;
begin
  if FirstInstall and not WizardIsTaskSelected('autostart') then
    if DeleteFile(ExpandConstant('{userstartup}\perf-watcher.lnk')) then Log('removed the Startup shortcut of an older copy');
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    // older versions (install.ps1 before 1.1) started from the Run key: never keep both, it would start twice
    if RegDeleteValue(HKCU, RUN_KEY, 'perf-watcher') then Log('removed the old Run value');
    RemoveOldShortcut;
  end;
end;

function InitializeUninstall: Boolean;
begin
  Result := StopRunning;
  if not Result then
    SuppressibleMsgBox('perf-watcher is still running and did not stop. End perf-watcher in Task Manager and try again.',
      mbError, MB_OK, IDOK);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    RegDeleteValue(HKCU, RUN_KEY, 'perf-watcher');
end;
