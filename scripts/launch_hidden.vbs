' Starts the app with no console window. Called by start.cmd.
Dim folder
folder = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
CreateObject("WScript.Shell").Run """" & folder & "\run.cmd"" hidden", 0, False
