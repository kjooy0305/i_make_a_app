#define AppTitle "나만의 단어장"

[Setup]
AppId=Kjooy0305.PersonalWordbook
AppName={#AppTitle}
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\PersonalWordbook
DefaultGroupName={#AppTitle}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=Wordbook-Windows-Setup-v{#AppVersion}
WizardStyle=modern
UninstallDisplayIcon={app}\personal_wordbook.exe

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Files]
Source: "{#AppSource}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppTitle}"; Filename: "{app}\personal_wordbook.exe"

[Run]
Filename: "{app}\personal_wordbook.exe"; Description: "{#AppTitle} 열기"; Flags: nowait postinstall skipifsilent
