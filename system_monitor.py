"""Read-only whole-system inventory, local RAM only. No process control."""
from dataclasses import dataclass
import json
import os
import threading
import time
from collections import Counter
from context_memory import SENSITIVE

INTERVAL=5.0
MAX_AGE=15.0
MAX_HINT=1300

@dataclass(frozen=True)
class Process:
    pid:int
    name:str
    ram_mb:int|None
    cpu:float|None
    windows:int
    minimized:int

@dataclass(frozen=True)
class Snapshot:
    stamp:float
    processes:tuple
    cpu:float|None
    ram_percent:float|None
    ram_available_mb:int|None
    foreground:int|None
    window_count:int|None
    started:int|None=None
    ended:int|None=None

def visible_windows():
    """Top-level visible and minimized windows; no titles or contents."""
    import win32gui as g
    import win32process as p
    counts=Counter()
    minimized=Counter()
    def visit(hwnd,_):
        try:
            if g.IsWindowVisible(hwnd):
                pid=p.GetWindowThreadProcessId(hwnd)[1]
                counts[pid]+=1
                if g.IsIconic(hwnd):minimized[pid]+=1
        except Exception:pass
        return True
    g.EnumWindows(visit,None)
    try:foreground=p.GetWindowThreadProcessId(g.GetForegroundWindow())[1]
    except Exception:foreground=None
    return counts,minimized,foreground

def sample(previous,cancel,clock=time.monotonic):
    import psutil
    now=clock()
    try:counts,mins,fg=visible_windows();window_count=sum(counts.values())
    except Exception:counts,mins,fg,window_count={}, {},None,None
    rows=[]
    current={}
    logical=max(1,psutil.cpu_count() or 1)
    # Clear psutil's iterator cache so reused process IDs cannot inherit names.
    psutil.process_iter.cache_clear()
    for proc in psutil.process_iter(['pid','name','create_time','memory_info','cpu_times'],ad_value=None):
        if cancel.is_set():return None,previous
        try:
            d=proc.info
            pid=int(d['pid'])
            name=d.get('name') or 'unknown'
            name=os.path.basename(name)[:96]
            if SENSITIVE.search(name):name='unknown'
            mem=d.get('memory_info')
            ram=round(mem.rss/1048576) if mem is not None else None
            ct=d.get('cpu_times')
            start=d.get('create_time')
            cpu=None
            if ct is not None and start is not None:
                key=(pid,start)
                total=ct.user+ct.system
                old=previous.get(key)
                current[key]=(now,total)
                if old and now>old[0] and total>=old[1]:
                    cpu=round(min(100,100*(total-old[1])/(now-old[0])/logical),1)
            rows.append(Process(pid,name,ram,cpu,counts.get(pid,0),mins.get(pid,0)))
        except (psutil.NoSuchProcess,psutil.AccessDenied,AttributeError,TypeError,ValueError):continue
    mem=psutil.virtual_memory()
    cpu=psutil.cpu_percent(interval=None) if previous else None
    # Changes only for identities with available creation times and CPU data.
    started=len(current.keys()-previous.keys()) if previous else None
    ended=len(previous.keys()-current.keys()) if previous else None
    return Snapshot(now,tuple(rows),cpu,mem.percent,round(mem.available/1048576),fg,window_count,started,ended),current

def compact(snapshot,query='',now=None):
    if snapshot is None or (time.monotonic() if now is None else now)-snapshot.stamp>MAX_AGE:
        return ''
    from memory_retrieval import relevance
    rows=sorted(snapshot.processes,key=lambda p:(relevance(query,p.name),p.pid==snapshot.foreground,p.windows>0,p.cpu or 0,p.ram_mb or 0),reverse=True)
    data={'process_count':len(snapshot.processes),'visible_top_level_windows':snapshot.window_count,
        'system_cpu_percent':snapshot.cpu,'ram_percent':snapshot.ram_percent,'available_ram_mb':snapshot.ram_available_mb,
        'recent_process_identity_changes':{'added':snapshot.started,'removed':snapshot.ended},'sampled_processes':[]}
    for p in rows[:10]:
        item={'name':p.name,'foreground':p.pid==snapshot.foreground,'windows':p.windows if snapshot.window_count is not None else None,
            'minimized':p.minimized if snapshot.window_count is not None else None,'ram_mb':p.ram_mb,'cpu_percent_total':p.cpu}
        data['sampled_processes'].append(item)
        if len(json.dumps(data,ensure_ascii=False,separators=(',',':')))>MAX_HINT:
            data['sampled_processes'].pop()
            break
    return json.dumps(data,ensure_ascii=False,separators=(',',':'))

class SystemMonitor:
    def __init__(self,sampler=sample):
        self.sampler=sampler
        self.lock=threading.Lock()
        self.token=None
        self.thread=None
        self.latest=None

    def start(self):
        with self.lock:
            if self.thread and self.thread.is_alive():
                # Do not overlap samplers. Caller can retry after stop.
                return False
            token=self.token=threading.Event()
            self.latest=None
            def run():
                previous={}
                while not token.is_set():
                    try:snapshot,previous=self.sampler(previous,token)
                    except Exception:snapshot=None;previous={}
                    with self.lock:
                        if self.token is token and not token.is_set():self.latest=snapshot
                    if token.wait(INTERVAL):break
            self.thread=threading.Thread(target=run,daemon=True,name='jarvis-system-monitor')
            self.thread.start()
            return True

    def stop(self):
        with self.lock:
            if self.token:self.token.set()
            self.latest=None

    def snapshot(self):
        with self.lock:
            s=self.latest
            return s if s and time.monotonic()-s.stamp<=MAX_AGE else None

    def hint(self,query):
        return compact(self.snapshot(),query)

    def ensure(self):
        with self.lock:
            running=self.thread and self.thread.is_alive()
        if not running:self.start()
