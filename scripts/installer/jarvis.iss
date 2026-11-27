; Inno Setup-script til Jarvis-Setup.exe. Bygges af scripts\build_desktop.bat (ISCC /DSrc=... /DOut=...).
; Installerer kun for den aktuelle bruger (ingen administrator), i %LOCALAPPDATA%\Programs\Jarvis.
; Afinstallation fjerner kun programvinduet, aldrig Jarvis' data, hukommelse eller nøgler.
#ifndef Src
  #define Src "..\..\dist\Jarvis"
#endif
#ifndef Out
  #define Out "..\..\dist"
#endif
#ifndef AppVer
  #define AppVer "1.0.0"
#endif

[Setup]
AppId={{6F1B6C2E-3A57-4C7E-9D7A-4A4152564953}
AppName=Jarvis
AppVersion={#AppVer}
AppPublisher=Mads
DefaultDirName={localappdata}\Programs\Jarvis
DefaultGroupName=Jarvis
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#Out}
OutputBaseFilename=Jarvis-Setup
SetupIconFile={#Src}\jarvis.ico
UninstallDisplayIcon={app}\Jarvis.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
ShowLanguageDialog=no

[Languages]
Name: "danish"; MessagesFile: "compiler:Languages\Danish.isl"

[Tasks]
Name: "desktopicon"; Description: "Genvej på skrivebordet"; GroupDescription: "Genveje:"
Name: "autostart"; Description: "Start Jarvis i baggrunden, når jeg logger ind (så telefonen altid virker)"; GroupDescription: "Opstart:"

[Files]
Source: "{#Src}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Jarvis"; Filename: "{app}\Jarvis.exe"; IconFilename: "{app}\jarvis.ico"; AppUserModelID: "Mads.Jarvis.Desktop"
Name: "{userdesktop}\Jarvis"; Filename: "{app}\Jarvis.exe"; IconFilename: "{app}\jarvis.ico"; AppUserModelID: "Mads.Jarvis.Desktop"; Tasks: desktopicon
Name: "{userstartup}\Jarvis"; Filename: "{app}\Jarvis.exe"; Parameters: "--hidden"; IconFilename: "{app}\jarvis.ico"; Tasks: autostart

[Run]
Filename: "{app}\Jarvis.exe"; Description: "Start Jarvis nu"; Flags: nowait postinstall skipifsilent
