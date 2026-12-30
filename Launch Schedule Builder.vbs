Set shell = CreateObject("WScript.Shell")
Set fileSystem = CreateObject("Scripting.FileSystemObject")
shell.CurrentDirectory = fileSystem.GetParentFolderName(WScript.ScriptFullName)
shell.Run "pyw -3.12 launch_schedule_builder.py", 0, False
