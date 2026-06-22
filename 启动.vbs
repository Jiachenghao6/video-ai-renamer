' 静默启动视频素材 AI 重命名工具（无控制台黑窗）。双击即可运行。
Option Explicit
Dim sh, fso, scriptDir, pyw, target
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = scriptDir

pyw = scriptDir & "\.venv\Scripts\pythonw.exe"
If Not fso.FileExists(pyw) Then pyw = "pythonw.exe"   ' 回退到系统 pythonw

' 0 = 隐藏窗口（无控制台）, False = 不等待
sh.Run """" & pyw & """ -m app.main", 0, False
