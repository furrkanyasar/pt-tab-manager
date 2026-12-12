Option Explicit

Dim WshShell, FSO, strDir, strPy, strMain, strCmd
Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")
strDir = FSO.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = strDir

Function FindRealExecutable(exeName)
    Dim paths, p, candidate
    FindRealExecutable = ""
    paths = Split(WshShell.ExpandEnvironmentStrings("%PATH%"), ";")
    For Each p In paths
        p = Trim(p)
        If Len(p) > 0 Then
            If Right(p, 1) = "\" Then p = Left(p, Len(p) - 1)
            If InStr(1, p & "\", "\WindowsApps\", vbTextCompare) = 0 Then
                candidate = p & "\" & exeName
                If FSO.FileExists(candidate) Then
                    FindRealExecutable = candidate
                    Exit Function
                End If
            End If
        End If
    Next
End Function

' 1. Prefer compiled standalone executable (.exe)
If FSO.FileExists(strDir & "\dist\PT-Tab-Manager.exe") Then
    WshShell.Run Chr(34) & strDir & "\dist\PT-Tab-Manager.exe" & Chr(34), 1, False
    WScript.Quit 0
ElseIf FSO.FileExists(strDir & "\PT-Tab-Manager.exe") Then
    WshShell.Run Chr(34) & strDir & "\PT-Tab-Manager.exe" & Chr(34), 1, False
    WScript.Quit 0
End If

' 2. Prefer project virtual environment (.venv / venv), then real system pyw/pythonw (skip WindowsApps stubs)
strPy = ""
If FSO.FileExists(strDir & "\.venv\Scripts\pythonw.exe") Then
    strPy = strDir & "\.venv\Scripts\pythonw.exe"
ElseIf FSO.FileExists(strDir & "\venv\Scripts\pythonw.exe") Then
    strPy = strDir & "\venv\Scripts\pythonw.exe"
Else
    strPy = FindRealExecutable("pyw.exe")
    If strPy = "" Then strPy = FindRealExecutable("pythonw.exe")
End If

If strPy = "" Then
    MsgBox "Python 3.10+ bulunamadı." & vbCrLf & _
           "Lütfen önce 'run.bat' dosyasını bir kez çalıştırarak ortamı ve gereksinimleri otomatik kurun." & vbCrLf & vbCrLf & _
           "Python 3.10+ was not found. Please run 'run.bat' once for automatic setup.", _
           vbCritical, "PT-Tabs"
    WScript.Quit 1
End If

strMain = strDir & "\main.py"
strCmd = Chr(34) & strPy & Chr(34) & " " & Chr(34) & strMain & Chr(34)

On Error Resume Next
WshShell.Run strCmd, 0, False
If Err.Number <> 0 Then
    MsgBox "PT-Tabs başlatılamadı." & vbCrLf & _
           "Lütfen 'run.bat' dosyasını bir kez çalıştırarak ortamı ve gereksinimleri otomatik kurmasını sağlayın." & vbCrLf & _
           "Hata / Error: " & Err.Description, vbCritical, "PT-Tabs"
End If
