' Starter Jarvis usynligt i baggrunden (intet sort vindue, ingen browser).
' Bruges af autostart, saa Jarvis kan naas fra telefonen, saa snart PC'en er taendt.
Set sh = CreateObject("WScript.Shell")
dir = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir & "\.."
sh.Run "cmd /c start_jarvis.bat --no-browser", 0, False
