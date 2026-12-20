"""User-reviewed local draft notebook. No automatic external posting."""
import json
import os
import tempfile
from context_memory import SENSITIVE

def draft_text(raw):
    try:
        data=json.loads(raw)
        if not isinstance(data,dict) or set(data)!={'action','text'} or data['action']!='draft':return None
        text=data['text']
        if not valid(text):return None
        return text.strip()
    except (TypeError,ValueError,KeyError):return None

def valid(text):
    return isinstance(text,str) and 1<=len(text.strip())<=3000 and all(c.isprintable() or c in '\n\t' for c in text)

def read(path):
    if not path or not path.exists():return []
    with path.open('rb') as f:raw=f.read(250001)
    if len(raw)>250000:raise ValueError('notebook too large')
    rows=json.loads(raw.decode('utf8'))
    if not isinstance(rows,list) or len(rows)>20 or not all(valid(t) for t in rows):raise ValueError('invalid notebook')
    return rows

def save(path,text):
    if not valid(text) or SENSITIVE.search(text):raise ValueError('invalid or sensitive draft')
    rows=read(path)
    if text in rows:return rows
    if len(rows)>=20:raise ValueError('notebook full')
    rows.append(text)
    if path:
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
                temp=f.name
                f.write(json.dumps(rows,ensure_ascii=False).encode('utf8'))
            os.replace(temp,path)
        finally:
            if temp and os.path.exists(temp):os.unlink(temp)
    return rows

def classic_editor(bound):
    from native_client import executable_path
    from pathlib import PureWindowsPath
    path=PureWindowsPath(executable_path(bound))
    root=PureWindowsPath(os.environ.get('SystemRoot',r'C:\Windows'))
    return path in (root/'notepad.exe',root/'System32'/'notepad.exe')

def editor_step(op,child,text,bound,cancelled):
    if op not in ('click','double','up','down','type','edit_key') or not classic_editor(bound):return False
    _,_,style=bound.edit_details(child)
    if not style&4:return False
    if cancelled.is_set():return False
    if op=='type':
        return valid(text) and len(text)<=400 and not SENSITIVE.search(text) and bound.focused_edit()[0]==child
    if op=='edit_key':
        return text in ('left','right','up','down','home','end') and bound.focused_edit()[0]==child
    return bound.child()==child

def search_button(target,point,label,desktop,cancelled):
    """Require the actual taskbar, Explorer process and a fresh UIA Search button.
    Search results, Start menus, web controls and arbitrary labels are excluded."""
    if point is None or not label:return False
    from pathlib import PureWindowsPath
    from background import Bound
    from native_client import executable_path
    from uia_read import inspect_window,normalize_label
    import win32process
    g=desktop.win
    hwnd,pid=target
    taskbar=g.FindWindow('Shell_TrayWnd',None)
    if not taskbar or g.GetAncestor(hwnd,2)!=taskbar or desktop.target(point)!=target:return False
    tid,actual_pid=win32process.GetWindowThreadProcessId(taskbar)
    if actual_pid!=pid:return False
    root=PureWindowsPath(os.environ.get('SystemRoot',r'C:\Windows'))
    if PureWindowsPath(executable_path(Bound((taskbar,pid,tid))))!=root/'explorer.exe':return False
    names={'search','search button','пошук','кнопка пошуку','поиск','кнопка поиска','start','start button','пуск','кнопка пуск'}
    name=normalize_label(label)
    if name not in names:return False
    rows=inspect_window(taskbar,pid,(0,0),desktop.size,cancelled,timeout=1.5)
    hits=[r for r in rows if r.get('type')=='ControlType.Button' and normalize_label(r['name'])==name]
    return (not cancelled.is_set() and len(hits)==1 and
            max(abs(a-b) for a,b in zip(hits[0]['point'],point))<=8 and desktop.target(point)==target)

def start_search_field(target,point,label,desktop,cancelled):
    """Only the named, visible search box of the real Windows shell."""
    from uia_read import SEARCH_NAMES,normalize_label,inspect_window
    from control import system_search_host
    from native_client import executable_path
    from background import Bound
    import win32process
    if point is None or normalize_label(label) not in SEARCH_NAMES:return False
    g=desktop.win
    child,pid=target
    root=g.GetAncestor(child,2)
    if root!=g.GetForegroundWindow() or desktop.target(point)!=target:return False
    tid,actual_pid=win32process.GetWindowThreadProcessId(root)
    if actual_pid!=pid:return False
    b=Bound((root,pid,tid))
    if not system_search_host(executable_path(b),os.environ.get('SystemRoot',r'C:\Windows')):return False
    rows=inspect_window(root,pid,(0,0),desktop.size,cancelled,timeout=1.5)
    matches=[r for r in rows if r.get('type')=='ControlType.Edit' and normalize_label(r['name'])==normalize_label(label)]
    return (not cancelled.is_set() and len(matches)==1 and
        max(abs(a-b) for a,b in zip(matches[0]['point'],point))<=8 and desktop.target(point)==target and g.GetForegroundWindow()==root)

def routine_step(op,kind,target,text,bound,desktop,cancelled,*,point=None,label=''):
    """Positive allowlist of input capabilities, not task scripts.
    External submissions, app launches, unverified controls, deletion,
    repeated input, file operations and system changes remain reviewed."""
    if kind!='task' or cancelled.is_set():return False
    try:
        from background import Bound
        if bound is None:
            if op=='type' and isinstance(target,tuple) and target[0]=='search':
                from control import valid_search_text
                return valid_search_text(text) and desktop.focused_edit()[0]==target
            if point is None:return False
            if op=='click' and (search_button(target,point,label,desktop,cancelled) or start_search_field(target,point,label,desktop,cancelled)):return True
            import win32process
            g=desktop.win
            if op=='type':
                if len(target)!=4 or type(target[0]) is not int or desktop.focused_edit()[0]!=target:return False
                h,pid,tid,child=target
                b=Bound((h,pid,tid))
            elif op in ('click','double','up','down'):
                if desktop.target(point)!=target:return False
                child,pid=target
                h=g.GetAncestor(child,2)
                tid,actual_pid=win32process.GetWindowThreadProcessId(h)
                if actual_pid!=pid:return False
                b=Bound((h,pid,tid))
                b.shift(g.ScreenToClient(h,point))
            else:return False
            return editor_step(op,child,text,b,cancelled)
        if not isinstance(bound,Bound):return False
        return editor_step(op,target,text,bound,cancelled)
    except Exception:return False
