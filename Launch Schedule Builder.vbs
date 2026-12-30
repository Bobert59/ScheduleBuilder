Set shell = CreateObject("WScript.Shell")
Set fileSystem = CreateObject("Scripting.FileSystemObject")
shell.CurrentDirectory = fileSystem.GetParentFolderName(WScript.ScriptFullName)
shell.Run "pyw -3.12 schedule_builder_startup.py", 0, False
