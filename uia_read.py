"""Bounded read-only UI Automation, via Windows' built-in .NET assemblies.

Only a verified selected/foreground window is inspected. Never reads Value,
text documents, password fields, or executes UI Automation actions.
"""
import json
import os
import re
import subprocess
import time
from pathlib import Path

SCRIPT=r'''
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$root=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]::new(HANDLE))
if ($null -eq $root -or $root.Current.ProcessId -ne PIDNUM) {throw 'wrong window'}
$walker=[System.Windows.Automation.TreeWalker]::ControlViewWalker
$q=[System.Collections.Generic.Queue[object]]::new()
$q.Enqueue(@{el=$root; depth=0})
$items=[System.Collections.Generic.List[object]]::new()
$count=0
while ($q.Count -gt 0 -and $count -lt 220 -and $items.Count -lt 40) {
  $entry=$q.Dequeue()
  $el=$entry.el
  $count++
  try {
    $p=$el.Current
    if ($p.ProcessId -ne PIDNUM) {continue}
    $type=$p.ControlType.ProgrammaticName
    if ($p.IsEnabled -and -not $p.IsOffscreen -and -not $p.IsPassword -and $type -match '^ControlType\.(Button|MenuItem|TabItem|Hyperlink|CheckBox|RadioButton|ComboBox|ListItem|TreeItem)$') {
      $r=$p.BoundingRectangle
      $name=[string]$p.Name
      if ($name.Length -gt 0 -and -not $r.IsEmpty -and $r.Width -gt 1 -and $r.Height -gt 1) {
        $items.Add(@{name=$name.Substring(0,[Math]::Min(96,$name.Length));type=$type;rect=@($r.Left,$r.Top,$r.Right,$r.Bottom)})
      }
    }
    if ($entry.depth -lt 7) {
      $child=$walker.GetFirstChild($el)
      $n=0
      while ($null -ne $child -and $n -lt 80 -and $q.Count -lt 220) {
        $q.Enqueue(@{el=$child;depth=($entry.depth+1)})
        $child=$walker.GetNextSibling($child)
        $n++
      }
    }
  } catch {}
}
ConvertTo-Json -InputObject @($items.ToArray()) -Compress -Depth 4
'''

def normalize_label(text):
    return ' '.join(re.findall(r'[\w]+',str(text).casefold()))

def requested_label(text):
    s=re.sub(r'^(?:натисни|нажми|клікни|кликни|click|покажи де|покажи где|знайди на екрані|найди на экране|point to|наведи на)\s+','',text.strip(),flags=re.I)
    s=re.sub(r'^(?:(?:на|кнопку|кнопка|button|меню|вкладку)\s+)+','',s,flags=re.I)
    return normalize_label(s)

LABEL_GROUPS=[('зберегти','сохранить','save'),('скасувати','отмена','cancel'),('налаштування','настройки','settings'),('пошук','поиск','search'),('відкрити','открыть','open'),('далі','далее','next'),('назад','back'),('старт','start','почати')]
def names_for(text):
    name=requested_label(text)
    if not name:return set()
    return next((set(group) for group in LABEL_GROUPS if name in group),{name})

def match_point(controls,text):
    names=names_for(text)
    matched=[tuple(c['point']) for c in controls if normalize_label(c['name']) in names]
    # Duplicate labels are ambiguous, even if one happens to be first.
    return matched[0] if len(matched)==1 else None

def inspect_window(hwnd,pid,origin,size,cancel,timeout=3.0):
    if os.name!='nt' or cancel.is_set() or not hwnd or not pid:return []
    import base64
    script=SCRIPT.replace('HANDLE',str(int(hwnd))).replace('PIDNUM',str(int(pid)))
    encoded=base64.b64encode(script.encode('utf-16-le')).decode('ascii')
    exe=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    p=None
    try:
        p=subprocess.Popen([str(exe),'-NoLogo','-NoProfile','-NonInteractive','-EncodedCommand',encoded],
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        deadline=time.monotonic()+timeout
        while not cancel.is_set() and time.monotonic()<deadline:
            try:out,_=p.communicate(timeout=.1);break
            except subprocess.TimeoutExpired:continue
        else:return []
        if p.returncode or len(out)>30000:return []
        raw=json.loads(out.decode('utf-8-sig'))
        return sanitize(raw,origin,size)
    except (OSError,ValueError,TypeError):return []
    finally:
        if p is not None and p.poll() is None:
            p.kill()
            p.wait(timeout=2)

def sanitize(raw,origin,size):
    if not isinstance(raw,list):return []
    result=[]
    ox,oy=origin;w,h=size
    for item in raw[:40]:
        try:
            name=item['name'];typ=item['type']
            l,t,r,b=map(float,item['rect'])
            if not isinstance(name,str) or not isinstance(typ,str) or not name.strip() or not (l<r and t<b):continue
            # Entire target must be inside the captured client/screen.
            if not (ox<=l<r<=ox+w and oy<=t<b<=oy+h):continue
            point=(int((l+r)/2-ox),int((t+b)/2-oy))
            result.append(dict(name=name[:96],type=typ[:48],point=point))
        except (KeyError,TypeError,ValueError,OverflowError):continue
    return result

def scoped_reader(bound,desktop):
    """Returns callback for current bound client or current foreground screen window."""
    def read(size,cancel):
        try:
            if bound is not None and hasattr(bound,'hwnd'):
                bound.check()
                hwnd,pid=bound.hwnd,bound.pid
                origin=bound.g.ClientToScreen(hwnd,(0,0))
                if tuple(bound.size())!=tuple(size):return []
                rows=inspect_window(hwnd,pid,origin,size,cancel)
                bound.check()
                if origin!=bound.g.ClientToScreen(hwnd,(0,0)) or tuple(bound.size())!=tuple(size):return []
                return rows
            if desktop is None:return []
            hwnd=desktop.win.GetForegroundWindow()
            pid=desktop.pid(hwnd)
            if pid==os.getpid() or tuple(desktop.size)!=tuple(size):return []
            rows=inspect_window(hwnd,pid,(0,0),size,cancel)
            if desktop.win.GetForegroundWindow()!=hwnd or desktop.pid(hwnd)!=pid:return []
            # Do not trust geometry from covered windows.
            return [r for r in rows if desktop.pid(desktop.win.WindowFromPoint(tuple(r['point'])))==pid]
        except Exception:return []
    return read

def context_hint(rows,size):
    w,h=size
    return json.dumps([dict(name=r['name'],type=r['type'],point=[round(1000*r['point'][0]/max(1,w-1)),round(1000*r['point'][1]/max(1,h-1))]) for r in rows[:18]],ensure_ascii=False,separators=(',',':'))[:1800]
