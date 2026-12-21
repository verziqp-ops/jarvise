"""Exchange user-requested notes with one visible Windows Notepad."""
from pathlib import Path
import os
import subprocess
import tempfile
from context_memory import SENSITIVE

def save_notes(home,text):
    if not text.strip():raise ValueError('Немає ідей для Блокнота.')
    folder=home/'Exports'
    folder.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8-sig',prefix='Ideas-',suffix='.txt',dir=folder,delete=False) as out:
        out.write(text)
    subprocess.Popen([str(Path(os.environ['SystemRoot'])/'System32'/'notepad.exe'),out.name])
    return out.name

def checked(value):
    value=value.strip()
    if not value or len(value)>6000 or SENSITIVE.search(value):
        raise ValueError('Перевір текст Блокнота й обсяг до 6000 символів.')
    return value

def read_notes():
    import ctypes
    import win32gui
    import win32process
    import win32api
    handles=[]
    def collect(hwnd,_):
        if win32gui.IsWindowVisible(hwnd) and win32gui.GetClassName(hwnd)=='Notepad':
            handles.append(hwnd)
        return True
    win32gui.EnumWindows(collect,None)
    if len(handles)==1:
        parent=handles[0]
        _,pid=win32process.GetWindowThreadProcessId(parent)
        process=win32api.OpenProcess(0x0410,False,pid)
        try:exe=Path(win32process.GetModuleFileNameEx(process,0)).name.casefold()
        finally:process.Close()
        edit=win32gui.FindWindowEx(parent,0,'Edit',None)
        if exe=='notepad.exe' and edit and win32gui.IsWindowVisible(edit):
            read=ctypes.windll.user32.SendMessageTimeoutW
            from ctypes import wintypes
            read.argtypes=[wintypes.HWND,wintypes.UINT,ctypes.c_size_t,ctypes.c_ssize_t,wintypes.UINT,wintypes.UINT,ctypes.POINTER(ctypes.c_size_t)]
            read.restype=ctypes.c_ssize_t
            buf=ctypes.create_unicode_buffer(6002)
            copied=ctypes.c_size_t()
            if read(edit,0x000D,len(buf),ctypes.addressof(buf),2,500,ctypes.byref(copied)):
                return checked(buf.value)
    script=r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$items=@(Get-Process -Name notepad | Where-Object { $_.MainWindowHandle -ne 0 })
if($items.Count -ne 1){throw 'Select one Notepad window'}
$root=[System.Windows.Automation.AutomationElement]::FromHandle($items[0].MainWindowHandle)
$all=$root.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition)
$docs=@(foreach($e in $all){
 if($e.Current.IsOffscreen -or $e.Current.IsPassword){continue}
 if($e.Current.ControlType.ProgrammaticName -notin @('ControlType.Edit','ControlType.Document')){continue}
 $pat=$null
 if($e.TryGetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern,[ref]$pat)){ $pat.DocumentRange.GetText(6001) }
})
if($docs.Count -ne 1){throw 'Select one visible document'}
[Console]::Write($docs[0])
"""
    exe=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    r=subprocess.run([str(exe),'-NoProfile','-NonInteractive','-Command',script],
                     capture_output=True,timeout=8,creationflags=subprocess.CREATE_NO_WINDOW)
    if r.returncode:raise ValueError('Відкрий одне вікно Блокнота з потрібним документом.')
    return checked(r.stdout.decode('utf8'))
