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

[Tasks]
Name: "autostart"; Description: "{cm:Autostart}"

[Files]
Source: "..\build\python\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs
Source: "..\perf_watcher.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\tray.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\overlay.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\build\perf-watcher.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; The program runs on the bundled windowless Python, script next to it (python314._pth puts that folder on sys.path, so
; "import tray" works). The Startup shortcut has the name and form tray.shortcut_path()/autostart_command() use, so the tray's
; "Start with Windows" switch sees it and makes the same one again.
Name: "{userprograms}\perf-watcher"; Filename: "{app}\pythonw.exe"; Parameters: """{app}\perf_watcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\perf-watcher.ico"; Comment: "perf-watcher"
Name: "{userstartup}\perf-watcher"; Filename: "{app}\pythonw.exe"; Parameters: """{app}\perf_watcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\perf-watcher.ico"; Comment: "perf-watcher"; Tasks: autostart

[Run]
; started hidden right away (it has no window; the tray icon appears)
Filename: "{app}\pythonw.exe"; Parameters: """{app}\perf_watcher.py"""; WorkingDir: "{app}"; Flags: nowait

[UninstallDelete]
; the tray switch may have made the Startup shortcut itself; and Python's compiled files
Type: files; Name: "{userstartup}\perf-watcher.lnk"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: dirifempty; Name: "{app}"

[Code]
const
  EVENT_MODIFY_STATE = $0002;
  SYNCHRONIZE = $00100000;
  RUN_KEY = 'Software\Microsoft\Windows\CurrentVersion\Run';

function OpenEventW(Access: Cardinal; Inherit: Boolean; Name: String): THandle;
  external 'OpenEventW@kernel32.dll stdcall';
function OpenMutexW(Access: Cardinal; Inherit: Boolean; Name: String): THandle;
  external 'OpenMutexW@kernel32.dll stdcall';
function SetEvent(H: THandle): Boolean;
  external 'SetEvent@kernel32.dll stdcall';
function CloseHandle(H: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';

function IsRunning: Boolean;
var
  H: THandle;
begin
  H := OpenMutexW(SYNCHRONIZE, False, 'Local\perf-watcher-running');
  Result := H <> 0;
  if Result then CloseHandle(H);
end;

// Stop a running watcher (this setup's or one started by install.ps1) the way perf_watcher.py --stop does: set its stop
// event, close the handle at once (an open handle would keep the event set for the next start), wait until it is gone.
procedure StopRunning;
var
  H: THandle;
  I: Integer;
begin
  H := OpenEventW(EVENT_MODIFY_STATE, False, 'Local\perf-watcher-stop');
  if H = 0 then Exit;
  SetEvent(H);
  CloseHandle(H);
  for I := 1 to 50 do
  begin
    if not IsRunning then Break;
    Sleep(200);
  end;
  if IsRunning then Log('perf-watcher is still running after the stop signal')
  else Log('stopped the running perf-watcher');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopRunning;  // its files (pythonw.exe, the scripts) are replaced
  Result := '';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  // older versions (install.ps1 before 1.1) started from the Run key: never keep both, it would start twice
  if CurStep = ssPostInstall then
    if RegDeleteValue(HKCU, RUN_KEY, 'perf-watcher') then Log('removed the old Run value');
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    StopRunning;
    RegDeleteValue(HKCU, RUN_KEY, 'perf-watcher');
  end;
end;
