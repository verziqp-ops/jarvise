"""Bounded session-local world state. Observations are not commands or permissions."""
from collections import Counter
from dataclasses import dataclass
import json
import time
from PIL import Image,ImageChops
from grounding import label_name,to_grid

MAX_CONTROLS=40
MAX_HINT=1100

@dataclass(frozen=True)
class WindowState:
    identity:tuple
    app:str

def scoped_window_reader(bound,desktop):
    """Only inspect the selected client or foreground window, never enumerate
    hidden windows or read document titles, command lines or file paths.
    """
    def read():
        try:
            if bound is not None and hasattr(bound,'hwnd'):
                bound.check()
                hwnd,pid=bound.hwnd,bound.pid
                g=bound.g
                check=bound.check
            elif desktop is not None:
                g=desktop.win
                hwnd=g.GetForegroundWindow()
                if not hwnd or not g.IsWindowVisible(hwnd):return None
                pid=desktop.pid(hwnd)
                def check():
                    if g.GetForegroundWindow()!=hwnd or desktop.pid(hwnd)!=pid:
                        raise ValueError('foreground changed')
            else:return None
            import os
            if pid==os.getpid():return None
            from native_client import executable_path
            from types import SimpleNamespace
            # Basename only. If a process denies query access, retain its
            # identity without inventing an app name.
            try:app=executable_path(SimpleNamespace(pid=pid,check=check)).name
            except (OSError,ValueError):app=''
            check()
            from context_memory import SENSITIVE
            app=app[:80] if not SENSITIVE.search(app) else ''
            return WindowState((int(hwnd),int(pid)),app)
        except Exception:return None
    return read

def same_window(a,b):
    if a is None or b is None:return a is b
    return a.identity==b.identity

def safe_rows(rows,size):
    """Current-frame evidence only; no raw field values or password labels."""
    from context_memory import SENSITIVE
    result=[]
    for row in rows[:MAX_CONTROLS]:
        try:
            name=label_name(row.get('name'))
            typ=row.get('type')
            p=tuple(row['point'])
            if not name or SENSITIVE.search(name) or not isinstance(typ,str) or len(typ)>48:continue
            if len(p)!=2 or any(type(x) is not int or not 0<=x<n for x,n in zip(p,size)):continue
            result.append((name,typ,to_grid(p,size)))
        except (AttributeError,KeyError,TypeError,ValueError):continue
    return tuple(result)

class WorldModel:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.revision=0
        self.window=None
        self.frame_stable=True
        self.size=None
        self.tiny=None
        self.change='initial'
        self.changed_fraction=None
        self.window_changed=False
        self.controls=()
        self.previous_controls=()
        self.focus='unknown'
        self.appeared=()
        self.disappeared=()
        self.moved=()
        self.last_action=None
        self.stamp=0
        self.evidence_revision=None

    def frame(self,image,window_before=None,window_after=None):
        tiny=image.convert('L').resize((96,54),Image.Resampling.BILINEAR)
        self.frame_stable=same_window(window_before,window_after)
        self.window_changed=self.revision>0 and not same_window(self.window,window_after)
        if self.tiny is None:
            self.change='initial'
            self.changed_fraction=None
        elif self.size!=image.size or self.window_changed:
            self.change='scene_changed'
            self.changed_fraction=None
        else:
            hist=ImageChops.difference(self.tiny,tiny).histogram()
            self.changed_fraction=round(sum(hist[13:])/(96*54),3)
            self.change='changed' if self.changed_fraction>=.003 else 'mostly_unchanged'
        self.previous_controls=() if self.window_changed or self.size!=image.size else self.controls
        self.controls=()
        self.appeared=self.disappeared=self.moved=()
        self.focus='unknown'
        self.evidence_revision=None
        self.window=window_after
        self.size=image.size
        self.tiny=tiny
        self.revision+=1
        self.stamp=self.clock()
        return self.revision

    def observe(self,revision,rows,focus_hint,window_now=None):
        if revision!=self.revision or not self.frame_stable or not same_window(self.window,window_now):
            return False
        self.controls=safe_rows(rows,self.size)
        self.evidence_revision=revision
        focus={'\nVerified focus: search':'search','\nVerified focus: explorer_search':'explorer_search','\nVerified focus: browser':'browser','\nVerified focus: editor':'editor',
            '\nNo verified text field. Focus a visible field before typing.':'not_verified'}
        self.focus=focus.get(focus_hint,'unknown')
        # An empty UIA read can mean an unsupported interface or read error.
        # Do not claim that every earlier object has disappeared.
        if not self.previous_controls or not self.controls:return True
        old=Counter((n,t) for n,t,p in self.previous_controls)
        new=Counter((n,t) for n,t,p in self.controls)
        self.appeared=tuple(n for n,t in (new-old))[:5]
        self.disappeared=tuple(n for n,t in (old-new))[:5]
        old_points={(n,t):p for n,t,p in self.previous_controls if old[n,t]==1}
        self.moved=tuple(n for n,t,p in self.controls if new[n,t]==1 and (n,t) in old_points and max(abs(a-b) for a,b in zip(old_points[n,t],p))>=20)[:5]
        return True

    def action(self,observation):
        if observation:
            op,_,evidence=observation
            self.last_action={'operation':op,'evidence':evidence}

    def hint(self):
        data={'frame_revision':self.revision,'scene':self.change,'changed_fraction':self.changed_fraction,
            'window_changed':self.window_changed,'capture_window_stable':self.frame_stable,
            'visible_app':self.window.app if self.window else 'unknown',
            'focus':self.focus,'current_uia_count':len(self.controls) if self.evidence_revision==self.revision else None,
            'last_input':self.last_action,'appeared':list(self.appeared),'disappeared':list(self.disappeared),'moved':list(self.moved)}
        body=json.dumps(data,ensure_ascii=False,separators=(',',':'))
        for key in ('disappeared','appeared','moved'):
            if len(body)<=MAX_HINT:break
            data[key]=[]
            body=json.dumps(data,ensure_ascii=False,separators=(',',':'))
        return body
