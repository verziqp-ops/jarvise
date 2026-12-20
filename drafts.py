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

def routine_step(op,kind,target,text,bound,desktop,cancelled):
    """Only verified Windows Search text and selected Notepad edit controls.
    Never automatically click arbitrary controls, launch apps, submit, delete,
    move files, enter browser URLs or send messages."""
    if kind!='task' or cancelled.is_set():return False
    try:
        if bound is None:
            if op!='type' or not isinstance(target,tuple) or target[0]!='search':return False
            from control import valid_search_text
            return valid_search_text(text) and desktop.focused_edit()[0]==target
        from background import Bound
        if not isinstance(bound,Bound):return False
        from native_client import executable_path
        from pathlib import PureWindowsPath
        path=PureWindowsPath(executable_path(bound))
        root=PureWindowsPath(os.environ.get('SystemRoot',r'C:\Windows'))
        # Classic built-in Notepad only, not another executable with same name.
        if path not in (root/'notepad.exe',root/'System32'/'notepad.exe'):return False
        if op not in ('click','type'):return False
        _,_,style=bound.edit_details(target)
        if not style&4:return False
        if op=='type':
            return valid(text) and len(text)<=400 and not SENSITIVE.search(text) and bound.focused_edit()[0]==target
        return bound.child()==target
    except Exception:return False
