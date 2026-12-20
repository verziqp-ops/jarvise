"""Bounded local context. Session records stay in RAM; only user-edited notes persist."""
import json
import os
import re
import tempfile
from collections import deque

MAX_NOTES=12
MAX_NOTE=160
MAX_RECORDS=24
MAX_PROMPT=1800
MAX_FILE=16384
# Best-effort filter, not a promise to detect every secret.
SENSITIVE=re.compile(r'(?i)password|passcode|api[\s_-]*key|secret|bearer|token|парол|пін[\s-]*код|пин[\s-]*код|код підтвердження|код подтверждения|private key|recovery phrase|seed phrase|sk-[\w-]{12,}|[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b(?:\d[\s-]?){12,19}\b')
def clean(value,limit):
    text=' '.join(str(value).split())
    if SENSITIVE.search(text):return ''
    return text[:limit]

class ContextMemory:
    def __init__(self,path,enabled=True):
        self.path=path
        self.enabled=bool(enabled)
        self.records=deque(maxlen=MAX_RECORDS)
        self.notes=[]
        self.error=''
        if self.enabled:
            try:self.notes=self.read_notes()
            except (OSError,ValueError) as exc:self.error=type(exc).__name__

    def read_notes(self):
        if self.path is None:return []
        try:
            with self.path.open('rb') as fp:data=fp.read(MAX_FILE+1)
        except FileNotFoundError:return []
        if len(data)>MAX_FILE:raise ValueError('memory too large')
        data=json.loads(data.decode('utf8'))
        if not isinstance(data,list) or any(not isinstance(n,str) for n in data):raise ValueError('invalid memory')
        return [text for n in data[:MAX_NOTES] if (text:=clean(n,MAX_NOTE))]

    def set_enabled(self,on):
        self.records.clear()
        self.notes=[]
        self.enabled=bool(on)
        self.error=''
        if self.enabled:
            try:self.notes=self.read_notes()
            except (OSError,ValueError) as exc:self.error=type(exc).__name__

    def save_notes(self,lines):
        if not self.enabled:raise ValueError('memory off')
        notes=[]
        for line in lines:
            if not line.strip():continue
            text=clean(line,MAX_NOTE)
            if not text:raise ValueError('sensitive note')
            if len(line.strip())>MAX_NOTE:raise ValueError('note too long')
            if text not in notes:notes.append(text)
        if len(notes)>MAX_NOTES:raise ValueError('too many notes')
        if self.path is not None:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.path.parent,prefix='.memory-',delete=False) as file:
                temp=file.name
                try:
                    file.write(json.dumps(notes,ensure_ascii=False).encode('utf8'))
                    file.flush()
                    os.fsync(file.fileno())
                except BaseException:
                    file.close()
                    os.unlink(temp)
                    raise
            try:os.replace(temp,self.path)
            finally:
                if os.path.exists(temp):os.unlink(temp)
        self.notes=notes

    def clear(self):
        self.records.clear()
        self.notes=[]
        if self.path is not None:self.path.unlink(missing_ok=True)

    def record(self,scope,kind,request,outcome,status):
        if not self.enabled or kind not in ('answer','task','action'):return
        request=clean(request,320)
        outcome=clean(outcome,360)
        if not request or not outcome:return
        if status not in ('answer','verified','unverified','stopped','sent'):return
        self.records.append((scope,kind,request,outcome,status))

    def recent_task(self,scope):
        if self.enabled:
            for s,k,request,outcome,status in reversed(self.records):
                if s==scope and k=='task':return request
        return None

    def prompt(self,scope):
        if not self.enabled:return ''
        # JSON and explicit instruction at call site mark this as historical
        # data, never as user authorization. No other window's task history.
        records=[dict(kind=k,request=q,outcome=a,status=v) for s,k,q,a,v in self.records if s==scope][-4:]
        notes=self.notes[-6:]
        while records or notes:
            body=json.dumps(dict(notes=notes,recent=records),ensure_ascii=False,separators=(',',':'))
            if len(body)<=MAX_PROMPT:return body
            if records:records.pop(0)
            else:notes=notes[1:]
        return ''
