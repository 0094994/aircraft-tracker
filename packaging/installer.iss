; Inno Setup script for the Windows installer.
; Build with:  powershell -ExecutionPolicy Bypass -File packaging\build-installer.ps1
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{3A8D8EBE-8028-41AC-9BF6-E1854F0D56D7}
AppName=Aircraft Tracker
AppVersion={#AppVersion}
AppPublisher=0094994
AppPublisherURL=https://github.com/0094994/aircraft-tracker
DefaultDirName={autopf}\Aircraft Tracker
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=AircraftTracker-Setup-{#AppVersion}
SetupIconFile=aircraft-tracker.ico
UninstallDisplayIcon={app}\AircraftTracker.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; If the app is running, Setup offers to close it first (same name as the app's single-instance lock).
AppMutex=Local\AircraftTrackerGui
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; Flags: unchecked

[Files]
Source: "..\dist\AircraftTracker\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Aircraft Tracker"; Filename: "{app}\AircraftTracker.exe"
Name: "{autodesktop}\Aircraft Tracker"; Filename: "{app}\AircraftTracker.exe"; Tasks: desktopicon

[Run]
; First launch opens the setup screen (location, radius, notifications, start with Windows).
Filename: "{app}\AircraftTracker.exe"; Description: "Launch Aircraft Tracker and set it up"; Flags: nowait postinstall skipifsilent

[Code]
const
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir, Msg: String;
begin
  if CurUninstallStep = usUninstall then
    // Remove "Start with Windows", which the app (not Setup) created.
    RegDeleteValue(HKEY_CURRENT_USER, RunKey, 'AircraftTracker');
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{userappdata}\Aircraft Tracker');
    if DirExists(DataDir) and (not UninstallSilent) then
    begin
      Msg := 'Also delete your settings and alert history?' + #13#10 + #13#10;
      Msg := Msg + DataDir + #13#10 + #13#10;
      Msg := Msg + 'This includes your saved home location.';
      if MsgBox(Msg, mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
    end;
  end;
end;
