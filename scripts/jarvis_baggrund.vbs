' Starter Jarvis usynligt i baggrunden (intet sort vindue, ingen browser).
' Bruges af autostart, saa Jarvis kan naas fra telefonen, saa snart PC'en er taendt.
' Log: %LOCALAPPDATA%\Jarvis\baggrund.log
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
jarvisDir = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
local = sh.ExpandEnvironmentStrings("%LOCALAPPDATA%") & "\Jarvis"
py = local & "\venv\Scripts\python.exe"
If Not fso.FileExists(py) Then
  ' foerste gang: brug den normale installation (synligt vindue, saa man kan se fejl)
  sh.Run "cmd /c cd /d """ & jarvisDir & """ && start_jarvis.bat --no-browser", 1, False
  WScript.Quit
End If
sh.CurrentDirectory = jarvisDir
sh.Run "cmd /c cd /d """ & jarvisDir & """ && """ & py & """ -m jarvis --no-browser > """ & local & "\baggrund.log"" 2>&1", 0, False
