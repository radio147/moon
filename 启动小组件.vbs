Set fso = CreateObject("Scripting.FileSystemObject")
Set WshShell = CreateObject("WScript.Shell")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
widgetScript = fso.BuildPath(baseDir, "widget.py")
WshShell.CurrentDirectory = baseDir
WshShell.Run "pythonw """ & widgetScript & """", 0, False
