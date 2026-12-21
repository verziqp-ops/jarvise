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
    if ($p.IsEnabled -and -not $p.IsOffscreen -and -not $p.IsPassword -and $type -match '^ControlType\.(Button|MenuItem|TabItem|Hyperlink|CheckBox|RadioButton|ComboBox|ListItem|TreeItem|Edit)$') {
      $r=$p.BoundingRectangle
      $name=[string]$p.Name
      if ($name.Length -gt 0 -and -not $r.IsEmpty -and $r.Width -gt 1 -and $r.Height -gt 1) {
        if ($type -ne 'ControlType.Edit' -or $name -match '^(?i:search|пошук|поиск|type here to search|введіть тут для пошуку|введите здесь текст для поиска)(?:\s|$)') {
          $items.Add(@{name=$name.Substring(0,[Math]::Min(96,$name.Length));type=$type;rect=@($r.Left,$r.Top,$r.Right,$r.Bottom)})
        }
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
            if typ=='ControlType.Edit' and normalize_label(name) not in SEARCH_NAMES and not explorer_search_name(name):continue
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
            if tuple(desktop.size)!=tuple(size):return []
            # Whole-screen scope includes visible taskbar controls, even
            # when Jarvis itself has the text composer in the foreground.
            g=desktop.win
            fg=g.GetForegroundWindow()
            roots=[]
            try:
                taskbar=g.FindWindow('Shell_TrayWnd',None)
                if taskbar:roots.append(taskbar)
            except Exception:pass
            # Active Start/Search results must not be crowded out by the
            # taskbar's many buttons and the bounded model hint.
            if fg and fg not in roots:roots.insert(0,fg)
            result=[]
            for hwnd in roots:
                if cancel.is_set():return []
                try:
                    pid=desktop.pid(hwnd)
                    if pid==os.getpid() or not g.IsWindowVisible(hwnd):continue
                    rows=inspect_window(hwnd,pid,(0,0),size,cancel,timeout=2.5)
                    if not g.IsWindow(hwnd) or desktop.pid(hwnd)!=pid:continue
                    if hwnd==fg and g.GetForegroundWindow()!=hwnd:continue
                    # Ignore elements covered by another window, including
                    # Jarvis itself; never expand beyond visible primary screen.
                    root=g.GetAncestor(hwnd,2)
                    for r in rows:
                        hit=g.WindowFromPoint(tuple(r['point']))
                        if desktop.pid(hit)==pid and g.GetAncestor(hit,2)==root:result.append(r)
                except Exception:continue
            return result[:40]
        except Exception:return []
    return read

def context_hint(rows,size):
    w,h=size
    from grounding import to_grid
    items=[]
    for row in sorted(rows,key=lambda r:r.get('type')!='ControlType.Edit')[:18]:
        item=dict(name=row['name'],type=row['type'],point=to_grid(row['point'],(w,h)))
        if len(json.dumps(items+[item],ensure_ascii=False,separators=(',',':')))>1800:break
        items.append(item)
    return json.dumps(items,ensure_ascii=False,separators=(',',':'))


# Only browser chrome address/search fields, not arbitrary web-page forms.
ADDRESS_NAMES={'address and search bar','search or enter address','search or enter web address',
    'search google or type a url','address bar','адресний рядок і рядок пошуку',
    'адресний рядок','адресная строка и строка поиска','адресная строка',
    'введіть адресу або пошуковий запит','введите адрес или поисковый запрос'}
FOCUSED_ADDRESS=r'''
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$e=[System.Windows.Automation.AutomationElement]::FocusedElement
$p=$e.Current
if ($p.ProcessId -ne PIDNUM -or -not $p.HasKeyboardFocus -or -not $p.IsEnabled -or $p.IsOffscreen -or $p.IsPassword -or $p.ControlType.ProgrammaticName -ne 'ControlType.Edit') {exit 1}
# The focused edit must be in the supplied window; reject a renderer/page
# control as well as an unrelated window. Only chrome-named address fields.
$walker=[System.Windows.Automation.TreeWalker]::RawViewWalker
$node=$e
$found=$false
for ($i=0;$i -lt 24 -and $null -ne $node;$i++) {
  $np=$node.Current
  if ($np.ControlType.ProgrammaticName -eq 'ControlType.Document') {exit 1}
  if ($np.NativeWindowHandle -eq HANDLE) {$found=$true;break}
  $node=$walker.GetParent($node)
}
if (-not $found) {exit 1}
$v=$null
if ($e.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern,[ref]$v) -and $v.Current.IsReadOnly) {exit 1}
$r=$p.BoundingRectangle
ConvertTo-Json -InputObject @{name=$p.Name;id=@($e.GetRuntimeId());rect=@($r.Left,$r.Top,$r.Right,$r.Bottom)} -Compress
'''

SEARCH_NAMES={'search','search box','search text box','type here to search','search apps settings and documents','search apps files and settings','search for apps settings and documents','search for apps files and settings','пошук','поле пошуку','введіть тут для пошуку','пошук програм налаштувань та документів','пошук програм налаштувань і документів','пошук програм параметрів та документів','пошук програм параметрів і документів','поиск приложений настроек и документов','search for apps settings and files','пошук програм файлів і параметрів','поиск','поле поиска','введите здесь текст для поиска','поиск приложений параметров и документов'}

# Captions may include the folder name; only the verified Explorer process
# can use this focus role. A caption alone does not authorize input.
EXPLORER_SEARCH_NAMES=frozenset(('search','search box','search text box','пошук','поле пошуку','поиск','поле поиска'))
EXPLORER_PREFIXES=('search in ','search this ','пошук у ','пошук в ','пошук на ','поиск в ','поиск на ')

def explorer_search_name(name):
    n=normalize_label(name)
    return n in EXPLORER_SEARCH_NAMES or any(n.startswith(prefix) and len(n)>len(prefix) for prefix in EXPLORER_PREFIXES)

def address_info(raw,size,names=ADDRESS_NAMES):
    try:
        if not isinstance(raw,dict) or not isinstance(raw.get('name'),str):return None
        if names is EXPLORER_SEARCH_NAMES:
            if not explorer_search_name(raw['name']):return None
        elif normalize_label(raw['name']) not in names:return None
        identity=raw['id']
        if not isinstance(identity,list) or not 1<=len(identity)<=32 or not all(type(i) is int for i in identity):return None
        rows=sanitize([dict(name=raw['name'],type='Edit',rect=raw['rect'])],(0,0),size)
        if not rows:return None
        return tuple(identity),rows[0]['point']
    except (KeyError,TypeError,ValueError):return None

def focused_address(hwnd,pid,size,names=ADDRESS_NAMES):
    if os.name!='nt':return None
    import base64
    script=FOCUSED_ADDRESS.replace('HANDLE',str(int(hwnd))).replace('PIDNUM',str(int(pid)))
    encoded=base64.b64encode(script.encode('utf-16-le')).decode('ascii')
    exe=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    try:
        result=subprocess.run([str(exe),'-NoLogo','-NoProfile','-NonInteractive','-EncodedCommand',encoded],
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=3,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode or len(result.stdout)>4096:return None
        return address_info(json.loads(result.stdout.decode('utf-8-sig')),size,names)
    except (OSError,ValueError,subprocess.SubprocessError):return None


# Separate approved mutation path for modern navigation/search fields. This
# reuses the focused-element identity checks, never evaluates user text.
def navigation_value(target,point,size,text,cancel,verify_only=False):
    import base64
    from control import valid_address_text,valid_search_text,valid_file_query
    from context_memory import SENSITIVE
    if os.name!='nt' or cancel.is_set() or not isinstance(target,tuple) or len(target)!=5:return False
    role,hwnd,pid,tid,identity=target
    validators={'browser':valid_address_text,'search':valid_search_text,'explorer_search':valid_file_query}
    if role not in validators or not validators[role](text) or SENSITIVE.search(text):return False
    if not isinstance(identity,tuple) or not 1<=len(identity)<=32 or any(type(i) is not int for i in identity):return False
    if any(type(i) is not int or i<=0 for i in (hwnd,pid,tid)):return False
    import win32gui,win32api,win32process
    if win32gui.GetForegroundWindow()!=hwnd or win32process.GetWindowThreadProcessId(hwnd)!=(tid,pid):return False
    if win32api.GetAsyncKeyState(27)&0x8000:return False
    # Fixed script, numeric identifiers and base64 data only. The exact
    # runtime identity and screen center are rechecked inside the worker.
    script=FOCUSED_ADDRESS.split('$r=$p.BoundingRectangle')[0].replace('HANDLE',str(hwnd)).replace('PIDNUM',str(pid))
    data=base64.b64encode(text.encode('utf-8')).decode('ascii')
    ids=','.join(str(i) for i in identity)
    x,y=point
    if not all(type(i) is int and 0<=i<n for i,n in zip(point,size)) or len(point)!=2:return False
    script+=r'''
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class JarvisNavCheck {
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] public static extern short GetAsyncKeyState(int k);
}
"@
if ([JarvisNavCheck]::GetForegroundWindow().ToInt64() -ne WINDOWID -or ([JarvisNavCheck]::GetAsyncKeyState(27) -band 0x8000)) {exit 1}
if ((@($e.GetRuntimeId()) -join ',') -ne 'RUNTIMEIDS') {exit 1}
$r=$e.Current.BoundingRectangle
if ($r.IsEmpty -or [Math]::Abs(($r.Left+$r.Right)/2-CENTERX) -gt 1 -or [Math]::Abs(($r.Top+$r.Bottom)/2-CENTERY) -gt 1) {exit 1}
if ($null -eq $v -or $v.Current.IsReadOnly -or -not $e.Current.HasKeyboardFocus -or $e.Current.IsPassword) {exit 1}
$value=[System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('VALUEDATA'))
if ([JarvisNavCheck]::GetForegroundWindow().ToInt64() -ne WINDOWID -or ([JarvisNavCheck]::GetAsyncKeyState(27) -band 0x8000)) {exit 1}
if (WRITEVALUE) {$v.SetValue($value)}
if ($v.Current.Value -cne $value) {exit 1}
[Console]::Write('verified')
'''
    for key,value in {'WINDOWID':str(hwnd),'RUNTIMEIDS':ids,'CENTERX':str(x),'CENTERY':str(y),'VALUEDATA':data,'WRITEVALUE':'$false' if verify_only else '$true'}.items():
        script=script.replace(key,value)
    encoded=base64.b64encode(script.encode('utf-16-le')).decode('ascii')
    exe=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    if cancel.is_set():return False
    try:
        result=subprocess.run([str(exe),'-NoLogo','-NoProfile','-NonInteractive','-EncodedCommand',encoded],
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=6,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return not cancel.is_set() and result.returncode==0 and result.stdout.strip()==b'verified'
    except (OSError,ValueError,subprocess.SubprocessError):return False


# Only the actual Windows taskbar's Start/Search buttons. Read and invoke use
# the same narrow predicate; model labels are not evidence or permissions.
SHELL_BUTTON_SCRIPT=r'''
$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,WindowsBase
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class JarvisShellCheck {
 [DllImport("user32.dll")] public static extern short GetAsyncKeyState(int k);
}
"@
$root=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]::new(HANDLE))
if ($null -eq $root -or $root.Current.ProcessId -ne PIDNUM) {exit 1}
$pos=[System.Windows.Point]::new(CENTERX,CENTERY)
$el=[System.Windows.Automation.AutomationElement]::FromPoint($pos)
$walker=[System.Windows.Automation.TreeWalker]::RawViewWalker
$button=$null
$role=''
$inside=$false
for ($i=0; $i -lt 18 -and $null -ne $el; $i++) {
    $p=$el.Current
    if ($p.ProcessId -ne PIDNUM) {exit 1}
    if ([System.Windows.Automation.Automation]::Compare($el,$root)) {$inside=$true;break}
    if ($null -eq $button -and $p.IsEnabled -and -not $p.IsOffscreen -and -not $p.IsPassword -and $p.ControlType -eq [System.Windows.Automation.ControlType]::Button -and $p.BoundingRectangle.Contains($pos)) {
        $name=([string]$p.Name).Trim().ToLowerInvariant()
        $id=([string]$p.AutomationId).ToLowerInvariant()
        if ($id -eq 'startbutton' -or $name -in @('start','start button','пуск','кнопка пуск','початок','кнопка початок','старт')) {$role='start';$button=$el}
        elseif ($id -eq 'searchbutton' -or $name -in @('search','search button','пошук','кнопка пошуку','поиск','кнопка поиска')) {$role='search';$button=$el}
    }
    $el=$walker.GetParent($el)
}
if (-not $inside -or $null -eq $button) {exit 1}
$pattern=$null
if (-not $button.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$pattern)) {exit 1}
if ([JarvisShellCheck]::GetAsyncKeyState(27) -band 0x8000) {exit 1}
if ('EXPECTEDROLE' -ne '') {
    if ($role -ne 'EXPECTEDROLE') {exit 1}
    $pattern.Invoke()
}
[Console]::Write($role)
'''

def shell_button(hwnd,pid,point,cancel,expected=''):
    if os.name!='nt' or cancel.is_set() or expected not in ('','start','search'):return None
    if any(type(v) is not int or v<=0 for v in (hwnd,pid)):return None
    if len(point)!=2 or any(type(v) is not int or not 0<=v<=32767 for v in point):return None
    import base64
    script=SHELL_BUTTON_SCRIPT
    for k,v in {'HANDLE':hwnd,'PIDNUM':pid,'CENTERX':point[0],'CENTERY':point[1],'EXPECTEDROLE':expected}.items():script=script.replace(k,str(v))
    encoded=base64.b64encode(script.encode('utf-16-le')).decode('ascii')
    exe=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    try:
        result=subprocess.run([str(exe),'-NoLogo','-NoProfile','-NonInteractive','-EncodedCommand',encoded],
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        role=result.stdout.decode('ascii').strip()
        if not cancel.is_set() and result.returncode==0 and role in ('start','search'):return role
    except (OSError,ValueError,subprocess.SubprocessError):pass
    return None
